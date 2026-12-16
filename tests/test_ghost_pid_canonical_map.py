"""
tests/test_ghost_pid_canonical_map.py — scripts/map_ghost_pids_to_canonical_2026 + the
canonical-map resolution in build_consensus_2026.fetch_prospect_ranks.

Covers: a ghost's rankings are credited to its single active twin; school aliases and unknown
schools match; school conflicts and several twins are skipped; re-runs insert nothing; active PIDs
are never redirected by legacy canonical-map rows; one vote per source (best rank kept).
"""
from __future__ import annotations

import sqlite3

from scripts import build_consensus_2026 as bc
from scripts import map_ghost_pids_to_canonical_2026 as mg

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, season_id INTEGER, name_key TEXT,
                        display_name TEXT, position_group TEXT, school_canonical TEXT, is_active INTEGER);
CREATE TABLE sources (source_id INTEGER PRIMARY KEY, source_name TEXT, is_active INTEGER);
CREATE TABLE source_player_map (map_id INTEGER PRIMARY KEY, source_player_id INTEGER, prospect_id INTEGER);
CREATE TABLE source_rankings (source_id INTEGER, source_player_id INTEGER, season_id INTEGER,
                              overall_rank INTEGER, ranking_date TEXT);
CREATE TABLE prospect_canonical_map (season_id INTEGER NOT NULL, prospect_id INTEGER NOT NULL,
  canonical_prospect_id INTEGER NOT NULL, reason TEXT NOT NULL, created_at_utc TEXT NOT NULL,
  PRIMARY KEY (season_id, prospect_id));
"""

PROSPECTS = [
    # pid, name_key, pos, school, active
    (1581, "jalenhuskey", "CB", "Maryland", 1),
    (422, "jalenhuskey", "S", "Maryland", 0),        # ghost, same school -> map
    (4005, "jalenhuskey", "S", "__dedup_4005__", 0),  # ghost, unknown school -> map
    (196, "barionbrown", "WR", "Louisiana State", 1),
    (4486, "barionbrown", "WR", "Miami", 0),          # school conflict -> skip
    (90, "aaronanderson", "WR", "Louisiana State", 1),
    (91, "aaronanderson", "WR", "LSU", 0),            # alias -> map
    (1197, "jackstrand", "LB", "MSU Moorhead", 1),
    (4296, "jackstrand", "QB", "MSU Moorhead", 1),
    (4494, "jackstrand", "LB", "Unknown", 0),         # two active twins -> skip
    (77, "nobody", "S", "Iowa", 0),                   # no active twin -> left alone
]


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_DDL)
    for pid, nk, pos, sch, act in PROSPECTS:
        c.execute("INSERT INTO prospects VALUES (?,?,?,?,?,?,?)", (pid, 1, nk, nk, pos, sch, act))
    c.executemany("INSERT INTO sources VALUES (?,?,1)", [(1, "pff_2026"), (2, "espn_2026")])
    # each prospect gets one source_player per source, spid = pid*10 + source
    for pid, *_ in PROSPECTS:
        for sid in (1, 2):
            c.execute("INSERT INTO source_player_map (source_player_id, prospect_id) VALUES (?,?)",
                      (pid * 10 + sid, pid))
    return c


def _rank(c, pid, sid, rk):
    c.execute("INSERT INTO source_rankings VALUES (?,?,1,?,'2026-04-20')", (sid, pid * 10 + sid, rk))


def test_plan_classifies_ghosts():
    p = mg.plan(_db())
    assert sorted(g["prospect_id"] for g, _ in p["mapped"]) == [91, 422, 4005]
    assert [g["prospect_id"] for g, _ in p["conflict"]] == [4486]
    assert [g["prospect_id"] for g, _ in p["multi"]] == [4494]
    assert [g["prospect_id"] for g in p["no_twin"]] == [77]


def test_apply_is_idempotent():
    c = _db()
    assert mg.apply_plan(c, mg.plan(c)) == 3
    assert mg.plan(c)["mapped"] == []
    assert mg.apply_plan(c, mg.plan(c)) == 0
    assert c.execute("SELECT canonical_prospect_id FROM prospect_canonical_map WHERE prospect_id=422"
                     ).fetchone()[0] == 1581


def test_consensus_credits_ghost_rankings_to_twin():
    c = _db()
    _rank(c, 1581, 1, 300)   # twin's own pff rank
    _rank(c, 422, 2, 150)    # espn rank sits on the ghost
    assert bc.fetch_prospect_ranks(c, 1).get(1581) == [(1, 300)]
    mg.apply_plan(c, mg.plan(c))
    assert bc.fetch_prospect_ranks(c, 1)[1581] == [(1, 300), (2, 150)]


def test_one_vote_per_source_keeps_best_rank():
    c = _db()
    _rank(c, 1581, 1, 300)
    _rank(c, 4005, 1, 120)   # same source on a ghost
    mg.apply_plan(c, mg.plan(c))
    assert bc.fetch_prospect_ranks(c, 1)[1581] == [(1, 120)]


def test_active_pid_never_redirected():
    c = _db()
    _rank(c, 90, 1, 50)
    # legacy row naming an ACTIVE pid as alias of an inactive one must not move its rankings
    c.execute("INSERT INTO prospect_canonical_map VALUES (1, 90, 91, 'legacy', 'x')")
    ranks = bc.fetch_prospect_ranks(c, 1)
    assert ranks[90] == [(1, 50)] and 91 not in ranks


def test_school_alias_and_unknown():
    assert mg.norm_school("LSU") == mg.norm_school("Louisiana State")
    assert mg.norm_school("Unknown") is None and mg.norm_school("__dedup_12__") is None
    assert mg.norm_school("Miami") != mg.norm_school("Louisiana State")
