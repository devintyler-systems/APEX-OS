"""
tests/test_freeze_consensus_benchmark.py — migration 0062 + scripts/freeze_consensus_benchmark_2026.

Covers: freezing copies every consensus row with active_rank over active prospects only,
idempotent re-runs, refusal when the live consensus is not the expected pre-draft build or
the migration is missing, and the immutability triggers on both benchmark tables.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from scripts import freeze_consensus_benchmark_2026 as fz

MIGRATION = Path(__file__).resolve().parents[1] / "draftos/db/migrations/0062_consensus_benchmarks.sql"
BUILT = fz.EXPECTED_BUILT_AT

_DDL = """
CREATE TABLE meta_migrations (name TEXT);
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, display_name TEXT, position_group TEXT,
                        is_active INTEGER);
CREATE TABLE prospect_consensus_rankings (
  consensus_id INTEGER PRIMARY KEY, season_id INTEGER, prospect_id INTEGER, consensus_rank INTEGER,
  score REAL, sources_covered INTEGER, avg_rank REAL, median_rank REAL, min_rank INTEGER,
  max_rank INTEGER, explain_json TEXT, created_at TEXT, updated_at TEXT, tier TEXT,
  reason_chips_json TEXT, rank_std_dev REAL, dispersion_penalty REAL, weighted_base_score REAL,
  is_active INTEGER);
"""


def _db(migrated: bool = True, built: str = BUILT) -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_DDL)
    # pid 2 is inactive: kept in the benchmark, but takes no active_rank
    for pid, name, active in [(1, "A", 1), (2, "Ghost", 0), (3, "C", 1)]:
        c.execute("INSERT INTO prospects VALUES (?,?,?,?)", (pid, name, "S", active))
        c.execute(
            "INSERT INTO prospect_consensus_rankings (season_id, prospect_id, consensus_rank, score, "
            "sources_covered, created_at, updated_at, is_active) VALUES (1,?,?,?,5,?,?,1)",
            (pid, pid, 100 - pid, built, built))
    if migrated:
        c.executescript(MIGRATION.read_text())
        c.execute("INSERT INTO meta_migrations VALUES (?)", (fz.MIGRATION_NAME,))
    c.commit()
    return c


def test_freeze_copies_all_rows_and_ranks_active_only():
    c = _db()
    plan = fz.check_ready(c)
    assert plan == {"already_frozen": False, "row_count": 3, "active_row_count": 2,
                    "source_built_at": BUILT}
    assert fz.freeze(c, plan) == 3
    rows = {r["prospect_id"]: r for r in c.execute("SELECT * FROM prospect_consensus_benchmarks")}
    assert (rows[1]["active_rank"], rows[2]["active_rank"], rows[3]["active_rank"]) == (1, None, 2)
    assert rows[2]["prospect_is_active_at_freeze"] == 0
    assert rows[3]["consensus_rank"] == 3 and rows[3]["score"] == 97
    assert rows[1]["source_updated_at"] == BUILT


def test_rerun_is_noop():
    c = _db()
    fz.freeze(c, fz.check_ready(c))
    again = fz.check_ready(c)
    assert again["already_frozen"] is True
    assert again["meta"]["row_count"] == 3


def test_refuses_wrong_build():
    c = _db(built="2026-12-16T00:00:00+00:00")
    with pytest.raises(fz.Refused, match="not the expected pre-draft build"):
        fz.check_ready(c)


def test_refuses_mixed_builds():
    c = _db()
    c.execute("UPDATE prospect_consensus_rankings SET updated_at='later' WHERE prospect_id=3")
    with pytest.raises(fz.Refused):
        fz.check_ready(c)


def test_refuses_without_migration():
    with pytest.raises(fz.Refused, match="not applied"):
        fz.check_ready(_db(migrated=False))


@pytest.mark.parametrize("sql", [
    "UPDATE prospect_consensus_benchmarks SET score = 0",
    "DELETE FROM prospect_consensus_benchmarks",
    "UPDATE consensus_benchmark_meta SET label = 'x'",
    "DELETE FROM consensus_benchmark_meta",
])
def test_benchmark_is_immutable(sql):
    c = _db()
    fz.freeze(c, fz.check_ready(c))
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        c.execute(sql)
