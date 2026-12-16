"""
scripts/apply_pvc_ceiling_2026.py — recompute stored apex_v2.3 rows under the effective-PVC ceiling.

Why
---
apex_composite = raw_score * pvc, where pvc = position_pvc * archetype_weight and archetype
weights run 0.6-1.4. With no ceiling, effective PVC reached 1.301 (QB-1/QB-3), 1.1835 (S-1),
1.1493 (WR-1), 1.1358 (WR-4), 1.1033 (ILB-2), 1.11 (QB-6) and 1.0496 (OG-1), pushing composites
past 100 (Mendoza 113.4) and ranking WR/ILB archetypes above CB/EDGE, whose weights were capped
at 1.0 on 2026-04-23 (commit d2b01b2). Session 126 adds engine.PVC_CEILING = 1.0; new scores get
it automatically. This script brings the stored rows in line.

What --apply 1 does
-------------------
For every apex_v2.3 row with pvc > PVC_CEILING (calibration artifacts excluded):
  pvc            -> PVC_CEILING
  apex_composite -> round(raw_score * PVC_CEILING, 1)
  apex_tier      -> compute_apex_tier(new composite)
  capital_base / capital_adjusted -> derive_capital_range(new composite), ONLY when the stored
                    value equals derive_capital_range(old composite) (auto-derived). Analyst-written
                    capital text is kept as is.
One override_log row per apex row (override_type PVC_CEILING, field apex_composite, old -> new).
raw_score, traits, archetype and narrative fields are untouched. No API calls.
Backup before write; one transaction; idempotent (a second run finds no pvc > ceiling).
Does NOT touch draft_results, the frozen pre-R1 baseline tables or board snapshots.

After applying
--------------
  python -m scripts.run_apex_scoring_2026 --batch divergence --apply 1   # divergence uses composite
  python -m scripts.rebuild_team_fit_2026 --apply 1                      # fit reads composite/tier

Usage
-----
  python -m scripts.apply_pvc_ceiling_2026 --apply 0   # dry run
  python -m scripts.apply_pvc_ceiling_2026 --apply 1   # write
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from draftos.apex.engine import PVC_CEILING, compute_apex_tier, derive_capital_range
from draftos.config import PATHS

MODEL_VERSION = "apex_v2.3"
APPLIED_BY = "apply_pvc_ceiling_2026"
RATIONALE = (f"Session 126 effective-PVC ceiling: pvc capped at {PVC_CEILING:.2f} so apex_composite "
             "stays on the 0-100 scale and non-premium archetypes cannot outrank CB/EDGE "
             "(CB/EDGE weights capped at 1.0 in d2b01b2).")


def plan(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT a.apex_id, a.prospect_id, a.season_id, p.display_name, p.position_group,
                  a.matched_archetype, a.raw_score, a.pvc, a.apex_composite, a.apex_tier,
                  a.capital_base, a.capital_adjusted
             FROM apex_scores a JOIN prospects p USING (prospect_id)
            WHERE a.model_version = ? AND a.pvc > ? AND COALESCE(a.is_calibration_artifact, 0) = 0
            ORDER BY a.apex_composite DESC, a.apex_id""",
        (MODEL_VERSION, PVC_CEILING),
    ).fetchall()
    out = []
    for (apex_id, pid, season, name, pos, arch, raw, pvc, comp, tier, cap_b, cap_a) in rows:
        new_comp = round(raw * PVC_CEILING, 1)
        old_derived = derive_capital_range(comp)
        new_derived = derive_capital_range(new_comp)
        out.append({
            "apex_id": apex_id, "prospect_id": pid, "season_id": season, "name": name,
            "pos": pos, "arch": (arch or "").split(" ")[0], "raw": raw,
            "old_pvc": pvc, "old_comp": comp, "old_tier": tier,
            "new_comp": new_comp, "new_tier": compute_apex_tier(new_comp),
            "cap_base": new_derived if cap_b == old_derived else cap_b,
            "cap_adj": new_derived if cap_a == old_derived else cap_a,
            "cap_kept": cap_b != old_derived,
        })
    return out


def apply_plan(conn: sqlite3.Connection, rows: list[dict]) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with conn:
        for r in rows:
            conn.execute(
                "UPDATE apex_scores SET pvc=?, apex_composite=?, apex_tier=?, capital_base=?, "
                "capital_adjusted=? WHERE apex_id=? AND pvc > ?",
                (PVC_CEILING, r["new_comp"], r["new_tier"], r["cap_base"], r["cap_adj"],
                 r["apex_id"], PVC_CEILING),
            )
            conn.execute(
                "INSERT INTO override_log (prospect_id, season_id, model_version, override_type, "
                "field_changed, old_value, new_value, magnitude, rationale, applied_at, applied_by) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (r["prospect_id"], r["season_id"], MODEL_VERSION, "PVC_CEILING", "apex_composite",
                 f"{r['old_comp']} {r['old_tier']} (pvc {r['old_pvc']})",
                 f"{r['new_comp']} {r['new_tier']} (pvc {PVC_CEILING})",
                 round(r["new_comp"] - r["old_comp"], 1), RATIONALE, now, APPLIED_BY),
            )
    return len(rows)


def _backup(db: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dst = db.parent.parent / "exports" / "backups" / f"draftos.sqlite.backup.pvc_ceiling_{ts}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(db, dst)
    return dst


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--db", type=Path, default=PATHS.db)
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db)
    rows = plan(conn)
    print(f"Target DB : {args.db}")
    print(f"Mode      : {'APPLY' if args.apply else 'DRY RUN'}")
    print(f"Ceiling   : pvc <= {PVC_CEILING}")
    print(f"Rows above ceiling: {len(rows)}   tier changes: "
          f"{sum(r['old_tier'] != r['new_tier'] for r in rows)}   "
          f"analyst capital kept: {sum(r['cap_kept'] for r in rows)}")
    for r in rows:
        mark = "*" if r["old_tier"] != r["new_tier"] else " "
        print(f" {mark} {r['name']:<24} {r['pos']:<4} {r['arch']:<7} raw {r['raw']:>5}  "
              f"pvc {r['old_pvc']:.4f}  {r['old_comp']:>6} {r['old_tier']:<6} -> "
              f"{r['new_comp']:>5} {r['new_tier']:<6}  {r['cap_base']}")
    if not args.apply:
        print("\n[DRY RUN] No changes written. Re-run with --apply 1.")
        conn.close()
        return 0
    if not rows:
        print("Nothing to apply.")
        conn.close()
        return 0
    conn.close()
    print(f"Backup    : {_backup(args.db)}")
    conn = sqlite3.connect(args.db)
    n = apply_plan(conn, rows)
    left = conn.execute("SELECT COUNT(*) FROM apex_scores WHERE model_version=? AND pvc > ? "
                        "AND COALESCE(is_calibration_artifact,0)=0", (MODEL_VERSION, PVC_CEILING)).fetchone()[0]
    conn.close()
    print(f"Applied   : {n} apex rows, {n} override_log rows; rows still above ceiling: {left}")
    print("Next      : python -m scripts.run_apex_scoring_2026 --batch divergence --apply 1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
