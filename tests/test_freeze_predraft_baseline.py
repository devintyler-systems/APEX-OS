"""
tests/test_freeze_predraft_baseline.py — scripts/freeze_predraft_baseline_2026 (MS-1).

Covers: PID mapping (same_pid, name_unique, name_school, unresolved, renamed,
missing), ghost-duplicate canonical selection, calibration artifacts, the R1
timestamp guard, --allow-unresolved, idempotent apply, write-once triggers,
the v_draft_audit_2026 join, the different-blob refusal, and git blob hashing.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from scripts import freeze_predraft_baseline_2026 as fz

MIGRATION = (Path(__file__).resolve().parents[1]
             / "draftos" / "db" / "migrations" / "0062_predraft_baseline_2026.sql")
V3 = "apex_v2.3"
PRE = "2026-04-23T20:00:00+00:00"

_PROSPECTS = """
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, season_id INTEGER, display_name TEXT,
                        position_group TEXT, school_canonical TEXT, is_active INTEGER);
"""
_SRC_DDL = _PROSPECTS + """
CREATE TABLE apex_scores (apex_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  model_version TEXT, scored_at TEXT, matched_archetype TEXT, archetype_gap REAL, gap_label TEXT,
  raw_score REAL, pvc REAL, apex_composite REAL, apex_tier TEXT, apex_pos_rank INTEGER,
  capital_base TEXT, capital_adjusted TEXT, eval_confidence TEXT, tags TEXT, strengths TEXT,
  is_calibration_artifact INTEGER DEFAULT 0, failure_mode_primary TEXT, failure_mode_secondary TEXT,
  UNIQUE(prospect_id, season_id, model_version));
CREATE TABLE divergence_flags (div_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  computed_at TEXT, model_version TEXT, divergence_flag TEXT, divergence_mag TEXT,
  divergence_rank_delta INTEGER);
CREATE TABLE prospect_consensus_rankings (consensus_id INTEGER PRIMARY KEY, season_id INTEGER,
  prospect_id INTEGER, consensus_rank INTEGER, score REAL, sources_covered INTEGER, avg_rank REAL,
  median_rank REAL, min_rank INTEGER, max_rank INTEGER, tier TEXT, updated_at TEXT);
CREATE TABLE prospect_board_snapshots (id INTEGER PRIMARY KEY, season_id INTEGER, created_at_utc TEXT);
CREATE TABLE prospect_board_snapshot_rows (id INTEGER PRIMARY KEY, snapshot_id INTEGER, prospect_id INTEGER);
CREATE TABLE meta_migrations (id INTEGER PRIMARY KEY, name TEXT);
"""
_DST_DDL = _PROSPECTS + """
CREATE TABLE draft_results (result_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  pick_overall INTEGER, pick_round INTEGER, pick_in_round INTEGER, team_abbrev TEXT,
  apex_score_at_draft REAL, apex_tier_at_draft TEXT, consensus_rank_at_draft INTEGER,
  divergence_at_draft REAL, career_outcome TEXT);
"""

# pid: (name, pos, school, active_in_source, active_now)
PEOPLE = {
    41:   ("David Bailey",   "EDGE", "Texas Tech", 1, 1),   # same_pid
    12:   ("Omar Cooper",    "LB",   "Indiana",    1, 0),   # ghost of 3523 (collision)
    3523: ("Omar Cooper",    "WR",   "Indiana",    1, 1),
    46:   ("Jake Slaughter", "C",    "Florida",    1, 0),   # ghost of 3795 (no collision)
    3795: ("Jake Slaughter", "C",    "Florida",    0, 1),
    230:  ("Calib Guy",      "QB",   "X",          0, 0),   # calibration artifact
}


def _src(score_ts: str = PRE):
    s = sqlite3.connect(":memory:")
    s.row_factory = sqlite3.Row
    s.executescript(_SRC_DDL)
    for pid, (n, pos, sch, a, _) in PEOPLE.items():
        s.execute("INSERT INTO prospects VALUES (?,1,?,?,?,?)", (pid, n, pos, sch, a))
    rows = [  # apex_id, pid, version, composite, tier, cal
        (793, 41, V3, 99.9, "ELITE", 0),
        (700, 41, "apex_v2.2", 88.4, "ELITE", 0),
        (801, 12, V3, 85.8, "ELITE", 0),
        (802, 3523, V3, 46.9, "DAY3", 0),
        (803, 46, V3, 37.8, "UDFA-P", 0),
        (804, 230, V3, 70.0, "DAY1", 1),
    ]
    for aid, pid, mv, comp, tier, cal in rows:
        s.execute("INSERT INTO apex_scores (apex_id, prospect_id, season_id, model_version, scored_at, "
                  "apex_composite, apex_tier, matched_archetype, strengths, is_calibration_artifact) "
                  "VALUES (?,?,1,?,?,?,?,'ARCH','long text',?)", (aid, pid, mv, score_ts, comp, tier, cal))
    s.executemany("INSERT INTO divergence_flags VALUES (NULL,?,1,?,?,?,?,?)",
                  [(41, PRE, V3, "ALIGNED", None, 0), (46, PRE, V3, "APEX_LOW", "MAJOR", -40)])
    s.executemany("INSERT INTO prospect_consensus_rankings (season_id, prospect_id, consensus_rank, score, "
                  "updated_at) VALUES (1,?,?,50,?)",
                  [(41, 6, PRE), (12, 120, PRE), (3523, 144, PRE), (46, 331, PRE)])
    s.execute("INSERT INTO prospect_board_snapshots VALUES (7,1,?)", (PRE,))
    s.execute("INSERT INTO prospect_board_snapshots VALUES (8,1,'2026-04-25T00:00:00+00:00')")
    s.executemany("INSERT INTO prospect_board_snapshot_rows VALUES (NULL,7,?)", [(41,), (46,)])
    s.execute("INSERT INTO meta_migrations VALUES (59,'0059_historical_comps_v2')")
    return s


def _dst():
    t = sqlite3.connect(":memory:", isolation_level=None)
    t.row_factory = sqlite3.Row
    t.executescript(_DST_DDL)
    t.executescript(MIGRATION.read_text())
    for pid, (n, pos, sch, _, a) in PEOPLE.items():
        t.execute("INSERT INTO prospects VALUES (?,1,?,?,?,?)", (pid, n, pos, sch, a))
    t.executemany("INSERT INTO draft_results (prospect_id, season_id, pick_overall, pick_round, "
                  "apex_score_at_draft, apex_tier_at_draft) VALUES (?,1,?,?,?,?)",
                  [(41, 2, 1, 88.4, "ELITE"), (3523, 30, 1, 42.3, "DAY3"), (3795, 63, 2, 55.5, "DAY2")])
    return t


def _plan(**kw):
    p = fz.build_plan(_src(**kw), _dst())
    p.meta.update(source_commit="9d699b7", source_blob_sha=fz.SOURCE_BLOB_SHA, source_sha256="x")
    return p


def _row(plan, pid, mv=V3):
    return next(r for r in plan.apex_rows if r["src_prospect_id"] == pid and r["model_version"] == mv)


# ---------------------------------------------------------------------------

def test_norm_name_strips_suffix_accents_punctuation():
    assert fz.norm_name("Emmanuel McNeil-Warren Jr.") == fz.norm_name("emmanuel mcneilwarren")
    assert fz.norm_name("José Núñez III") == "josenunez"


def test_mapping_methods_and_ghost_canonical_selection():
    plan = _plan()
    assert not plan.errors
    bailey, cooper_ghost, cooper, slaughter = (_row(plan, 41), _row(plan, 12),
                                               _row(plan, 3523), _row(plan, 46))
    assert (bailey["map_method"], bailey["canonical_prospect_id"], bailey["is_canonical_row"]) == ("same_pid", 41, 1)
    # ghost with collision: maps to 3523 but the same_pid row stays canonical
    assert (cooper_ghost["map_method"], cooper_ghost["canonical_prospect_id"]) == ("name_unique", 3523)
    assert cooper_ghost["is_canonical_row"] == 0 and cooper["is_canonical_row"] == 1
    # ghost with no collision becomes the canonical row
    assert (slaughter["canonical_prospect_id"], slaughter["is_canonical_row"]) == (3795, 1)
    # v2.2 and v2.3 rows of one pid are each canonical within their model_version
    assert _row(plan, 41, "apex_v2.2")["is_canonical_row"] == 1


def test_source_facts_preserved():
    plan = _plan()
    b = _row(plan, 41)
    assert b["apex_composite"] == 99.9 and b["consensus_rank"] == 6
    assert b["divergence_flag"] == "ALIGNED" and b["in_predraft_snapshot"] == 1
    assert '"strengths": "long text"' in b["src_row_json"]
    assert plan.meta["predraft_snapshot_id"] == 7
    assert plan.meta["source_last_migration"] == "0059_historical_comps_v2"


def test_calibration_artifact_never_mapped():
    r = _row(_plan(), 230)
    assert (r["map_method"], r["canonical_prospect_id"], r["is_canonical_row"]) == ("calibration_artifact", None, 0)


def test_name_school_tiebreak_and_unresolved():
    tgt = fz.Target(by_pid={9: {"prospect_id": 9, "display_name": "A B", "is_active": 0}},
                    active_by_name={"ab": [
                        {"prospect_id": 1, "school_canonical": "Ohio State"},
                        {"prospect_id": 2, "school_canonical": "Texas"}]})
    errs: list[str] = []
    assert fz.map_pid({"prospect_id": 9, "display_name": "A B", "school_canonical": "Texas"}, tgt, errs) == (2, "name_school")
    assert fz.map_pid({"prospect_id": 9, "display_name": "A B", "school_canonical": "LSU"}, tgt, errs) == (None, "unresolved")
    assert errs == []


def test_renamed_or_missing_pid_is_an_error():
    tgt = fz.Target(by_pid={5: {"prospect_id": 5, "display_name": "New Name", "is_active": 1}},
                    active_by_name={})
    errs: list[str] = []
    fz.map_pid({"prospect_id": 5, "display_name": "Old Name", "school_canonical": ""}, tgt, errs)
    fz.map_pid({"prospect_id": 6, "display_name": "Gone", "school_canonical": ""}, tgt, errs)
    assert len(errs) == 2 and "renamed" in errs[0] and "missing" in errs[1]


def test_unresolved_v23_refused_unless_allowed():
    src, dst = _src(), _dst()
    dst.execute("UPDATE prospects SET display_name='Someone Else' WHERE prospect_id=3795")
    plan = fz.build_plan(src, dst)
    assert any("unresolved" in e for e in plan.errors)
    plan = fz.build_plan(src, dst, allow_unresolved=True)
    assert not plan.errors and any("unresolved" in w for w in plan.warnings)


def test_guard_refuses_rows_at_or_after_r1():
    plan = fz.build_plan(_src(score_ts=fz.R1_START_UTC), _dst())
    assert plan.errors and "R1 start" in plan.errors[0]
    assert plan.apex_rows == []


def test_apply_is_idempotent_and_frozen():
    dst = _dst()
    plan = _plan()
    first = fz.apply_plan(dst, plan)
    assert first == {"predraft_baseline_meta_2026": 1, "apex_predraft_2026": 6,
                     "consensus_predraft_2026": 4}
    second = fz.apply_plan(dst, plan)
    assert set(second.values()) == {0}
    assert fz.verify(dst) == []
    for sql in ("UPDATE apex_predraft_2026 SET apex_composite=1",
                "DELETE FROM consensus_predraft_2026",
                "UPDATE predraft_baseline_meta_2026 SET frozen_by='x'"):
        with pytest.raises(sqlite3.IntegrityError, match="frozen"):
            dst.execute(sql)


def test_audit_view_joins_canonical_rows():
    dst = _dst()
    fz.apply_plan(dst, _plan())
    got = {r["pick_overall"]: (r["predraft_apex_composite"], r["predraft_consensus_rank"],
                               r["recorded_apex_score_at_draft"], r["predraft_apex_map_method"])
           for r in dst.execute("SELECT * FROM v_draft_audit_2026")}
    assert got == {2: (99.9, 6, 88.4, "same_pid"),
                   30: (46.9, 144, 42.3, "same_pid"),        # not the 85.8 LB ghost
                   63: (37.8, 331, 55.5, "name_unique")}


def test_refuses_baseline_from_other_blob():
    dst = _dst()
    fz.apply_plan(dst, _plan())
    fz.check_target_ready(dst, fz.SOURCE_BLOB_SHA)
    with pytest.raises(fz.GuardError, match="already frozen"):
        fz.check_target_ready(dst, "deadbeef")


def test_target_without_migration_refused():
    t = sqlite3.connect(":memory:")
    with pytest.raises(fz.GuardError, match="0062"):
        fz.check_target_ready(t, fz.SOURCE_BLOB_SHA)


def test_git_blob_sha_matches_git(tmp_path):
    p = tmp_path / "f"
    p.write_bytes(b"")
    assert fz.git_blob_sha(p) == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
