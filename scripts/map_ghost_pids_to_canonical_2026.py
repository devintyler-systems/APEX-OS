"""
map_ghost_pids_to_canonical_2026.py — point ghost PIDs at their active twin in prospect_canonical_map.

Why
---
Ghost-PID cleanups (global_ghost_pid_cleanup, remediate_ghost_pids_csv_sync / 5ba5494) set duplicate
prospect rows to is_active=0 but never re-pointed source_player_map. Every source ranking still mapped
to a ghost was then dropped by build_consensus_2026's is_active=1 join, so the active twin lost that
source's vote (Jalen Huskey: 1581 active, rankings on ghosts 422/3659/4005 -> fresh rebuild #167 -> #677).

Fix (additive)
--------------
This script INSERTs alias -> canonical rows into prospect_canonical_map. It never updates or deletes
source_player_map, prospects or existing canonical-map rows. build_consensus_2026.fetch_prospect_ranks
resolves every mapped PID through prospect_canonical_map before the active filter.

Matching rule (deterministic, conservative)
-------------------------------------------
A ghost is mapped only when ALL hold:
  - it is season 1, is_active=0, has at least one source_player_map row, and has no canonical-map row;
  - exactly one ACTIVE season-1 prospect shares its name_key;
  - schools agree: equal after SCHOOL_ALIASES, or the ghost's school is unknown
    (NULL, 'Unknown', or a '__dedup_*' placeholder).
Everything else is reported (no twin / several twins / school conflict) and left alone.

Usage
-----
    python -m scripts.map_ghost_pids_to_canonical_2026 --apply 0
    python -m scripts.map_ghost_pids_to_canonical_2026 --apply 1

Verify
------
    sqlite3 data/edge/draftos.sqlite "SELECT COUNT(*) FROM prospect_canonical_map
      WHERE season_id=1 AND reason LIKE 'ghost_pid_remap%';"
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from draftos.config import PATHS

SEASON_ID = 1
REASON_PREFIX = "ghost_pid_remap s125"

# Spelling variants of the same school seen between ghost and active rows (ghost form -> canonical form).
SCHOOL_ALIASES = {
    "cal": "california",
    "florida international": "fiu",
    "john carroll university": "john carroll",
    "lsu": "louisiana state",
    "miami fl": "miami (fl)",
    "miami": "miami (fl)",
    "miami oh": "miami (oh)",
    "minnesota st-moorhead": "msu moorhead",
    "minnesota state-moorhead": "msu moorhead",
    "msu moorehead": "msu moorhead",
    "nc state": "north carolina state",
    "ole miss": "mississippi",
    "se louisiana": "southeastern louisiana",
    "smu": "southern methodist",
    "san jos state": "san jose state",
    "san josé state": "san jose state",
    "stephen f. austin state": "stephen f. austin",
    "tcu": "texas christian",
    "texas-san antonio": "utsa",
    "ucf": "central florida",
    "uconn": "connecticut",
    "usc": "southern california",
}


def norm_school(s: str | None) -> str | None:
    """Canonical lowercase school, or None when unknown."""
    if s is None:
        return None
    t = s.strip().lower()
    if not t or t == "unknown" or t.startswith("__dedup"):
        return None
    return SCHOOL_ALIASES.get(t, t)


def plan(conn: sqlite3.Connection) -> dict:
    conn.row_factory = sqlite3.Row
    ghosts = conn.execute(
        """
        SELECT p.prospect_id, p.name_key, p.display_name, p.position_group, p.school_canonical,
               (SELECT COUNT(*) FROM source_player_map m WHERE m.prospect_id = p.prospect_id) AS n_maps
        FROM prospects p
        WHERE p.season_id = ? AND p.is_active = 0
          AND EXISTS (SELECT 1 FROM source_player_map m WHERE m.prospect_id = p.prospect_id)
          AND NOT EXISTS (SELECT 1 FROM prospect_canonical_map c
                          WHERE c.season_id = p.season_id AND c.prospect_id = p.prospect_id)
        ORDER BY p.prospect_id
        """, (SEASON_ID,)).fetchall()
    active = defaultdict(list)
    for r in conn.execute(
            "SELECT prospect_id, name_key, display_name, position_group, school_canonical "
            "FROM prospects WHERE season_id=? AND is_active=1", (SEASON_ID,)):
        active[r["name_key"]].append(r)

    mapped, no_twin, multi, conflict = [], [], [], []
    for g in ghosts:
        twins = active.get(g["name_key"], [])
        if not twins:
            no_twin.append(g)
            continue
        if len(twins) > 1:
            multi.append((g, twins))
            continue
        t = twins[0]
        gs, ts = norm_school(g["school_canonical"]), norm_school(t["school_canonical"])
        if gs is not None and ts is not None and gs != ts:
            conflict.append((g, t))
            continue
        mapped.append((g, t))
    return {"mapped": mapped, "no_twin": no_twin, "multi": multi, "conflict": conflict}


def apply_plan(conn: sqlite3.Connection, p: dict) -> int:
    now = datetime.now(timezone.utc).isoformat()
    n = 0
    try:
        for g, t in p["mapped"]:
            reason = (f"{REASON_PREFIX} name_key={g['name_key']} ghost_school={g['school_canonical']} "
                      f"-> active {t['prospect_id']} ({t['position_group']}, {t['school_canonical']})")
            cur = conn.execute(
                "INSERT OR IGNORE INTO prospect_canonical_map "
                "(season_id, prospect_id, canonical_prospect_id, reason, created_at_utc) VALUES (?,?,?,?,?)",
                (SEASON_ID, g["prospect_id"], t["prospect_id"], reason, now))
            n += cur.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return n


def _backup(db: Path) -> Path:
    out = PATHS.root / "data" / "exports" / "backups"
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"draftos.sqlite.backup.ghost_pid_remap_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    shutil.copy2(db, dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Map ghost PIDs to their active twin (prospect_canonical_map).")
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db)
    ap.add_argument("--show", type=int, default=25, help="rows to print per section")
    args = ap.parse_args(argv)

    conn = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True)
    try:
        p = plan(conn)
        print(f"Target DB : {args.db}")
        print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}\n")
        print(f"Ghost PIDs with source mappings and no canonical-map row: "
              f"{sum(len(v) for v in p.values())}")
        print(f"  map -> active twin          : {len(p['mapped'])}")
        print(f"  no active twin (left alone) : {len(p['no_twin'])}")
        print(f"  several active twins (skip) : {len(p['multi'])}")
        print(f"  school conflict (skip)      : {len(p['conflict'])}")

        print(f"\nTo map (first {args.show}):")
        for g, t in p["mapped"][:args.show]:
            print(f"  ghost {g['prospect_id']:<5} {g['display_name']:<24} {str(g['school_canonical']):<22}"
                  f" -> {t['prospect_id']:<5} {t['position_group']:<5} {t['school_canonical']}")
        if p["multi"]:
            print("\nSkipped — several active twins (needs analyst review):")
            for g, ts in p["multi"]:
                print(f"  ghost {g['prospect_id']:<5} {g['display_name']:<24} -> "
                      + ", ".join(f"{t['prospect_id']} {t['position_group']}" for t in ts))
        if p["conflict"]:
            print("\nSkipped — school conflict (needs analyst review):")
            for g, t in p["conflict"]:
                print(f"  ghost {g['prospect_id']:<5} {g['display_name']:<24} {g['school_canonical']!s:<22}"
                      f" vs active {t['prospect_id']} {t['school_canonical']}")

        if not args.apply:
            print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
            return 0
        if not p["mapped"]:
            print("\nNothing to map.")
            return 0
        conn.close()
        print(f"\nBackup    : {_backup(args.db)}")
        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        n = apply_plan(conn, plan(conn))
        print(f"Inserted  : {n} prospect_canonical_map rows")
        print("Next      : python -m scripts.build_consensus_2026 --apply 0   (review before --apply 1)")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
