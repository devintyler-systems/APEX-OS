"""
restore_lost_apex_scores_2026.py — restore 8 active prospects' apex_v2.3 rows lost in 5ba5494.

What happened
-------------
Commit 5ba5494 ("ghost PID remediation + full top-300 re-score on apex_v2.3",
2026-04-24 17:46 PT) ran forced re-scores. The force path in
run_apex_scoring_2026.py COMMITTED a DELETE of each prospect's apex_scores +
divergence_flags rows before calling the API. Where the call failed, the
prospect was left with no v2.3 row. Eight ACTIVE prospects were dropped this
way (the other 54 rows that commit removed belonged to ghost PIDs it correctly
deactivated). Positions and is_active did not change for these eight.

Consequences:
  - team_prospect_fit rebuild would silently drop their fit rows.
  - draft_results for Gabe Jacas (#55) and Davison Igbinosun (#62) has NULL
    apex_score_at_draft (the 2 gaps in 61/63 coverage), because migration 0061
    seeded draft_results after the loss.

Source of truth for the restore
-------------------------------
The DB committed at 4365c83 (2026-04-24 07:33 PT), the last commit before the
loss. Every row restored is the exact row that existed then, with its original
apex_id / div_id when free. No re-scoring: a re-score now would use information
that did not exist on draft night and corrupt the post-draft audit baseline.

What --apply 1 does
-------------------
  1. Backs up the DB (data/exports/backups/).
  2. In one transaction:
     a. INSERT the source apex_scores row for each prospect that has no v2.3 row.
     b. INSERT the source v2.3 divergence_flags row when the prospect has none.
     c. Backfill draft_results.apex_score_at_draft / apex_tier_at_draft (and
        divergence_at_draft when NULL) for restored prospects whose draft row
        has NULL apex_score_at_draft — only when the restored score was produced
        before that pick's round started.
     d. One override_log row per change (override_type='RESTORE').
  3. Commits, or rolls back everything on any error.

Safety / idempotency
--------------------
  - Aborts (exit 2) if any target prospect is missing, inactive, or its
    position_group differs from the source DB.
  - Skips a prospect that already has a v2.3 row: identical row → ALREADY
    RESTORED; different row → SUPERSEDED (a newer score is never overwritten).
  - Re-running after a successful apply changes nothing.

Usage
-----
    python -m scripts.restore_lost_apex_scores_2026 --apply 0
    python -m scripts.restore_lost_apex_scores_2026 --apply 1

    # Without git available, point at an extracted copy of the 4365c83 DB:
    #   git show 4365c83:data/edge/draftos.sqlite > draftos_4365c83.sqlite
    python -m scripts.restore_lost_apex_scores_2026 --source-db draftos_4365c83.sqlite --apply 0

Verify
------
    sqlite3 data/edge/draftos.sqlite "SELECT prospect_id, apex_id, apex_composite, apex_tier
      FROM apex_scores WHERE model_version='apex_v2.3'
      AND prospect_id IN (18,36,37,38,65,74,141,3593);"
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from draftos.config import PATHS

SEASON_ID     = 1
MODEL_VERSION = "apex_v2.3"
SOURCE_COMMIT = "4365c83"
LOSS_COMMIT   = "5ba5494"
DB_REPO_PATH  = "data/edge/draftos.sqlite"
APPLIED_BY    = "restore_lost_apex_scores_2026"

RESTORE_PIDS: dict[int, str] = {
    18:   "Gabe Jacas",
    36:   "Davison Igbinosun",
    37:   "Devin Moore",
    38:   "Jermod Mccoy",
    65:   "Chris Brazzell",
    74:   "Keith Abney",
    141:  "Jonah Coleman",
    3593: "Will Lee",
}

# Start of each round of the 2026 draft, UTC (R1 Thu 4/23 8pm ET; R2-3 Fri 4/24 7pm ET;
# R4-7 Sat 4/25 12pm ET). A restored score backfills draft_results only if it
# was produced before its pick's round started.
ROUND_START_UTC: dict[int, str] = {
    1: "2026-04-24T00:00:00+00:00",
    2: "2026-04-24T23:00:00+00:00",
    3: "2026-04-24T23:00:00+00:00",
    4: "2026-04-25T16:00:00+00:00",
    5: "2026-04-25T16:00:00+00:00",
    6: "2026-04-25T16:00:00+00:00",
    7: "2026-04-25T16:00:00+00:00",
}

RATIONALE = (
    f"Restored from DB at commit {SOURCE_COMMIT}. Row was dropped in {LOSS_COMMIT} when the "
    f"forced re-score committed its DELETE before the API call and the call failed. Prospect "
    f"stayed is_active=1 with unchanged position. Original draft-night row restored as-is "
    f"(no re-score) to keep the post-draft audit baseline intact."
)


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

@dataclass
class Plan:
    apex_inserts:    list[dict] = field(default_factory=list)
    div_inserts:     list[dict] = field(default_factory=list)
    draft_backfills: list[dict] = field(default_factory=list)
    skipped:         list[str]  = field(default_factory=list)
    errors:          list[str]  = field(default_factory=list)


def _cols(conn, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _row_dict(cur_row, cols) -> dict:
    return {c: cur_row[c] for c in cols}


def _parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_plan(src: sqlite3.Connection, dst: sqlite3.Connection,
               pids: dict[int, str] = RESTORE_PIDS) -> Plan:
    plan = Plan()
    apex_cols = [c for c in _cols(src, "apex_scores") if c in set(_cols(dst, "apex_scores"))]
    div_cols  = [c for c in _cols(src, "divergence_flags") if c in set(_cols(dst, "divergence_flags"))]

    for pid, name in pids.items():
        tgt = dst.execute(
            "SELECT display_name, position_group, is_active FROM prospects "
            "WHERE prospect_id=? AND season_id=?", (pid, SEASON_ID)).fetchone()
        org = src.execute(
            "SELECT position_group FROM prospects WHERE prospect_id=? AND season_id=?",
            (pid, SEASON_ID)).fetchone()
        if tgt is None:
            plan.errors.append(f"pid={pid} {name}: not in target prospects")
            continue
        if tgt["is_active"] != 1:
            plan.errors.append(f"pid={pid} {name}: target is_active={tgt['is_active']}")
            continue
        if org is None or org["position_group"] != tgt["position_group"]:
            plan.errors.append(
                f"pid={pid} {name}: position changed "
                f"({org['position_group'] if org else None} -> {tgt['position_group']})")
            continue

        src_rows = src.execute(
            f"SELECT {', '.join(apex_cols)} FROM apex_scores "
            "WHERE prospect_id=? AND season_id=? AND model_version=?",
            (pid, SEASON_ID, MODEL_VERSION)).fetchall()
        if len(src_rows) != 1:
            plan.errors.append(f"pid={pid} {name}: source has {len(src_rows)} {MODEL_VERSION} rows")
            continue
        apex = _row_dict(src_rows[0], apex_cols)

        existing = dst.execute(
            "SELECT apex_id, apex_composite, scored_at FROM apex_scores "
            "WHERE prospect_id=? AND season_id=? AND model_version=?",
            (pid, SEASON_ID, MODEL_VERSION)).fetchone()
        if existing is not None:
            same = (existing["scored_at"] == apex["scored_at"]
                    and existing["apex_composite"] == apex["apex_composite"])
            plan.skipped.append(
                f"pid={pid} {name}: {'ALREADY RESTORED' if same else 'SUPERSEDED'} "
                f"(apex_id={existing['apex_id']}, {existing['apex_composite']})")
            restored_apex = dict(apex) if same else None
        else:
            if dst.execute("SELECT 1 FROM apex_scores WHERE apex_id=?", (apex["apex_id"],)).fetchone():
                apex["_orig_apex_id"] = apex.pop("apex_id")  # id taken: let SQLite assign one
            apex["_name"] = name
            plan.apex_inserts.append(apex)
            restored_apex = apex

        # divergence_flags: restore only when the prospect has no v2.3 row
        has_div = dst.execute(
            "SELECT 1 FROM divergence_flags WHERE prospect_id=? AND season_id=? AND model_version=?",
            (pid, SEASON_ID, MODEL_VERSION)).fetchone()
        src_div = src.execute(
            f"SELECT {', '.join(div_cols)} FROM divergence_flags "
            "WHERE prospect_id=? AND season_id=? AND model_version=?",
            (pid, SEASON_ID, MODEL_VERSION)).fetchone()
        div = _row_dict(src_div, div_cols) if src_div is not None else None
        if div is not None and not has_div and existing is None:
            if dst.execute("SELECT 1 FROM divergence_flags WHERE div_id=?", (div["div_id"],)).fetchone():
                div["_orig_div_id"] = div.pop("div_id")
            div["_name"] = name
            plan.div_inserts.append(div)

        # draft_results backfill
        if restored_apex is None:
            continue
        dr = dst.execute(
            "SELECT result_id, pick_overall, pick_round, apex_score_at_draft, divergence_at_draft "
            "FROM draft_results WHERE prospect_id=? AND season_id=?", (pid, SEASON_ID)).fetchone()
        if dr is None or dr["apex_score_at_draft"] is not None:
            continue
        start = ROUND_START_UTC.get(dr["pick_round"])
        if start is None or _parse_ts(restored_apex["scored_at"]) >= _parse_ts(start):
            plan.skipped.append(
                f"pid={pid} {name}: draft_results NOT backfilled — score at "
                f"{restored_apex['scored_at']} is not before round {dr['pick_round']} start")
            continue
        plan.draft_backfills.append({
            "result_id":   dr["result_id"],
            "prospect_id": pid,
            "_name":       name,
            "pick":        dr["pick_overall"],
            "apex_score":  restored_apex["apex_composite"],
            "apex_tier":   restored_apex["apex_tier"],
            "divergence":  (div or {}).get("divergence_rank_delta") if dr["divergence_at_draft"] is None else None,
        })
    return plan


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------

def _insert(conn, table: str, row: dict) -> int:
    cols = [k for k in row if not k.startswith("_")]
    cur = conn.execute(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        [row[c] for c in cols])
    return cur.lastrowid


def _log(conn, pid: int, field_changed: str, new_value: str, now: str) -> None:
    conn.execute(
        "INSERT INTO override_log (prospect_id, season_id, model_version, override_type, "
        "field_changed, old_value, new_value, magnitude, rationale, applied_at, applied_by) "
        "VALUES (?, ?, ?, 'RESTORE', ?, NULL, ?, NULL, ?, ?, ?)",
        (pid, SEASON_ID, MODEL_VERSION, field_changed, new_value, RATIONALE, now, APPLIED_BY))


def apply_plan(conn: sqlite3.Connection, plan: Plan) -> None:
    now = datetime.now(timezone.utc).isoformat()
    try:
        for a in plan.apex_inserts:
            new_id = _insert(conn, "apex_scores", a)
            _log(conn, a["prospect_id"], "apex_scores",
                 f"apex_id={new_id} {a['apex_composite']} {a['apex_tier']} {a['matched_archetype']} "
                 f"(scored_at {a['scored_at']})", now)
        for d in plan.div_inserts:
            new_id = _insert(conn, "divergence_flags", d)
            _log(conn, d["prospect_id"], "divergence_flags",
                 f"div_id={new_id} {d['divergence_flag']} rank_delta={d['divergence_rank_delta']}", now)
        for b in plan.draft_backfills:
            conn.execute(
                "UPDATE draft_results SET apex_score_at_draft=?, apex_tier_at_draft=?, "
                "divergence_at_draft=COALESCE(divergence_at_draft, ?), updated_at=? "
                "WHERE result_id=? AND apex_score_at_draft IS NULL",
                (b["apex_score"], b["apex_tier"], b["divergence"], now, b["result_id"]))
            _log(conn, b["prospect_id"], "draft_results.apex_score_at_draft",
                 f"pick #{b['pick']}: {b['apex_score']} {b['apex_tier']}"
                 + (f", divergence_at_draft={b['divergence']}" if b["divergence"] is not None else ""),
                 now)
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _extract_source_db(commit: str, out_dir: Path) -> Path:
    out = out_dir / f"draftos_{commit}.sqlite"
    with open(out, "wb") as fh:
        subprocess.run(["git", "show", f"{commit}:{DB_REPO_PATH}"],
                       cwd=PATHS.root, stdout=fh, check=True)
    return out


def _backup(db: Path) -> Path:
    out_dir = PATHS.root / "data" / "exports" / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = out_dir / f"draftos.sqlite.backup.restore_apex_{ts}"
    shutil.copy2(db, dest)
    return dest


def _print_plan(plan: Plan) -> None:
    print(f"\napex_scores to restore: {len(plan.apex_inserts)}")
    for a in plan.apex_inserts:
        aid = a.get("apex_id", f"new (orig {a.get('_orig_apex_id')} taken)")
        print(f"  pid={a['prospect_id']:<5} {a['_name']:<20} apex_id={aid}  "
              f"{a['apex_composite']:>5} {a['apex_tier']:<6} {a['matched_archetype']}  [{a['scored_at']}]")
    print(f"\ndivergence_flags to restore: {len(plan.div_inserts)}")
    for d in plan.div_inserts:
        print(f"  pid={d['prospect_id']:<5} {d['_name']:<20} {d['divergence_flag']:<24} "
              f"rank_delta={d['divergence_rank_delta']}")
    print(f"\ndraft_results to backfill: {len(plan.draft_backfills)}")
    for b in plan.draft_backfills:
        print(f"  pick #{b['pick']:<3} pid={b['prospect_id']:<5} {b['_name']:<20} "
              f"apex_score_at_draft={b['apex_score']} {b['apex_tier']}"
              + (f"  divergence_at_draft={b['divergence']}" if b["divergence"] is not None else ""))
    if plan.skipped:
        print("\nSkipped:")
        for s in plan.skipped:
            print(f"  {s}")
    if plan.errors:
        print("\nERRORS:")
        for e in plan.errors:
            print(f"  {e}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db, help="target DB (default: canonical)")
    ap.add_argument("--source-db", type=Path, default=None,
                    help=f"pre-loss DB copy; default extracts {SOURCE_COMMIT} via git")
    args = ap.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        src_path = args.source_db or _extract_source_db(SOURCE_COMMIT, Path(tmp))
        src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
        src.row_factory = sqlite3.Row
        dst = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True)
        dst.row_factory = sqlite3.Row
        try:
            print(f"Target DB : {args.db}")
            print(f"Source DB : {src_path}" + ("" if args.source_db else f" (git {SOURCE_COMMIT})"))
            print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}")
            plan = build_plan(src, dst)
            _print_plan(plan)

            if plan.errors:
                print("\nREFUSED: resolve the errors above; nothing written.")
                return 2
            if not (plan.apex_inserts or plan.div_inserts or plan.draft_backfills):
                print("\nNothing to do.")
                return 0
            if not args.apply:
                print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
                return 0

            dst.close()
            print(f"\nBackup    : {_backup(args.db)}")
            dst = sqlite3.connect(args.db)
            dst.row_factory = sqlite3.Row
            apply_plan(dst, plan)
            print(f"Written   : {len(plan.apex_inserts)} apex_scores, {len(plan.div_inserts)} "
                  f"divergence_flags, {len(plan.draft_backfills)} draft_results, + override_log")
            print("Next      : python -m scripts.rebuild_team_fit_2026 --apply 0")
            return 0
        finally:
            src.close()
            dst.close()


if __name__ == "__main__":
    sys.exit(main())
