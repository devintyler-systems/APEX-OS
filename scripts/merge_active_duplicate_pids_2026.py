"""
merge_active_duplicate_pids_2026.py — collapse players who have more than one ACTIVE prospect_id.

Why
---
Early catch-all ingests created a bogus position PID (mostly "LB") next to the real one, and later
bootstrap/universe passes left BOTH active. map_ghost_pids_to_canonical_2026 only handles inactive
ghosts, and doctor's identity check groups by (display_name, position_group), so these pairs were
invisible: the board carries phantom entries (Jack Strand "LB" #542 beside the real QB) and the real
player's source votes are split across two PIDs. Session 125 review found 40 such name_key clusters.

What --apply 1 does (per resolvable cluster)
--------------------------------------------
  1. Backs up the DB first.
  2. Picks ONE canonical PID by a fixed rule order (below).
  3. For every other active PID in the cluster ("alias"):
       - UPDATE prospects SET is_active=0           (same mechanism as every prior ghost cleanup)
       - INSERT prospect_canonical_map alias -> canonical   (consensus resolution then credits its rankings)
       - INSERT override_log (override_type='IDENTITY_MERGE', field prospects.is_active 1 -> 0, rationale)
  4. Applies EXPLICIT_GHOST_MAPS (analyst-reviewed inactive ghosts the automatic mapper skips).
  All in one transaction. Re-running finds nothing left to merge (idempotent).

Canonical rule order (first rule that singles out one PID wins)
----------------------------------------------------------------
  R1  exactly one PID has an apex_v2.3 score
  R2  exactly one PID is in draft_results / drafted_picks_2026
  R3  an existing prospect_canonical_map row inside the cluster names the canonical (legacy decision)
  R4  exactly one PID's position family matches the strict-majority raw position across ALL of the
      cluster's source rows (active + its ghosts), backed by at least R4_MIN_SUPPORT source rows
  R5  exactly one PID carries a consensus_master_2026 ranking
A cluster no rule resolves — or where an alias holds an APEX score or a draft result — is reported
as NEEDS REVIEW and left untouched.

Usage
-----
    python -m scripts.merge_active_duplicate_pids_2026 --apply 0
    python -m scripts.merge_active_duplicate_pids_2026 --apply 1
    then: python -m scripts.map_ghost_pids_to_canonical_2026 --apply 1
          python -m scripts.build_consensus_2026 --apply 1
          python -m scripts.run_apex_scoring_2026 --batch divergence --apply 1

Verify
------
    sqlite3 data/edge/draftos.sqlite "SELECT name_key, COUNT(*) FROM prospects WHERE season_id=1
      AND is_active=1 GROUP BY name_key HAVING COUNT(*)>1;"
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from draftos.config import PATHS

SEASON_ID = 1
R4_MIN_SUPPORT = 2
MODEL_VERSION = "apex_v2.3"
APPLIED_BY = "merge_active_duplicate_pids_2026"
REASON_PREFIX = "identity_merge s125"

# Analyst-reviewed inactive ghosts the automatic mapper refuses (Session 125 review).
EXPLICIT_GHOST_MAPS: dict[int, tuple[int, str]] = {
    4486: (196, "Barion Brown: only bleacherreport_2026 lists school 'Miami'; same WR, LSU (pid 196)."),
}

# Raw / stored position -> family. Unknown labels map to themselves.
POS_FAMILY = {
    "QB": "QB",
    "RB": "RB", "HB": "RB", "FB": "RB",
    "WR": "WR",
    "TE": "TE",
    "OT": "OL", "T": "OL", "OG": "OL", "G": "OL", "C": "OL", "OC": "OL", "IOL": "OL", "OL": "OL",
    "DT": "DL", "DL": "DL", "IDL": "DL", "NT": "DL", "DI": "DL",
    "EDGE": "EDGE", "DE": "EDGE", "ED": "EDGE",
    "LB": "LB", "ILB": "LB", "OLB": "LB", "MLB": "LB",
    "CB": "CB",
    "S": "S", "FS": "S", "SS": "S", "SAF": "S",
    "K": "ST", "P": "ST", "LS": "ST", "ST": "ST", "PK": "ST",
}


def fam(pos: str | None) -> str | None:
    if not pos:
        return None
    p = pos.strip().upper()
    return POS_FAMILY.get(p, p)


def _q(conn, sql, *a):
    return conn.execute(sql, a).fetchall()


def load_clusters(conn: sqlite3.Connection) -> list[dict]:
    """One dict per name_key with >1 active season-1 PID, with the evidence each rule needs."""
    conn.row_factory = sqlite3.Row
    keys = [r[0] for r in _q(conn, """
        SELECT name_key FROM prospects WHERE season_id=? AND is_active=1 AND name_key IS NOT NULL
        GROUP BY name_key HAVING COUNT(*) > 1 ORDER BY name_key""", SEASON_ID)]
    has_drafted_picks = bool(_q(conn, "SELECT 1 FROM sqlite_master WHERE name='drafted_picks_2026'"))
    cm_id = _q(conn, "SELECT source_id FROM sources WHERE source_name='consensus_master_2026'")
    cm_id = cm_id[0][0] if cm_id else -1

    clusters = []
    for nk in keys:
        rows = _q(conn, """SELECT prospect_id, display_name, position_group, school_canonical, is_active
                           FROM prospects WHERE season_id=? AND name_key=? ORDER BY prospect_id""",
                  SEASON_ID, nk)
        active = [dict(r) for r in rows if r["is_active"] == 1]
        all_pids = [r["prospect_id"] for r in rows]
        ph = ",".join("?" * len(all_pids))
        # raw positions across every source row mapped to any PID of this player (active or ghost)
        raw_pos = Counter(
            fam(r[0]) for r in _q(conn, f"""
                SELECT sp.raw_position FROM source_player_map m
                JOIN source_players sp ON sp.source_player_id = m.source_player_id
                WHERE m.prospect_id IN ({ph})""", *all_pids) if fam(r[0]))
        legacy = {(r[0], r[1]) for r in _q(conn, f"""
                SELECT prospect_id, canonical_prospect_id FROM prospect_canonical_map
                WHERE season_id=? AND prospect_id IN ({ph}) AND canonical_prospect_id IN ({ph})""",
                SEASON_ID, *all_pids, *all_pids)}
        for a in active:
            pid = a["prospect_id"]
            a["scored"] = bool(_q(conn, """SELECT 1 FROM apex_scores WHERE prospect_id=? AND season_id=?
                                           AND model_version=?""", pid, SEASON_ID, MODEL_VERSION))
            drafted = bool(_q(conn, "SELECT 1 FROM draft_results WHERE prospect_id=?", pid))
            if has_drafted_picks and not drafted:
                drafted = bool(_q(conn, "SELECT 1 FROM drafted_picks_2026 WHERE prospect_id=?", pid))
            a["drafted"] = drafted
            a["fam"] = fam(a["position_group"])
            a["has_cm"] = bool(_q(conn, """SELECT 1 FROM source_player_map m JOIN source_rankings sr
                                           ON sr.source_player_id=m.source_player_id
                                           WHERE m.prospect_id=? AND sr.source_id=?""", pid, cm_id))
            cons = _q(conn, """SELECT consensus_rank, sources_covered FROM prospect_consensus_rankings
                               WHERE prospect_id=? AND season_id=?""", pid, SEASON_ID)
            a["cons"] = tuple(cons[0]) if cons else None
            a["deps"] = {t: _q(conn, f"SELECT COUNT(*) FROM {t} WHERE prospect_id=?", pid)[0][0]
                         for t in ("prospect_measurables", "prospect_tags", "team_prospect_fit")}
        clusters.append({"name_key": nk, "active": active, "raw_pos": raw_pos, "legacy": legacy,
                         "n_ghosts": len(all_pids) - len(active)})
    return clusters


def choose(cl: dict) -> tuple[int | None, str]:
    """Return (canonical_pid, rule) or (None, reason)."""
    act = cl["active"]
    pids = {a["prospect_id"] for a in act}

    def one(pred):
        hits = [a["prospect_id"] for a in act if pred(a)]
        return hits[0] if len(hits) == 1 else None

    scored = [a for a in act if a["scored"]]
    if len(scored) > 1:
        return None, "several PIDs hold apex_v2.3 scores"
    if scored:
        return scored[0]["prospect_id"], "R1 apex_v2.3 score"
    if sum(a["drafted"] for a in act) > 1:
        return None, "several PIDs in draft results"
    if (c := one(lambda a: a["drafted"])):
        return c, "R2 draft result"
    canon_targets = {c for (al, c) in cl["legacy"] if al in pids and c in pids}
    if len(canon_targets) == 1:
        return canon_targets.pop(), "R3 legacy prospect_canonical_map row"
    if cl["raw_pos"]:
        top = cl["raw_pos"].most_common()
        if top[0][1] >= R4_MIN_SUPPORT and (len(top) == 1 or top[0][1] > top[1][1]):
            majority = top[0][0]
            if (c := one(lambda a: a["fam"] == majority)):
                return c, f"R4 position matches sources ({majority})"
    if (c := one(lambda a: a["has_cm"])):
        return c, "R5 consensus_master_2026 coverage"
    return None, "no rule singles out one PID"


def plan(conn: sqlite3.Connection) -> dict:
    merges, review = [], []
    for cl in load_clusters(conn):
        canon, rule = choose(cl)
        if canon is None:
            review.append((cl, rule))
            continue
        aliases = [a for a in cl["active"] if a["prospect_id"] != canon]
        blocked = [a for a in aliases if a["scored"] or a["drafted"]]
        if blocked:
            review.append((cl, f"alias {blocked[0]['prospect_id']} holds a score or draft result"))
            continue
        merges.append({"cluster": cl, "canon": canon, "rule": rule, "aliases": aliases})

    ghosts = []
    for g, (c, why) in EXPLICIT_GHOST_MAPS.items():
        st = _q(conn, "SELECT is_active FROM prospects WHERE prospect_id=?", g)
        ct = _q(conn, "SELECT is_active FROM prospects WHERE prospect_id=?", c)
        exists = _q(conn, "SELECT 1 FROM prospect_canonical_map WHERE season_id=? AND prospect_id=?",
                    SEASON_ID, g)
        if st and ct and st[0][0] == 0 and ct[0][0] == 1 and not exists:
            ghosts.append((g, c, why))
    return {"merges": merges, "review": review, "ghosts": ghosts}


def apply_plan(conn: sqlite3.Connection, p: dict) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    n_deact = n_map = n_log = 0
    try:
        for m in p["merges"]:
            canon = m["canon"]
            cmeta = next(a for a in m["cluster"]["active"] if a["prospect_id"] == canon)
            for a in m["aliases"]:
                pid = a["prospect_id"]
                why = (f"{REASON_PREFIX} {m['cluster']['name_key']}: {pid} ({a['position_group']}) "
                       f"duplicate of {canon} ({cmeta['position_group']}); {m['rule']}")
                cur = conn.execute("UPDATE prospects SET is_active=0 WHERE prospect_id=? AND is_active=1",
                                   (pid,))
                n_deact += cur.rowcount
                conn.execute(
                    "INSERT INTO prospect_canonical_map (season_id, prospect_id, canonical_prospect_id, "
                    "reason, created_at_utc) VALUES (?,?,?,?,?) ON CONFLICT(season_id, prospect_id) "
                    "DO UPDATE SET canonical_prospect_id=excluded.canonical_prospect_id, "
                    "reason=excluded.reason, created_at_utc=excluded.created_at_utc",
                    (SEASON_ID, pid, canon, why, now))
                n_map += 1
                conn.execute(
                    "INSERT INTO override_log (prospect_id, season_id, model_version, override_type, "
                    "field_changed, old_value, new_value, magnitude, rationale, applied_at, applied_by) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (pid, SEASON_ID, MODEL_VERSION, "IDENTITY_MERGE", "prospects.is_active", "1", "0", None,
                     why + f" -> canonical_prospect_id={canon}", now, APPLIED_BY))
                n_log += 1
        for g, c, why in p["ghosts"]:
            conn.execute(
                "INSERT INTO prospect_canonical_map (season_id, prospect_id, canonical_prospect_id, "
                "reason, created_at_utc) VALUES (?,?,?,?,?)",
                (SEASON_ID, g, c, f"{REASON_PREFIX} explicit ghost map: {why}", now))
            conn.execute(
                "INSERT INTO override_log (prospect_id, season_id, model_version, override_type, "
                "field_changed, old_value, new_value, magnitude, rationale, applied_at, applied_by) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (g, SEASON_ID, MODEL_VERSION, "IDENTITY_MERGE", "prospect_canonical_map", None, str(c), None,
                 why, now, APPLIED_BY))
            n_map += 1
            n_log += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"deactivated": n_deact, "mapped": n_map, "logged": n_log}


def _backup(db: Path) -> Path:
    out = PATHS.root / "data" / "exports" / "backups"
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"draftos.sqlite.backup.identity_merge_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    shutil.copy2(db, dest)
    return dest


def _fmt(a: dict) -> str:
    cons = f"cons #{a['cons'][0]}/{a['cons'][1]}src" if a["cons"] else "no cons"
    flags = "".join(x for x, on in (("S", a["scored"]), ("D", a["drafted"]), ("M", a["has_cm"])) if on)
    deps = ",".join(f"{k.split('_')[-1]}={v}" for k, v in a["deps"].items() if v)
    return (f"{a['prospect_id']}:{a['position_group']}:{a['school_canonical']} [{cons}"
            f"{' ' + flags if flags else ''}{' ' + deps if deps else ''}]")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Merge players with more than one active prospect_id.")
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db)
    args = ap.parse_args(argv)

    conn = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True)
    try:
        p = plan(conn)
        print(f"Target DB : {args.db}")
        print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}")
        print("Flags     : S=apex_v2.3 score  D=drafted  M=consensus_master ranking\n")
        print(f"Active duplicate clusters: {len(p['merges']) + len(p['review'])}  "
              f"(merge {len(p['merges'])}, needs review {len(p['review'])})\n")
        print("MERGE (canonical <- alias deactivated + mapped):")
        for m in p["merges"]:
            canon = next(a for a in m["cluster"]["active"] if a["prospect_id"] == m["canon"])
            print(f"  {m['cluster']['name_key']:<20} keep {_fmt(canon)}")
            for a in m["aliases"]:
                print(f"  {'':<20} drop {_fmt(a)}")
            print(f"  {'':<20} rule: {m['rule']}   source positions: {dict(m['cluster']['raw_pos'])}")
        if p["review"]:
            print("\nNEEDS REVIEW (left untouched):")
            for cl, why in p["review"]:
                print(f"  {cl['name_key']:<20} {why}; source positions: {dict(cl['raw_pos'])}")
                for a in cl["active"]:
                    print(f"  {'':<20} {_fmt(a)}")
        print(f"\nExplicit ghost maps: {len(p['ghosts'])}")
        for g, c, why in p["ghosts"]:
            print(f"  ghost {g} -> {c}: {why}")

        if not args.apply:
            print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
            return 0
        if not p["merges"] and not p["ghosts"]:
            print("\nNothing to merge.")
            return 0
        conn.close()
        print(f"\nBackup    : {_backup(args.db)}")
        conn = sqlite3.connect(args.db)
        n = apply_plan(conn, plan(conn))
        print(f"Applied   : {n['deactivated']} PIDs deactivated, {n['mapped']} canonical-map rows, "
              f"{n['logged']} override_log rows")
        print("Next      : python -m scripts.map_ghost_pids_to_canonical_2026 --apply 1")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
