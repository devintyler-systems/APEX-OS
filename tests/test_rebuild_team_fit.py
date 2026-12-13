"""
tests/test_rebuild_team_fit.py — delete-and-rewrite guard in scripts/rebuild_team_fit_2026.

_rows_to_drop() must separate fit rows the rewrite will drop because the
prospect left the universe (inactive) from rows dropped because an ACTIVE
prospect has no apex_v2.3 score row (score loss, which blocks --apply 1).
"""
from __future__ import annotations

import sqlite3

from scripts import rebuild_team_fit_2026 as rb

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER, season_id INTEGER, display_name TEXT, is_active INTEGER);
CREATE TABLE apex_scores (prospect_id INTEGER, season_id INTEGER, model_version TEXT);
CREATE TABLE team_prospect_fit (prospect_id INTEGER, team_id TEXT, season_id INTEGER);
"""


def _conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_DDL)
    people = [(1, "Kept", 1), (2, "Inactive", 0), (3, "Active Unscored", 1), (4, "Active v2.2 Only", 1)]
    c.executemany("INSERT INTO prospects VALUES (?,1,?,?)", people)
    c.executemany("INSERT INTO apex_scores VALUES (?,1,?)",
                  [(1, "apex_v2.3"), (2, "apex_v2.3"), (4, "apex_v2.2")])
    for pid in (1, 2, 3, 4):
        c.executemany("INSERT INTO team_prospect_fit VALUES (?,?,1)", [(pid, "AAA"), (pid, "BBB")])
    c.execute("INSERT INTO team_prospect_fit VALUES (3, 'AAA', 2)")  # other season: ignored
    return c


def test_rows_to_drop_splits_inactive_from_active_unscored():
    dropped, unscored = rb._rows_to_drop(_conn(), [{"prospect_id": 1}])
    assert [d[0] for d in dropped] == [2]
    assert sorted(u[0] for u in unscored) == [3, 4]
    assert all(n == 2 for _, _, n in unscored)  # season_id=2 row not counted


def test_nothing_dropped_when_universe_covers_table():
    dropped, unscored = rb._rows_to_drop(_conn(), [{"prospect_id": p} for p in (1, 2, 3, 4)])
    assert dropped == [] and unscored == []


def test_missing_table_is_not_an_error():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    assert rb._rows_to_drop(c, []) == ([], [])
