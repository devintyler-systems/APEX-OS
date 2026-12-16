"""
scripts/freeze_predraft_baseline_2026.py — MS-1: freeze the 2026 pre-draft baseline.

What happened
-------------
The post-draft audit compares APEX against consensus as they stood when the draft
started. That state is gone from the live tables:
  - 229 of 269 live apex_v2.3 scores were written after Round 1 began
    (2026-04-24T00:00Z), including every R1 pick.
  - draft_results.apex_score_at_draft holds a mix of v2.2 and post-R1 v2.3 values;
    62 of 63 differ from the last pre-R1 v2.3 score.
  - 63 pre-R1 apex rows were deleted by forced re-scores, and ghost PIDs have since
    been deactivated, so pre-R1 rows no longer join to the drafted PID.

Source of truth
---------------
The repo DB at git commit 9d699b7 (blob f0e95823...). Newest apex score
2026-04-23T23:08:36Z, newest divergence 23:08:36Z, newest consensus update
2026-04-21T00:39:55Z — all before R1. The next commit (d2b01b2) contains the
first mid-draft re-scores (00:55Z onwards). The blob hash is pinned below and
checked on every run.

What --apply 1 does
-------------------
Copies, once, into the additive tables of migration 0062:
  predraft_baseline_meta_2026  1 row   provenance (commit, blob sha, sha256, timestamps)
  apex_predraft_2026           every pre-R1 apex_scores row (all model versions)
  consensus_predraft_2026      every pre-R1 prospect_consensus_rankings row
Each row keeps its source PID and facts, plus a mapping to today's active PID:
  same_pid              source PID is still active (name must match)
  name_unique           source PID inactive; exactly one active prospect has the
                        same normalized name
  name_school           several name matches; exactly one also matches school
  calibration_artifact  is_calibration_artifact=1 rows (never mapped)
  unresolved            none of the above
When several source rows map to one canonical PID (ghost duplicates), exactly one
is is_canonical_row=1: the same_pid row if there is one, else for apex the newest
scored_at (then lowest src PID), for consensus the best consensus_rank.
v_draft_audit_2026 joins draft_results to the canonical v2.3 and consensus rows.
No existing table is modified. draft_results is not touched.

Safety / idempotency
--------------------
  - Refuses (exit 2) if the source blob hash differs from the pin, if any source
    score, divergence or consensus row postdates R1 start, if any source PID is
    missing from today's prospects, if a same_pid row changed name, or if any
    non-calibration v2.3 row is unresolved (override: --allow-unresolved 1).
  - Backs up the DB before writing; one transaction; INSERT OR IGNORE on the
    tables' UNIQUE keys. A second run inserts 0 rows.
  - Refuses if a baseline from a different source blob is already frozen.
  - The tables are write-once: triggers abort every UPDATE and DELETE.

Usage
-----
  python -m draftos.db.migrate                                      # applies 0062
  python -m scripts.freeze_predraft_baseline_2026 --apply 0         # dry run
  python -m scripts.freeze_predraft_baseline_2026 --apply 1         # write
  python -m scripts.freeze_predraft_baseline_2026 --apply 1         # re-run: 0 inserted

Verify
------
  python -m scripts.freeze_predraft_baseline_2026 --verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from draftos.config import PATHS

SEASON_ID = 1
AUDIT_MODEL_VERSION = "apex_v2.3"
SOURCE_COMMIT = "9d699b7"
SOURCE_BLOB_SHA = "f0e95823efe357bc602117ad3bb30ed3f60d89de"
DB_REPO_PATH = "data/edge/draftos.sqlite"
R1_START_UTC = "2026-04-24T00:00:00+00:00"
FROZEN_BY = "freeze_predraft_baseline_2026 (MS-1, Session 125)"

APEX_COPY_COLS = [
    "scored_at", "matched_archetype", "archetype_gap", "gap_label", "raw_score", "pvc",
    "apex_composite", "apex_tier", "apex_pos_rank", "capital_base", "capital_adjusted",
    "eval_confidence", "failure_mode_primary", "failure_mode_secondary", "tags",
]
CONSENSUS_COPY_COLS = [
    "consensus_rank", "score", "sources_covered", "avg_rank", "median_rank",
    "min_rank", "max_rank", "tier", "updated_at",
]
TARGET_TABLES = ("predraft_baseline_meta_2026", "apex_predraft_2026", "consensus_predraft_2026")

_SUFFIX_RE = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b\.?")


class GuardError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def norm_name(name: str | None) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = _SUFFIX_RE.sub("", s)
    return re.sub(r"[^a-z]", "", s)


def norm_school(school: str | None) -> str:
    return re.sub(r"[^a-z]", "", (school or "").lower())


def _parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _cols(conn, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _has_table(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=?", (name,)
    ).fetchone() is not None


# ---------------------------------------------------------------------------
# PID mapping
# ---------------------------------------------------------------------------

@dataclass
class Target:
    by_pid: dict[int, sqlite3.Row]
    active_by_name: dict[str, list[sqlite3.Row]]


def load_target(dst: sqlite3.Connection) -> Target:
    rows = dst.execute(
        "SELECT prospect_id, display_name, position_group, school_canonical, is_active "
        "FROM prospects WHERE season_id=?", (SEASON_ID,)).fetchall()
    by_name: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for r in rows:
        if r["is_active"] == 1:
            by_name[norm_name(r["display_name"])].append(r)
    return Target({r["prospect_id"]: r for r in rows}, dict(by_name))


def map_pid(src_p: sqlite3.Row, tgt: Target, errors: list[str]) -> tuple[int | None, str]:
    """Map a source prospect row onto today's active PID. Returns (pid, method)."""
    pid = src_p["prospect_id"]
    now = tgt.by_pid.get(pid)
    if now is None:
        errors.append(f"pid={pid} {src_p['display_name']}: missing from today's prospects")
        return None, "unresolved"
    if now["is_active"] == 1:
        if norm_name(now["display_name"]) != norm_name(src_p["display_name"]):
            errors.append(f"pid={pid}: renamed {src_p['display_name']!r} -> {now['display_name']!r}")
            return None, "unresolved"
        return pid, "same_pid"
    cands = tgt.active_by_name.get(norm_name(src_p["display_name"]), [])
    if len(cands) == 1:
        return cands[0]["prospect_id"], "name_unique"
    if len(cands) > 1:
        school = norm_school(src_p["school_canonical"])
        hits = [c for c in cands if norm_school(c["school_canonical"]) == school]
        if len(hits) == 1:
            return hits[0]["prospect_id"], "name_school"
    return None, "unresolved"


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

@dataclass
class Plan:
    meta: dict = field(default_factory=dict)
    apex_rows: list[dict] = field(default_factory=list)
    consensus_rows: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def check_source_guards(src: sqlite3.Connection, r1_start: str = R1_START_UTC) -> dict:
    """Every timestamped row in the source must predate R1. Returns the newest stamps."""
    r1 = _parse_ts(r1_start)
    out = {}
    for key, table, col in (("newest_score_utc", "apex_scores", "scored_at"),
                            ("newest_divergence_utc", "divergence_flags", "computed_at"),
                            ("newest_consensus_utc", "prospect_consensus_rankings", "updated_at")):
        vals = [r[0] for r in src.execute(
            f"SELECT {col} FROM {table} WHERE season_id=? AND {col} IS NOT NULL", (SEASON_ID,))]
        late = [v for v in vals if _parse_ts(v) >= r1]
        if late:
            raise GuardError(f"source {table}.{col}: {len(late)} row(s) at/after R1 start "
                             f"{r1_start} (e.g. {sorted(late)[0]})")
        out[key] = max(vals, key=_parse_ts) if vals else None
    return out


def _predraft_snapshot(src: sqlite3.Connection, r1_start: str) -> tuple[int | None, set[int]]:
    if not _has_table(src, "prospect_board_snapshots"):
        return None, set()
    r1 = _parse_ts(r1_start)
    snaps = [r for r in src.execute(
        "SELECT id, created_at_utc FROM prospect_board_snapshots WHERE season_id=?", (SEASON_ID,))
        if _parse_ts(r["created_at_utc"]) < r1]
    if not snaps:
        return None, set()
    sid = max(snaps, key=lambda r: (_parse_ts(r["created_at_utc"]), r["id"]))["id"]
    pids = {r[0] for r in src.execute(
        "SELECT prospect_id FROM prospect_board_snapshot_rows WHERE snapshot_id=?", (sid,))}
    return sid, pids


def _pick_canonical(rows: list[dict], key) -> None:
    by_canon: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        if r["canonical_prospect_id"] is not None:
            by_canon[(r["canonical_prospect_id"], r.get("model_version"))].append(r)
    for group in by_canon.values():
        same = [r for r in group if r["map_method"] == "same_pid"]
        best = same[0] if same else sorted(group, key=key)[0]
        best["is_canonical_row"] = 1


def build_plan(src: sqlite3.Connection, dst: sqlite3.Connection,
               r1_start: str = R1_START_UTC, allow_unresolved: bool = False) -> Plan:
    plan = Plan()
    now = datetime.now(timezone.utc).isoformat()
    try:
        plan.meta.update(check_source_guards(src, r1_start))
    except GuardError as e:
        plan.errors.append(str(e))
        return plan

    tgt = load_target(dst)
    src_p = {r["prospect_id"]: r for r in src.execute(
        "SELECT prospect_id, display_name, position_group, school_canonical, is_active "
        "FROM prospects WHERE season_id=?", (SEASON_ID,))}
    snap_id, snap_pids = _predraft_snapshot(src, r1_start)
    plan.meta["predraft_snapshot_id"] = snap_id

    cache: dict[int, tuple[int | None, str]] = {}

    def mapped(pid: int) -> tuple[int | None, str]:
        if pid not in cache:
            p = src_p.get(pid)
            if p is None:
                plan.errors.append(f"pid={pid}: missing from source prospects")
                cache[pid] = (None, "unresolved")
            else:
                cache[pid] = map_pid(p, tgt, plan.errors)
        return cache[pid]

    cons = {r["prospect_id"]: r for r in src.execute(
        "SELECT * FROM prospect_consensus_rankings WHERE season_id=?", (SEASON_ID,))}
    divs = {(r["prospect_id"], r["model_version"]): r for r in src.execute(
        "SELECT * FROM divergence_flags WHERE season_id=?", (SEASON_ID,))}

    apex_cols = _cols(src, "apex_scores")
    for r in src.execute("SELECT * FROM apex_scores WHERE season_id=? ORDER BY apex_id", (SEASON_ID,)):
        pid = r["prospect_id"]
        p = src_p.get(pid)
        is_cal = int(r["is_calibration_artifact"] or 0) if "is_calibration_artifact" in apex_cols else 0
        if is_cal:
            canon, method = None, "calibration_artifact"
        else:
            canon, method = mapped(pid)
        c = cons.get(pid)
        d = divs.get((pid, r["model_version"]))
        row = {
            "season_id": SEASON_ID,
            "model_version": r["model_version"],
            "src_apex_id": r["apex_id"],
            "src_prospect_id": pid,
            "canonical_prospect_id": canon,
            "map_method": method,
            "is_canonical_row": 0,
            "in_predraft_snapshot": int(pid in snap_pids),
            "src_display_name": p["display_name"] if p else None,
            "src_position_group": p["position_group"] if p else None,
            "src_school": p["school_canonical"] if p else None,
            "src_is_active": p["is_active"] if p else None,
            "is_calibration_artifact": is_cal,
            **{k: (r[k] if k in apex_cols else None) for k in APEX_COPY_COLS},
            "consensus_rank": c["consensus_rank"] if c else None,
            "consensus_score": c["score"] if c else None,
            "divergence_flag": d["divergence_flag"] if d else None,
            "divergence_mag": d["divergence_mag"] if d else None,
            "divergence_rank_delta": d["divergence_rank_delta"] if d else None,
            "divergence_computed_at": d["computed_at"] if d else None,
            "src_row_json": json.dumps({k: r[k] for k in apex_cols}, sort_keys=True, default=str),
            "frozen_at": now,
        }
        if method == "unresolved" and r["model_version"] == AUDIT_MODEL_VERSION:
            msg = f"apex pid={pid} {row['src_display_name']}: unresolved {AUDIT_MODEL_VERSION} row"
            (plan.warnings if allow_unresolved else plan.errors).append(msg)
        plan.apex_rows.append(row)
    _pick_canonical(plan.apex_rows,
                    key=lambda r: (-_parse_ts(r["scored_at"]).timestamp(), r["src_prospect_id"]))

    cons_cols = _cols(src, "prospect_consensus_rankings")
    for pid, r in sorted(cons.items(), key=lambda kv: kv[1]["consensus_rank"]):
        p = src_p.get(pid)
        canon, method = mapped(pid)
        plan.consensus_rows.append({
            "season_id": SEASON_ID,
            "src_consensus_id": r["consensus_id"],
            "src_prospect_id": pid,
            "canonical_prospect_id": canon,
            "map_method": method,
            "is_canonical_row": 0,
            "src_display_name": p["display_name"] if p else None,
            "src_position_group": p["position_group"] if p else None,
            "src_is_active": p["is_active"] if p else None,
            **{k: (r[k] if k in cons_cols else None) for k in CONSENSUS_COPY_COLS},
            "src_row_json": json.dumps({k: r[k] for k in cons_cols}, sort_keys=True, default=str),
            "frozen_at": now,
        })
    _pick_canonical(plan.consensus_rows, key=lambda r: (r["consensus_rank"], r["src_prospect_id"]))

    last_mig = src.execute("SELECT name FROM meta_migrations ORDER BY id DESC LIMIT 1").fetchone() \
        if _has_table(src, "meta_migrations") else None
    plan.meta.update({
        "season_id": SEASON_ID,
        "r1_start_utc": r1_start,
        "source_last_migration": last_mig[0] if last_mig else None,
        "apex_rows": len(plan.apex_rows),
        "consensus_rows": len(plan.consensus_rows),
        "frozen_at": now,
        "frozen_by": FROZEN_BY,
    })
    return plan


# ---------------------------------------------------------------------------
# Apply / verify
# ---------------------------------------------------------------------------

def _insert_ignore(conn, table: str, row: dict) -> int:
    cols = list(row)
    cur = conn.execute(
        f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        [row[c] for c in cols])
    return cur.rowcount


def check_target_ready(dst: sqlite3.Connection, source_blob_sha: str) -> None:
    missing = [t for t in TARGET_TABLES if not _has_table(dst, t)]
    if missing:
        raise GuardError(f"target lacks {missing}: run `python -m draftos.db.migrate` (0062) first")
    meta = dst.execute("SELECT source_blob_sha FROM predraft_baseline_meta_2026 WHERE season_id=?",
                       (SEASON_ID,)).fetchone()
    if meta is not None and meta[0] != source_blob_sha:
        raise GuardError(f"a baseline from blob {meta[0]} is already frozen; refusing to mix in "
                         f"{source_blob_sha}")


def apply_plan(conn: sqlite3.Connection, plan: Plan) -> dict[str, int]:
    inserted = {t: 0 for t in TARGET_TABLES}
    try:
        conn.execute("BEGIN")
        inserted["predraft_baseline_meta_2026"] = _insert_ignore(
            conn, "predraft_baseline_meta_2026", plan.meta)
        for r in plan.apex_rows:
            inserted["apex_predraft_2026"] += _insert_ignore(conn, "apex_predraft_2026", r)
        for r in plan.consensus_rows:
            inserted["consensus_predraft_2026"] += _insert_ignore(conn, "consensus_predraft_2026", r)
        counts = table_counts(conn)
        expect = {"predraft_baseline_meta_2026": 1,
                  "apex_predraft_2026": len(plan.apex_rows),
                  "consensus_predraft_2026": len(plan.consensus_rows)}
        if counts != expect:
            raise GuardError(f"post-insert counts {counts} != expected {expect}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return inserted


def table_counts(conn) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t} WHERE season_id=?", (SEASON_ID,)).fetchone()[0]
            for t in TARGET_TABLES}


def verify(conn: sqlite3.Connection) -> list[str]:
    """Return a list of failures (empty = OK). Read-only."""
    fails = []
    counts = table_counts(conn)
    meta = conn.execute("SELECT * FROM predraft_baseline_meta_2026 WHERE season_id=?",
                        (SEASON_ID,)).fetchone()
    if meta is None:
        return ["no baseline frozen"]
    if counts["apex_predraft_2026"] != meta["apex_rows"]:
        fails.append(f"apex rows {counts['apex_predraft_2026']} != meta {meta['apex_rows']}")
    if counts["consensus_predraft_2026"] != meta["consensus_rows"]:
        fails.append(f"consensus rows {counts['consensus_predraft_2026']} != meta {meta['consensus_rows']}")
    # Every pick must join a pre-R1 consensus row. A pre-R1 APEX score is required for Rounds 1-2
    # (all 63 were scored before R1); later rounds include players APEX never scored, so a missing
    # score there is coverage, not a broken join (see apex_coverage()).
    picks, missing_apex, missing_cons = conn.execute(
        "SELECT COUNT(*), SUM(predraft_apex_composite IS NULL AND pick_round <= 2), "
        "SUM(predraft_consensus_rank IS NULL) FROM v_draft_audit_2026").fetchone()
    if missing_apex:
        fails.append(f"{missing_apex} Round 1-2 picks have no pre-R1 {AUDIT_MODEL_VERSION} score")
    if missing_cons:
        fails.append(f"{missing_cons} of {picks} picks have no pre-R1 consensus row")
    dupes = conn.execute(
        "SELECT COUNT(*) FROM (SELECT canonical_prospect_id, model_version FROM apex_predraft_2026 "
        "WHERE is_canonical_row=1 GROUP BY 1,2 HAVING COUNT(*)>1)").fetchone()[0]
    if dupes:
        fails.append(f"{dupes} canonical PIDs with more than one canonical apex row")
    late = conn.execute("SELECT COUNT(*) FROM apex_predraft_2026 WHERE scored_at >= ?",
                        (meta["r1_start_utc"].replace("+00:00", ""),)).fetchone()[0]
    if late:
        fails.append(f"{late} frozen apex rows at/after R1 start")
    return fails


def apex_coverage(conn: sqlite3.Connection) -> tuple[int, int]:
    """(picks with a pre-R1 APEX score, total picks) in v_draft_audit_2026. Read-only."""
    scored, total = conn.execute(
        "SELECT SUM(predraft_apex_composite IS NOT NULL), COUNT(*) FROM v_draft_audit_2026").fetchone()
    return int(scored or 0), int(total or 0)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def print_plan(plan: Plan, dst: sqlite3.Connection) -> None:
    m = plan.meta
    print(f"\nnewest source score      : {m.get('newest_score_utc')}")
    print(f"newest source divergence : {m.get('newest_divergence_utc')}")
    print(f"newest source consensus  : {m.get('newest_consensus_utc')}")
    print(f"R1 start                 : {m.get('r1_start_utc', R1_START_UTC)}")
    print(f"pre-R1 board snapshot    : {m.get('predraft_snapshot_id')}")
    print(f"source last migration    : {m.get('source_last_migration')}")

    print(f"\napex_predraft_2026 rows  : {len(plan.apex_rows)}")
    by = Counter((r["model_version"], r["map_method"]) for r in plan.apex_rows)
    for (mv, meth), n in sorted(by.items()):
        print(f"  {mv:<10} {meth:<22} {n}")
    print(f"consensus_predraft_2026  : {len(plan.consensus_rows)}")
    for meth, n in sorted(Counter(r["map_method"] for r in plan.consensus_rows).items()):
        print(f"  {meth:<22} {n}")

    ghosts = [r for r in plan.apex_rows if r["model_version"] == AUDIT_MODEL_VERSION
              and r["canonical_prospect_id"] is not None and r["is_canonical_row"] == 0]
    print(f"\n{AUDIT_MODEL_VERSION} ghost duplicates (kept, is_canonical_row=0): {len(ghosts)}")
    for r in sorted(ghosts, key=lambda r: r["canonical_prospect_id"]):
        print(f"  src pid={r['src_prospect_id']:<5} {r['src_display_name']:<24} "
              f"{r['src_position_group']:<5} {r['apex_composite']:>6} -> canonical {r['canonical_prospect_id']}")

    canon = {r["canonical_prospect_id"]: r for r in plan.apex_rows
             if r["model_version"] == AUDIT_MODEL_VERSION and r["is_canonical_row"] == 1
             and not r["is_calibration_artifact"]}
    ccanon = {r["canonical_prospect_id"]: r for r in plan.consensus_rows if r["is_canonical_row"] == 1}
    picks = dst.execute(
        "SELECT d.pick_overall, d.prospect_id, p.display_name, d.apex_score_at_draft, "
        "d.apex_tier_at_draft, d.consensus_rank_at_draft FROM draft_results d "
        "LEFT JOIN prospects p ON p.prospect_id=d.prospect_id "
        "WHERE d.season_id=? ORDER BY d.pick_overall", (SEASON_ID,)).fetchall()
    n_map = n_diff = n_tier = 0
    print(f"\ndraft_results vs frozen pre-R1 {AUDIT_MODEL_VERSION} ({len(picks)} picks)")
    print(f"  {'pick':>4} {'pid':>5} {'name':<24} {'recorded':>15} {'pre-R1':>15} {'cons':>5}  map")
    for d in picks:
        a = canon.get(d["prospect_id"])
        c = ccanon.get(d["prospect_id"])
        rec = f"{d['apex_score_at_draft']} {d['apex_tier_at_draft'] or ''}".strip()
        if a is None:
            print(f"  {d['pick_overall']:>4} {d['prospect_id']:>5} {d['display_name'] or '?':<24} "
                  f"{rec:>15} {'-- MISSING --':>15}")
            continue
        n_map += 1
        diff = d["apex_score_at_draft"] is None or abs(d["apex_score_at_draft"] - a["apex_composite"]) > 0.05
        n_diff += diff
        n_tier += d["apex_tier_at_draft"] != a["apex_tier"]
        pre = f"{a['apex_composite']} {a['apex_tier']}"
        via = a["map_method"] + (f" (src {a['src_prospect_id']})" if a["map_method"] != "same_pid" else "")
        print(f"  {d['pick_overall']:>4} {d['prospect_id']:>5} {d['display_name'] or '?':<24} "
              f"{rec:>15} {pre:>15} {c['consensus_rank'] if c else '-':>5}  {via}{'  *' if diff else ''}")
    print(f"\n  mapped {n_map}/{len(picks)} | score differs {n_diff} | tier differs {n_tier}")

    for label, items in (("WARNINGS", plan.warnings), ("ERRORS", plan.errors)):
        if items:
            print(f"\n{label}:")
            for e in items[:50]:
                print(f"  {e}")
            if len(items) > 50:
                print(f"  ... {len(items) - 50} more")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _extract_source_db(commit: str, out_dir: Path) -> Path:
    out = out_dir / f"draftos_{commit}.sqlite"
    with open(out, "wb") as fh:
        subprocess.run(["git", "cat-file", "blob", f"{commit}:{DB_REPO_PATH}"],
                       cwd=Path(__file__).resolve().parents[1], stdout=fh, check=True)
    return out


def _backup(db: Path) -> Path:
    out_dir = db.resolve().parent.parent / "exports" / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = out_dir / f"draftos.sqlite.backup.freeze_predraft_{ts}"
    shutil.copy2(db, dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="MS-1: freeze the 2026 pre-draft baseline.")
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db, help="target DB (default: canonical)")
    ap.add_argument("--commit", default=SOURCE_COMMIT, help="git commit holding the pre-R1 DB")
    ap.add_argument("--source-db", type=Path, default=None,
                    help="pre-R1 DB file; default extracts --commit via git. Blob hash is still checked.")
    ap.add_argument("--allow-unresolved", type=int, choices=(0, 1), default=0)
    ap.add_argument("--verify", action="store_true", help="read-only check of a frozen baseline")
    args = ap.parse_args(argv)

    if args.verify:
        conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            if not _has_table(conn, "predraft_baseline_meta_2026"):
                print("FAIL: migration 0062 not applied")
                return 1
            print(f"counts: {table_counts(conn)}")
            fails = verify(conn)
            for f in fails:
                print(f"FAIL: {f}")
            if not fails:
                print("OK: pre-draft baseline verified")
            return 1 if fails else 0
        finally:
            conn.close()

    with tempfile.TemporaryDirectory() as tmp:
        src_path = args.source_db or _extract_source_db(args.commit, Path(tmp))
        blob = git_blob_sha(src_path)
        print(f"Target DB : {args.db}")
        print(f"Source DB : {src_path}" + ("" if args.source_db else f" (git {args.commit})"))
        print(f"Blob sha  : {blob}")
        print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}")
        if blob != SOURCE_BLOB_SHA:
            print(f"\nREFUSED: source blob {blob} != pinned {SOURCE_BLOB_SHA}")
            return 2

        src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
        src.row_factory = sqlite3.Row
        dst = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        dst.row_factory = sqlite3.Row
        try:
            plan = build_plan(src, dst, allow_unresolved=bool(args.allow_unresolved))
            plan.meta.update({"source_commit": args.commit, "source_blob_sha": blob,
                              "source_sha256": file_sha256(src_path)})
            print_plan(plan, dst)
            if plan.errors:
                print("\nREFUSED: resolve the errors above; nothing written.")
                return 2
            try:
                check_target_ready(dst, blob)
            except GuardError as e:
                print(f"\nREFUSED: {e}")
                return 2
            have = table_counts(dst)
            if have == {"predraft_baseline_meta_2026": 1,
                        "apex_predraft_2026": len(plan.apex_rows),
                        "consensus_predraft_2026": len(plan.consensus_rows)}:
                print(f"\nAlready frozen: {have}. Nothing to do.")
                return 0
            if not args.apply:
                print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
                return 0
        finally:
            src.close()
            dst.close()

        print(f"\nBackup    : {_backup(args.db)}")
        conn = sqlite3.connect(args.db, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            inserted = apply_plan(conn, plan)
            print(f"Inserted  : {inserted}")
            print(f"Totals    : {table_counts(conn)}")
            fails = verify(conn)
            for f in fails:
                print(f"VERIFY FAIL: {f}")
            return 1 if fails else 0
        finally:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
