"""
tests/test_restore_lost_apex_scores.py — scripts/restore_lost_apex_scores_2026.

Covers: restore of a lost row with its original ids, the draft_results backfill
(and its round-start guard), idempotent re-runs, never overwriting a newer
score, and refusal when a prospect is inactive or changed position.
"""
from __future__ import annotations

import sqlite3

from scripts import restore_lost_apex_scores_2026 as rs

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER, season_id INTEGER, display_name TEXT,
                        position_group TEXT, is_active INTEGER);
CREATE TABLE apex_scores (apex_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
                          model_version TEXT, scored_at TEXT, matched_archetype TEXT,
                          apex_composite REAL, apex_tier TEXT,
                          UNIQUE(prospect_id, season_id, model_version));
CREATE TABLE divergence_flags (div_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
                               model_version TEXT, divergence_flag TEXT, divergence_rank_delta INTEGER);
CREATE TABLE draft_results (result_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
                            pick_overall INTEGER, pick_round INTEGER, apex_score_at_draft REAL,
                            apex_tier_at_draft TEXT, divergence_at_draft REAL, updated_at TEXT);
CREATE TABLE override_log (log_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
                           model_version TEXT, override_type TEXT, field_changed TEXT,
                           old_value TEXT, new_value TEXT, magnitude REAL, rationale TEXT,
                           applied_at TEXT, applied_by TEXT);
"""

V = rs.MODEL_VERSION
PIDS = {18: "Jacas", 36: "Igbinosun"}


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_DDL)
    return c


def _source():
    s = _db()
    s.executemany("INSERT INTO prospects VALUES (?,1,?,?,1)", [(18, "Jacas", "EDGE"), (36, "Igbinosun", "CB")])
    s.executemany("INSERT INTO apex_scores VALUES (?,?,1,?,?,?,?,?)", [
        (727, 18, V, "2026-04-24T01:19:58+00:00", "EDGE-4 Athletic Dominator", 74.3, "DAY1"),
        (762, 36, V, "2026-04-25T02:00:00+00:00", "CB-2 Zone Architect", 57.9, "DAY2"),  # after R2 start
    ])
    s.executemany("INSERT INTO divergence_flags VALUES (?,?,1,?,?,?)",
                  [(13840, 18, V, "APEX_HIGH", 16), (13903, 36, V, "APEX_LOW", -19)])
    return s


def _target():
    t = _db()
    t.executemany("INSERT INTO prospects VALUES (?,1,?,?,1)", [(18, "Jacas", "EDGE"), (36, "Igbinosun", "CB")])
    t.executemany("INSERT INTO draft_results VALUES (?,?,1,?,2,NULL,NULL,NULL,NULL)",
                  [(1, 18, 55), (2, 36, 62)])
    return t


def test_restores_rows_with_original_ids_and_backfills_draft():
    src, dst = _source(), _target()
    plan = rs.build_plan(src, dst, PIDS)
    assert not plan.errors
    rs.apply_plan(dst, plan)

    rows = {r["prospect_id"]: r for r in dst.execute("SELECT * FROM apex_scores")}
    assert rows[18]["apex_id"] == 727 and rows[18]["apex_composite"] == 74.3
    assert rows[36]["apex_id"] == 762
    assert {r["div_id"] for r in dst.execute("SELECT div_id FROM divergence_flags")} == {13840, 13903}

    dr = {r["prospect_id"]: r for r in dst.execute("SELECT * FROM draft_results")}
    assert (dr[18]["apex_score_at_draft"], dr[18]["apex_tier_at_draft"], dr[18]["divergence_at_draft"]) == (74.3, "DAY1", 16)
    # Igbinosun's source score post-dates the R2 start -> not a draft-night score
    assert dr[36]["apex_score_at_draft"] is None
    assert any("NOT backfilled" in s for s in plan.skipped)

    logs = dst.execute("SELECT field_changed FROM override_log WHERE override_type='RESTORE'").fetchall()
    assert len(logs) == 2 + 2 + 1  # apex x2, divergence x2, draft_results x1


def test_rerun_is_noop():
    src, dst = _source(), _target()
    rs.apply_plan(dst, rs.build_plan(src, dst, PIDS))
    again = rs.build_plan(src, dst, PIDS)
    assert not (again.apex_inserts or again.div_inserts or again.draft_backfills)
    assert sum("ALREADY RESTORED" in s for s in again.skipped) == 2


def test_never_overwrites_newer_score():
    src, dst = _source(), _target()
    dst.execute("INSERT INTO apex_scores VALUES (900,18,1,?,'2026-05-01T00:00:00+00:00','EDGE-3 X',70.0,'DAY1')", (V,))
    plan = rs.build_plan(src, dst, PIDS)
    assert [a["prospect_id"] for a in plan.apex_inserts] == [36]
    assert any("SUPERSEDED" in s for s in plan.skipped)
    assert all(b["prospect_id"] != 18 for b in plan.draft_backfills)


def test_taken_apex_id_gets_new_id():
    src, dst = _source(), _target()
    dst.execute("INSERT INTO apex_scores VALUES (727,999,1,?,'x','y',1.0,'UDFA')", (V,))
    plan = rs.build_plan(src, dst, PIDS)
    jacas = next(a for a in plan.apex_inserts if a["prospect_id"] == 18)
    assert "apex_id" not in jacas and jacas["_orig_apex_id"] == 727
    rs.apply_plan(dst, plan)
    assert dst.execute("SELECT apex_id FROM apex_scores WHERE prospect_id=18").fetchone()[0] != 727


def test_refuses_inactive_or_moved_prospect():
    src, dst = _source(), _target()
    dst.execute("UPDATE prospects SET is_active=0 WHERE prospect_id=18")
    dst.execute("UPDATE prospects SET position_group='S' WHERE prospect_id=36")
    plan = rs.build_plan(src, dst, PIDS)
    assert len(plan.errors) == 2
    assert not plan.apex_inserts
