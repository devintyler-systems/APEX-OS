"""tests/test_seed_draft_results_r3_r7.py — scripts/seed_draft_results_r3_r7_2026."""
from __future__ import annotations

import sqlite3

from scripts import seed_draft_results_r3_r7_2026 as sd

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, season_id INTEGER, name_key TEXT,
  is_active INTEGER);
CREATE TABLE draft_results (result_id INTEGER PRIMARY KEY, prospect_id INTEGER NOT NULL,
  season_id INTEGER NOT NULL, pick_overall INTEGER NOT NULL, pick_round INTEGER NOT NULL,
  pick_in_round INTEGER NOT NULL, team_name TEXT NOT NULL, team_abbrev TEXT, notes TEXT,
  UNIQUE(prospect_id, season_id), UNIQUE(season_id, pick_overall));
"""


def _db(active=True):
    c = sqlite3.connect(":memory:")
    c.executescript(_DDL)
    for _, _, _, pid, player, *_ in sd.PICKS:
        if pid is not None:
            _, key = sd.name_norm_and_key(player)
            c.execute("INSERT INTO prospects VALUES (?,1,?,?)", (pid, key, 1 if active else 0))
    return c


def test_embedded_list_is_complete_and_consistent():
    assert [p[0] for p in sd.PICKS] == list(range(64, 258))
    assert {p[7] for p in sd.PICKS} <= set(sd.TEAM_ABBREV)
    assert len(sd.TEAM_ABBREV) == 32
    assert sum(p[3] is None for p in sd.PICKS) == 5
    pids = [p[3] for p in sd.PICKS if p[3] is not None]
    assert len(pids) == len(set(pids))


def test_check_matches_all_and_skips_unmatched():
    rows, skipped, problems = sd._check(_db())
    assert problems == [] and len(rows) == 189 and len(skipped) == 5


def test_refuses_when_pid_inactive_or_renamed():
    c = _db(active=False)
    assert sd._check(c)[2]
    c = _db()
    c.execute("UPDATE prospects SET name_key='someoneelse' WHERE prospect_id=?", (sd.PICKS[0][3],))
    assert any("name_key" in p for p in sd._check(c)[2])


def test_refuses_conflicting_existing_pick():
    c = _db()
    c.execute("INSERT INTO draft_results (prospect_id, season_id, pick_overall, pick_round, pick_in_round,"
              " team_name) VALUES (99999, 1, 64, 2, 32, 'X')")
    assert any("pick 64" in p for p in sd._check(c)[2])
