"""
tests/test_merge_active_duplicate_pids.py — scripts/merge_active_duplicate_pids_2026.

Covers the canonical rule order (score > draft > legacy map > source-position majority >
consensus_master), the review fallbacks, refusal when an alias holds a score, the apply step
(deactivate + canonical map + override_log), the explicit ghost map, and idempotent re-runs.
"""
from __future__ import annotations

import sqlite3

from scripts import merge_active_duplicate_pids_2026 as mg

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, season_id INTEGER, name_key TEXT,
  display_name TEXT, position_group TEXT, school_canonical TEXT, is_active INTEGER);
CREATE TABLE sources (source_id INTEGER PRIMARY KEY, source_name TEXT);
CREATE TABLE source_players (source_player_id INTEGER PRIMARY KEY, raw_position TEXT);
CREATE TABLE source_player_map (source_player_id INTEGER, prospect_id INTEGER);
CREATE TABLE source_rankings (source_id INTEGER, source_player_id INTEGER);
CREATE TABLE apex_scores (prospect_id INTEGER, season_id INTEGER, model_version TEXT);
CREATE TABLE draft_results (prospect_id INTEGER);
CREATE TABLE prospect_consensus_rankings (prospect_id INTEGER, season_id INTEGER,
  consensus_rank INTEGER, sources_covered INTEGER);
CREATE TABLE prospect_measurables (prospect_id INTEGER);
CREATE TABLE prospect_tags (prospect_id INTEGER);
CREATE TABLE team_prospect_fit (prospect_id INTEGER);
CREATE TABLE prospect_canonical_map (season_id INTEGER NOT NULL, prospect_id INTEGER NOT NULL,
  canonical_prospect_id INTEGER NOT NULL, reason TEXT NOT NULL, created_at_utc TEXT NOT NULL,
  PRIMARY KEY (season_id, prospect_id));
CREATE TABLE override_log (log_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  model_version TEXT NOT NULL, override_type TEXT, field_changed TEXT, old_value TEXT,
  new_value TEXT, magnitude REAL, rationale TEXT, applied_at TEXT, applied_by TEXT);
INSERT INTO sources VALUES (35, 'consensus_master_2026'), (1, 'pff_2026');
"""
_spid = [1000]


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_DDL)
    return c


def _p(c, pid, nk, pos, active=1, school="X"):
    c.execute("INSERT INTO prospects VALUES (?,1,?,?,?,?,?)", (pid, nk, nk, pos, school, active))


def _src(c, pid, raw_pos, source_id=1):
    _spid[0] += 1
    c.execute("INSERT INTO source_players VALUES (?,?)", (_spid[0], raw_pos))
    c.execute("INSERT INTO source_player_map VALUES (?,?)", (_spid[0], pid))
    c.execute("INSERT INTO source_rankings VALUES (?,?)", (source_id, _spid[0]))


def _decisions(c):
    p = mg.plan(c)
    return ({m["cluster"]["name_key"]: (m["canon"], m["rule"][:2]) for m in p["merges"]},
            {cl["name_key"] for cl, _ in p["review"]})


def test_rule_order():
    c = _db()
    _p(c, 1, "scored", "QB"); _p(c, 2, "scored", "LB")
    c.execute("INSERT INTO apex_scores VALUES (1, 1, 'apex_v2.3')")
    _p(c, 3, "posmatch", "LB"); _p(c, 4, "posmatch", "QB")
    _src(c, 3, "QB"); _src(c, 4, "QB")
    _p(c, 5, "legacy", "WR"); _p(c, 6, "legacy", "WR")
    c.execute("INSERT INTO prospect_canonical_map VALUES (1, 6, 5, 'old', 'x')")
    _p(c, 7, "cm", "WR"); _p(c, 8, "cm", "TE")
    _src(c, 7, "WR", 35); _src(c, 8, "TE")
    merges, review = _decisions(c)
    assert merges["scored"] == (1, "R1")
    assert merges["posmatch"] == (4, "R4")
    assert merges["legacy"] == (5, "R3")
    assert merges["cm"] == (7, "R5")
    assert review == set()


def test_review_when_evidence_is_thin_or_split():
    c = _db()
    _p(c, 1, "thin", "CB"); _p(c, 2, "thin", "S"); _src(c, 1, "S")        # one source row only
    _p(c, 3, "nomatch", "LB"); _p(c, 4, "nomatch", "QB")
    for _ in range(3):
        _src(c, 3, "RB")                                                 # majority RB, no RB pid
    _p(c, 5, "twoscored", "QB"); _p(c, 6, "twoscored", "LB")
    c.execute("INSERT INTO apex_scores VALUES (5, 1, 'apex_v2.3'), (6, 1, 'apex_v2.3')")
    merges, review = _decisions(c)
    assert merges == {} and review == {"thin", "nomatch", "twoscored"}


def test_alias_with_draft_result_is_not_dropped():
    c = _db()
    _p(c, 1, "x", "QB"); _p(c, 2, "x", "LB")
    c.execute("INSERT INTO apex_scores VALUES (1, 1, 'apex_v2.3')")
    c.execute("INSERT INTO draft_results VALUES (2)")
    merges, review = _decisions(c)
    assert merges == {} and review == {"x"}


def test_apply_and_rerun():
    c = _db()
    _p(c, 1197, "jackstrand", "LB"); _p(c, 4296, "jackstrand", "QB")
    _src(c, 1197, "QB"); _src(c, 4296, "QB", 35)
    _p(c, 196, "barionbrown", "WR"); _p(c, 4486, "barionbrown", "WR", active=0, school="Miami")
    n = mg.apply_plan(c, mg.plan(c))
    assert n == {"deactivated": 1, "mapped": 2, "logged": 2}
    assert c.execute("SELECT is_active FROM prospects WHERE prospect_id=1197").fetchone()[0] == 0
    assert dict(c.execute("SELECT prospect_id, canonical_prospect_id FROM prospect_canonical_map")
                .fetchall()) == {1197: 4296, 4486: 196}
    assert c.execute("SELECT COUNT(*) FROM override_log WHERE override_type='IDENTITY_MERGE'"
                     ).fetchone()[0] == 2
    p = mg.plan(c)
    assert p["merges"] == [] and p["ghosts"] == []


def test_position_families():
    assert mg.fam("OC") == mg.fam("OL") == "OL"
    assert mg.fam("ED") == "EDGE" and mg.fam("DI") == "DL" and mg.fam("PK") == "ST"
