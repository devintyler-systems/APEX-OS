"""
freeze_consensus_benchmark_2026.py — freeze the 2026 pre-draft consensus as an immutable benchmark.

Why
---
prospect_consensus_rankings is derived data: build_consensus_2026.py rebuilds it with a
full DELETE + INSERT. The table on main is the 2026-04-24 pre-draft build. A fresh rebuild
today moves 584 of 787 active prospects (top 64 unchanged, some 300-500 spots) and would
silently rewrite the board the post-draft audit grades APEX against. This script copies
that build, row for row, into prospect_consensus_benchmarks (migration 0062) under the key
'pre_draft_2026'. Triggers make the copy immutable.

Guards
------
  - Migration 0062 must be applied (python -m draftos.db.migrate).
  - The live consensus must be a single build whose updated_at equals EXPECTED_BUILT_AT
    (the 2026-04-24 pre-draft build). Anything else -> REFUSED (exit 2): someone already
    rebuilt, and freezing that would freeze the wrong board.
  - If the benchmark already exists: verify its row count against the meta row and exit 0
    (idempotent; nothing is written).

What --apply 1 does
-------------------
  1. Backs up the DB (data/exports/backups/).
  2. One transaction: INSERT one consensus_benchmark_meta row + one benchmark row per
     consensus row (all 1,041, including rows whose prospect is now inactive). active_rank
     re-numbers 1..N over prospects active at freeze, in stored consensus_rank order.
  3. Commits, or rolls back everything on error.

Usage
-----
    python -m draftos.db.migrate
    python -m scripts.freeze_consensus_benchmark_2026 --apply 0
    python -m scripts.freeze_consensus_benchmark_2026 --apply 1

Verify
------
    sqlite3 data/edge/draftos.sqlite "SELECT benchmark_key, row_count, active_row_count, source_built_at
      FROM consensus_benchmark_meta;"
    sqlite3 data/edge/draftos.sqlite "SELECT active_rank, prospect_id, consensus_rank, score
      FROM prospect_consensus_benchmarks WHERE benchmark_key='pre_draft_2026' ORDER BY active_rank LIMIT 5;"
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from draftos.config import PATHS

SEASON_ID         = 1
BENCHMARK_KEY     = "pre_draft_2026"
LABEL             = "2026 pre-draft consensus (build of 2026-04-24)"
DESCRIPTION       = (
    "Live prospect_consensus_rankings as of the 2026 NFL Draft: built 2026-04-24 14:07 UTC by "
    "build_consensus_2026.py (Session 118 code, consensus_master_2026 anchor), before the "
    "ghost-PID remediation in 5ba5494. Benchmark for the post-draft audit."
)
EXPECTED_BUILT_AT = "2026-04-24T14:07:17.175385+00:00"
MIGRATION_NAME    = "0062_consensus_benchmarks"
FROZEN_BY         = "freeze_consensus_benchmark_2026"

COPY_COLS = [
    "prospect_id", "consensus_rank", "score", "weighted_base_score", "tier", "sources_covered",
    "avg_rank", "median_rank", "min_rank", "max_rank", "rank_std_dev", "dispersion_penalty",
    "explain_json", "reason_chips_json",
]


class Refused(Exception):
    pass


def check_ready(conn: sqlite3.Connection, expected_built_at: str = EXPECTED_BUILT_AT) -> dict:
    """Return the existing meta row (frozen already), or the plan summary. Raise Refused."""
    if not conn.execute("SELECT 1 FROM meta_migrations WHERE name=?", (MIGRATION_NAME,)).fetchone():
        raise Refused(f"migration {MIGRATION_NAME} not applied — run: python -m draftos.db.migrate")

    existing = conn.execute(
        "SELECT * FROM consensus_benchmark_meta WHERE benchmark_key=? AND season_id=?",
        (BENCHMARK_KEY, SEASON_ID)).fetchone()
    if existing is not None:
        n = conn.execute(
            "SELECT COUNT(*) FROM prospect_consensus_benchmarks WHERE benchmark_key=? AND season_id=?",
            (BENCHMARK_KEY, SEASON_ID)).fetchone()[0]
        if n != existing["row_count"]:
            raise Refused(f"benchmark exists but holds {n} rows, meta says {existing['row_count']}")
        return {"already_frozen": True, "meta": dict(existing)}

    builds = conn.execute(
        "SELECT DISTINCT updated_at FROM prospect_consensus_rankings WHERE season_id=?",
        (SEASON_ID,)).fetchall()
    built = [r[0] for r in builds]
    if built != [expected_built_at]:
        raise Refused(
            f"live consensus is not the expected pre-draft build: updated_at={built} "
            f"(expected [{expected_built_at}]). Freezing it would freeze the wrong board.")

    rows = conn.execute(
        "SELECT COUNT(*), SUM(p.is_active=1) FROM prospect_consensus_rankings r "
        "JOIN prospects p USING(prospect_id) WHERE r.season_id=?", (SEASON_ID,)).fetchone()
    total = conn.execute(
        "SELECT COUNT(*) FROM prospect_consensus_rankings WHERE season_id=?", (SEASON_ID,)).fetchone()[0]
    if rows[0] != total:
        raise Refused(f"{total - rows[0]} consensus rows have no prospects row")
    return {"already_frozen": False, "row_count": total, "active_row_count": int(rows[1] or 0),
            "source_built_at": expected_built_at}


def freeze(conn: sqlite3.Connection, plan: dict) -> int:
    now = datetime.now(timezone.utc).isoformat()
    src = conn.execute(
        f"SELECT r.consensus_id, r.updated_at, p.is_active AS p_active, "
        f"{', '.join('r.' + c for c in COPY_COLS)} "
        "FROM prospect_consensus_rankings r JOIN prospects p USING(prospect_id) "
        "WHERE r.season_id=? ORDER BY r.consensus_rank, r.prospect_id", (SEASON_ID,)).fetchall()
    try:
        conn.execute(
            "INSERT INTO consensus_benchmark_meta (benchmark_key, season_id, label, description, "
            "source_table, source_built_at, row_count, active_row_count, frozen_at, frozen_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (BENCHMARK_KEY, SEASON_ID, LABEL, DESCRIPTION, "prospect_consensus_rankings",
             plan["source_built_at"], plan["row_count"], plan["active_row_count"], now, FROZEN_BY))
        active_rank = 0
        cols = COPY_COLS + ["benchmark_key", "season_id", "active_rank",
                            "prospect_is_active_at_freeze", "source_consensus_id",
                            "source_updated_at", "frozen_at"]
        sql = (f"INSERT INTO prospect_consensus_benchmarks ({', '.join(cols)}) "
               f"VALUES ({', '.join('?' * len(cols))})")
        for r in src:
            is_active = 1 if r["p_active"] == 1 else 0
            if is_active:
                active_rank += 1
            conn.execute(sql, [r[c] for c in COPY_COLS] + [
                BENCHMARK_KEY, SEASON_ID, active_rank if is_active else None,
                is_active, r["consensus_id"], r["updated_at"], now])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(src)


def _backup(db: Path) -> Path:
    out_dir = PATHS.root / "data" / "exports" / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = out_dir / f"draftos.sqlite.backup.freeze_consensus_{ts}"
    shutil.copy2(db, dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Freeze the 2026 pre-draft consensus benchmark.")
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db)
    args = ap.parse_args(argv)

    conn = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        print(f"Target DB : {args.db}")
        print(f"Benchmark : {BENCHMARK_KEY} (season_id={SEASON_ID})")
        print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}")
        try:
            plan = check_ready(conn)
        except Refused as e:
            print(f"\nREFUSED: {e}\nNothing written.")
            return 2
        if plan["already_frozen"]:
            m = plan["meta"]
            print(f"\nAlready frozen at {m['frozen_at']}: {m['row_count']} rows "
                  f"({m['active_row_count']} active), source build {m['source_built_at']}. Nothing to do.")
            return 0

        top = conn.execute(
            "SELECT r.consensus_rank, p.display_name, p.position_group FROM prospect_consensus_rankings r "
            "JOIN prospects p USING(prospect_id) WHERE r.season_id=? AND p.is_active=1 "
            "ORDER BY r.consensus_rank LIMIT 5", (SEASON_ID,)).fetchall()
        print(f"\nSource build : {plan['source_built_at']}")
        print(f"Rows to freeze: {plan['row_count']} ({plan['active_row_count']} on active prospects, "
              f"{plan['row_count'] - plan['active_row_count']} on inactive — kept for fidelity, active_rank NULL)")
        print("Top 5 (active):")
        for i, r in enumerate(top, 1):
            print(f"  active #{i}  stored #{r['consensus_rank']:<4} {r['display_name']} ({r['position_group']})")

        if not args.apply:
            print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
            return 0

        conn.close()
        print(f"\nBackup    : {_backup(args.db)}")
        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        n = freeze(conn, plan)
        print(f"Frozen    : {n} rows into prospect_consensus_benchmarks ('{BENCHMARK_KEY}')")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
