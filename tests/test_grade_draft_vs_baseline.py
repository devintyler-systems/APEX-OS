"""
tests/test_grade_draft_vs_baseline.py — scripts/grade_draft_vs_baseline_2026.

Covers: Spearman with ties, refusal without the frozen baseline, and the grade
computed only from the frozen tables (ghost rows and calibration artifacts excluded).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from scripts import grade_draft_vs_baseline_2026 as gr

MIGRATION = (Path(__file__).resolve().parents[1]
             / "draftos" / "db" / "migrations" / "0062_predraft_baseline_2026.sql")

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, season_id INTEGER, display_name TEXT,
                        position_group TEXT);
CREATE TABLE draft_results (result_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  pick_overall INTEGER, pick_round INTEGER, pick_in_round INTEGER, team_abbrev TEXT,
  apex_score_at_draft REAL, apex_tier_at_draft TEXT, consensus_rank_at_draft INTEGER,
  divergence_at_draft REAL, career_outcome TEXT);
"""


def _apex(conn, pid, canon, comp, raw, tier, canonical=1, cal=0, mv="apex_v2.3"):
    conn.execute(
        "INSERT INTO apex_predraft_2026 (season_id, model_version, src_apex_id, src_prospect_id, "
        "canonical_prospect_id, map_method, is_canonical_row, is_calibration_artifact, scored_at, "
        "apex_composite, raw_score, apex_tier, src_row_json, frozen_at) "
        "VALUES (1,?,?,?,?, 'same_pid', ?, ?, '2026-04-23', ?, ?, ?, '{}', 'x')",
        (mv, pid, pid, canon, canonical, cal, comp, raw, tier))


def _cons(conn, pid, rank):
    conn.execute(
        "INSERT INTO consensus_predraft_2026 (season_id, src_consensus_id, src_prospect_id, "
        "canonical_prospect_id, map_method, is_canonical_row, consensus_rank, src_row_json, frozen_at) "
        "VALUES (1,?,?,?, 'same_pid', 1, ?, '{}', 'x')", (pid, pid, pid, rank))


@pytest.fixture
def db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_DDL)
    c.executescript(MIGRATION.read_text())
    # pid: (name, pos, pick, round, apex composite, raw, tier, consensus rank)
    data = {1: ("A", "QB", 1, 1, 90.0, 80.0, "ELITE", 1),
            2: ("B", "CB", 2, 1, 50.0, 75.0, "DAY3", 2),
            3: ("C", "S", 3, 2, 70.0, 70.0, "DAY1", 4)}
    for pid, (n, pos, pick, rd, comp, raw, tier, cr) in data.items():
        c.execute("INSERT INTO prospects VALUES (?,1,?,?)", (pid, n, pos))
        c.execute("INSERT INTO draft_results (prospect_id, season_id, pick_overall, pick_round, "
                  "apex_score_at_draft, consensus_rank_at_draft) VALUES (?,1,?,?,?,?)",
                  (pid, pick, rd, comp - 5, cr))
        _apex(c, pid, pid, comp, raw, tier)
        _cons(c, pid, cr)
    # undrafted prospects: one APEX loves, one consensus loves
    c.execute("INSERT INTO prospects VALUES (4,1,'D','EDGE')")
    _apex(c, 4, 4, 95.0, 60.0, "ELITE")
    _cons(c, 4, 30)
    c.execute("INSERT INTO prospects VALUES (5,1,'E','WR')")
    _apex(c, 5, 5, 40.0, 40.0, "DAY3")
    _cons(c, 5, 3)
    # noise that must be ignored: ghost duplicate, calibration artifact, v2.2 row
    _apex(c, 99, 2, 99.0, 99.0, "ELITE", canonical=0)
    _apex(c, 98, None, 99.0, 99.0, "ELITE", canonical=0, cal=1)
    _apex(c, 1, 1, 10.0, 10.0, "UDFA", mv="apex_v2.2")
    return c


def test_spearman_handles_ties_and_perfect_order():
    assert gr.average_ranks([10, 20, 20, 30]) == [1, 2.5, 2.5, 4]
    assert gr.spearman([1, 2, 3, 4], [1, 2, 3, 4]) == pytest.approx(1.0)
    assert gr.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert gr.spearman([1, 2], [1, 2]) is None


def test_refuses_without_baseline():
    c = sqlite3.connect(":memory:")
    with pytest.raises(SystemExit, match="0062"):
        gr.grade(c)


def test_grade_uses_only_canonical_frozen_rows(db):
    g = gr.grade(db)
    assert g["picks"] == 3
    assert g["spearman_vs_pick"]["consensus_pre_r1"]["rho"] == pytest.approx(1.0)
    assert g["spearman_vs_pick"]["apex_raw_pre_r1"]["rho"] == pytest.approx(1.0)
    assert g["spearman_vs_pick"]["apex_composite_pre_r1"]["rho"] == pytest.approx(0.5)
    h = g["hit_rate"]
    # pool excludes ghost (99), calibration (98) and v2.2 rows
    assert h["apex_composite"] == {"hits": 2, "pool": 5}      # top 3: D, A, C
    assert h["apex_raw"] == {"hits": 3, "pool": 5}            # top 3: A, B, C
    assert h["consensus_full_pool"] == {"hits": 2, "pool": 5}  # top 3: A, B, E
    assert g["predraft_tier_by_round"] == {"R1": {"ELITE": 1, "DAY3": 1}, "R2": {"DAY1": 1}}
    hh = g["head_to_head_apex_pool"]
    assert hh["consensus_closer"] + hh["apex_closer"] + hh["tie"] == 3
    assert g["largest_gaps"][0]["name"] == "B"                 # APEX 4th vs consensus 2nd
