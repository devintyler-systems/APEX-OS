"""
tests/test_hide_drafted.py — Draft Mode excludes players taken in the real draft.

The remaining-board views subtract only drafted_picks_2026 (picks logged by hand in
Draft Mode). Every remaining-board reader in draftos/queries/draft_mode.py must also
drop draft_results picks by default, and keep them when exclude_actual_drafted=False
(mock drafts). Runs read-only against a copy of the committed DB.
"""
from __future__ import annotations

import shutil
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest

from draftos.queries import draft_mode as dm

REPO_DB = Path(__file__).resolve().parents[1] / "data" / "edge" / "draftos.sqlite"


def _is_real_db(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1_000_000:
        return False  # missing or an LFS pointer
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as c:
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master")}
    return {"draft_results", "v_draft_remaining_2026", "v_draft_team_board_2026"} <= names


pytestmark = pytest.mark.skipif(not _is_real_db(REPO_DB), reason="committed DB not available")


@pytest.fixture()
def db(tmp_path, monkeypatch):
    copy = tmp_path / "draftos.sqlite"
    shutil.copyfile(REPO_DB, copy)

    @contextmanager
    def _connect(*_a, **_k):
        conn = sqlite3.connect(copy)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    monkeypatch.setattr(dm, "connect", _connect)
    with sqlite3.connect(copy) as c:
        drafted = {r[0] for r in c.execute(
            "SELECT prospect_id FROM draft_results WHERE season_id = 1")}
        logged = c.execute("SELECT COUNT(*) FROM drafted_picks_2026").fetchone()[0]
        teams = [r[0] for r in c.execute(
            "SELECT DISTINCT team_id FROM v_draft_team_board_2026 ORDER BY team_id")]
    assert drafted, "draft_results is empty; nothing to test"
    return {"drafted": drafted, "logged": logged, "teams": teams}


def _pids(rows) -> set[int]:
    return {int(r["prospect_id"]) for r in rows}


def test_best_available_drops_real_picks_by_default(db):
    rows = dm.get_draft_remaining_board(seasonid=1, limit=2000)
    assert rows
    assert not (_pids(rows) & db["drafted"])


def test_best_available_keeps_real_picks_when_switched_off(db):
    off = _pids(dm.get_draft_remaining_board(seasonid=1, limit=2000, exclude_actual_drafted=False))
    on = _pids(dm.get_draft_remaining_board(seasonid=1, limit=2000))
    if db["logged"] == 0:
        # Nothing logged by hand: switching off restores exactly the real picks on the board.
        assert off - on == off & db["drafted"]
    assert off & db["drafted"], "real picks should appear when the filter is off"


def test_mendoza_and_bailey_not_best_available(db):
    top = dm.get_draft_remaining_board(seasonid=1, limit=10)
    names = {r["display_name"] for r in top}
    assert "Fernando Mendoza" not in names and "David Bailey" not in names


def test_team_board_drops_real_picks_for_every_team(db):
    for team in db["teams"]:
        rows = dm.get_draft_team_board(team_code=team, seasonid=1, limit=2000)
        assert not (_pids(rows) & db["drafted"]), team


def test_other_remaining_readers_drop_real_picks(db):
    team = db["teams"][0]
    readers = [
        dm.search_available_prospects(limit=2000),
        dm.search_available_prospects(name_search="a", limit=2000),
        dm.get_remaining_board(limit=2000),
        dm.get_team_fits(team, limit=2000),
        dm.get_value_plays(limit=2000),
        dm.get_value_plays(team_id=team, limit=2000),
        dm.get_pick_window_targets(team, list(range(1, 258)), limit=2000),
        dm.get_remaining_board_sandbox("test-sbx", limit=2000),
        dm.get_draft_remaining_board_sandbox("test-sbx", limit=2000),
    ]
    for i, rows in enumerate(readers):
        assert not (_pids(rows) & db["drafted"]), f"reader {i} returned a drafted player"


def test_actual_drafted_pids_matches_draft_results(db):
    assert dm.get_actual_drafted_pids() == db["drafted"]
