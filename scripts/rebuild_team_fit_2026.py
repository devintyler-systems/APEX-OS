"""
scripts/rebuild_team_fit_2026.py

Idempotent recompute of the team-fit layer for the 300-prospect APEX v2.3
universe (season_id=1, 2026 draft).

What this script does
---------------------
1. Reads 300 active, non-calibration APEX v2.3 prospects from apex_scores.
2. Reads all 32 active team contexts from team_draft_context.
3. Computes a deterministic fit score for every prospect × team pair (9 600 rows)
   using the existing evaluate_team_fit() engine.
4. Creates team_prospect_fit if it does not exist (additive migration).
5. Backs up the DB, then in one transaction DELETEs every season_id=1 row in
   team_prospect_fit and INSERTs the full recomputed set. team_prospect_fit is
   derived data (same pattern as build_consensus_2026), so a full rewrite is
   the only way to drop rows for prospects that left the universe.
6. GUARD: refuses to apply if an ACTIVE prospect would lose its fit rows
   because it has no apex_v2.3 score row (score loss, not a universe change).
   Override only after investigating: --allow-unscored-drop 1.

Constraints
-----------
- season_id=1 only. Script refuses any other season value.
- Does NOT touch apex_scores, prospect_consensus_rankings, or tags.
- Idempotent: re-running produces identical rows (deterministic engine);
  only last_updated differs between runs.

Usage
-----
    python -m scripts.rebuild_team_fit_2026 --apply 0   # dry run
    python -m scripts.rebuild_team_fit_2026 --apply 1   # write (delete + rewrite)
    python -m scripts.rebuild_team_fit_2026 --apply 1 --allow-unscored-drop 1
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from draftos.config import PATHS
from draftos.db.connect import connect
from draftos.team_fitevaluator import evaluate_team_fit

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SEASON_ID      = 1
MODEL_VERSION  = "apex_v2.3"

# Mirrors the role-outcome strings emitted by team_fitevaluator._verdict branches.
_ROLE_SCORE: dict[str, int] = {
    "Day 1 starter":                                   85,
    "Sub-package role early, full-time by Year 2":     74,
    "Needs redshirt runway":                           58,
}

# ---------------------------------------------------------------------------
# DDL (additive — CREATE TABLE IF NOT EXISTS)
# ---------------------------------------------------------------------------

_CREATE_FIT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS team_prospect_fit (
    prospect_id     INTEGER NOT NULL,
    team_id         TEXT    NOT NULL,
    season_id       INTEGER NOT NULL DEFAULT 1,
    fit_score       REAL,
    fit_tier        TEXT,
    deployment_fit  INTEGER,
    pick_fit        INTEGER,
    fm_risk_score   INTEGER,
    verdict         TEXT,
    why_for         TEXT,
    why_against     TEXT,
    confidence      REAL,
    fit_explanation TEXT,
    last_updated    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (prospect_id, team_id, season_id)
);
"""

_CREATE_FIT_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_team_prospect_fit_team_season "
    "ON team_prospect_fit (team_id, season_id);",
    "CREATE INDEX IF NOT EXISTS idx_team_prospect_fit_prospect_season "
    "ON team_prospect_fit (prospect_id, season_id);",
]

_DELETE_SEASON_SQL = "DELETE FROM team_prospect_fit WHERE season_id = ?"

_INSERT_SQL = """
INSERT INTO team_prospect_fit (
    prospect_id, team_id, season_id,
    fit_score, fit_tier,
    deployment_fit, pick_fit, fm_risk_score,
    verdict, why_for, why_against, confidence,
    fit_explanation, last_updated
) VALUES (
    ?, ?, ?,
    ?, ?,
    ?, ?, ?,
    ?, ?, ?, ?,
    ?, ?
)
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _loads(v: str | None, fallback):
    if not v:
        return fallback
    try:
        return json.loads(v)
    except Exception:
        return fallback


def backup_db() -> Path:
    src     = PATHS.db
    ts      = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = PATHS.root / "data" / "exports" / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    dst     = out_dir / f"draftos_{ts}_rebuild_team_fit.sqlite"
    shutil.copy2(src, dst)
    return dst


def _recompute_composite(result: dict) -> float:
    """
    Re-derive the composite score from the returned TeamFitResult fields.
    Mirrors the formula in team_fitevaluator.evaluate_team_fit() exactly:
        composite = 0.35*deployment + 0.25*pick_fit + 0.20*(100-fm_risk)
                    + 0.15*role_score + 0.05*65
    role_score is mapped from role_outcome because the evaluator does not
    expose it directly as a return field.
    """
    role_score = _ROLE_SCORE.get(result["role_outcome"], 58)
    raw = (
        0.35 * result["deployment_fit"] +
        0.25 * result["pick_fit"] +
        0.20 * (100 - result["fm_risk_score"]) +
        0.15 * role_score +
        0.05 * 65
    )
    return round(max(0.0, min(100.0, raw)), 1)


def _fit_tier(score: float) -> str:
    if score >= 80:
        return "IDEAL"
    if score >= 70:
        return "STRONG"
    if score >= 60:
        return "VIABLE"
    if score >= 50:
        return "FRINGE"
    return "POOR"


def _fit_explanation(prospect: dict, team_ctx: dict, result: dict) -> str:
    archetype = prospect["matched_archetype"] or prospect["position_group"]
    # scheme_family is set for the 24 default teams; pilot teams retain None
    # so fall back to primary_defense_family
    scheme = (
        team_ctx.get("scheme_family")
        or team_ctx.get("primary_defense_family")
        or "balanced-prototype"
    )
    verdict = result["verdict"]
    why = result["why_for"][0] if result["why_for"] else ""
    explanation = f"{archetype} | {scheme} | {verdict}"
    if why:
        explanation += f". {why}"
    return explanation


# ---------------------------------------------------------------------------
# Data loaders
# ---------------------------------------------------------------------------

def _load_prospects(conn) -> list[dict]:
    """
    Load all 300 active, non-calibration APEX v2.3 prospects.
    Uses correct apex_scores column names (failure_mode_primary / capital_adjusted).
    """
    rows = conn.execute(
        """
        SELECT
            p.prospect_id,
            p.display_name,
            p.position_group,
            a.matched_archetype,
            a.failure_mode_primary,
            a.failure_mode_secondary,
            a.capital_adjusted,
            a.apex_composite,
            a.apex_tier,
            a.eval_confidence,
            d.divergence_rank_delta
        FROM apex_scores a
        JOIN prospects p
            ON p.prospect_id = a.prospect_id
           AND p.season_id   = a.season_id
        LEFT JOIN divergence_flags d
            ON d.prospect_id   = a.prospect_id
           AND d.season_id     = a.season_id
           AND d.model_version = a.model_version
        WHERE a.season_id  = ?
          AND a.model_version = ?
          AND p.is_active = 1
          AND (a.is_calibration_artifact = 0 OR a.is_calibration_artifact IS NULL)
        ORDER BY a.apex_composite DESC
        """,
        (SEASON_ID, MODEL_VERSION),
    ).fetchall()

    prospects = []
    for r in rows:
        # Extract FM codes (e.g. "FM-4 Body Breakdown" → "FM-4")
        fms = [
            x.split()[0]
            for x in [r["failure_mode_primary"], r["failure_mode_secondary"]]
            if x
        ]
        prospects.append({
            "prospect_id":        r["prospect_id"],
            "display_name":       r["display_name"],
            "position_group":     r["position_group"],
            "matched_archetype":  r["matched_archetype"] or r["position_group"],
            "active_fm_codes":    fms,
            "capital_range":      r["capital_adjusted"],  # use adjusted
            "apex_tier":          r["apex_tier"],
            "eval_confidence":    r["eval_confidence"],
            "divergence_rank_delta": r["divergence_rank_delta"],
        })
    return prospects


_PRESSURE_LABEL: dict[int, str] = {}  # built lazily via _pressure_label()

def _pressure_label(score: int) -> str:
    """Convert numeric pressure_score (0-100) back to text label for the evaluator."""
    if score >= 70:
        return "high"
    if score >= 45:
        return "medium"
    return "low"


def _load_teams(conn) -> dict[str, dict]:
    """
    Load all 32 team contexts from v_team_fit_context_2026 (Migration 0054).

    The view assembles the evaluator-ready payload from:
      - team_context_snapshots (scheme_family, capital_profile, etc.)
      - team_needs_2026        (PREMIUM/SECONDARY needs as ordered JSON)
      - team_depth_pressure_2026 (pressure per position_group as JSON)
      - team_draft_context     (LEFT JOIN for primary_defense_family, coverage_bias,
                                man_rate_tolerance, draft_capital_json, team_name)

    Prerequisite: seed_team_context_normalized_2026.py --apply 1 must have run.
    Falls back gracefully to empty lists/dicts if the normalized tables are not yet
    populated (view returns NULL JSON columns → parsed as empty collections).
    """
    view_exists = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='view' "
        "AND name='v_team_fit_context_2026'"
    ).fetchone()[0]
    if not view_exists:
        print("ERROR: v_team_fit_context_2026 not found. "
              "Run migration 0054_team_context_normalized.sql first.")
        sys.exit(1)

    rows = conn.execute(
        "SELECT * FROM v_team_fit_context_2026 WHERE season_id = ? ORDER BY team_id",
        (SEASON_ID,),
    ).fetchall()

    if not rows:
        print("ERROR: v_team_fit_context_2026 returned 0 rows. "
              "Run seed_team_context_normalized_2026 --apply 1 first.")
        sys.exit(1)

    teams = {}
    for r in rows:
        # Parse needs_json → premium_needs list (PREMIUM tier only, ordered by rank)
        needs_raw = _loads(r["needs_json"], [])
        premium_needs = [n["position"] for n in needs_raw if n.get("tier") == "PREMIUM"]
        secondary_needs = [n["position"] for n in needs_raw if n.get("tier") == "SECONDARY"]

        # Parse depth_pressure_json → {position_group: "high"/"medium"/"low"} dict
        depth_raw = _loads(r["depth_pressure_json"], [])
        depth_chart_pressure = {
            d["position_group"]: _pressure_label(d["pressure"])
            for d in depth_raw
        }

        teams[r["team_id"]] = {
            "team_id":                r["team_id"],
            "team_name":              r["team_name"],
            "development_timeline":   r["development_timeline"],
            "risk_tolerance":         r["risk_tolerance"],
            "primary_defense_family": r["primary_defense_family"],
            "coverage_bias":          r["coverage_bias"],
            "man_rate_tolerance":     r["man_rate_tolerance"],
            "premium_needs":          premium_needs,
            "secondary_needs":        secondary_needs,
            "depth_chart_pressure":   depth_chart_pressure,
            "draft_capital":          _loads(r["draft_capital_json"], {}),
            "scheme_family":          r["scheme_family"],
            "play_style_notes":       r["play_style_notes"],
        }
    return teams


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

def _ensure_fit_table(conn) -> bool:
    """Create team_prospect_fit + indexes if they don't exist. Returns True if created."""
    existed = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
        "AND name='team_prospect_fit'"
    ).fetchone()[0]
    conn.execute(_CREATE_FIT_TABLE_SQL)
    for idx_sql in _CREATE_FIT_INDEX_SQL:
        conn.execute(idx_sql)
    return not existed


def _build_records(prospects: list[dict], teams: dict[str, dict], ts: str) -> list[tuple]:
    """
    Compute evaluate_team_fit() for every prospect × team and return a list of
    INSERT tuples.  Pure computation — no DB access.
    """
    records: list[tuple] = []
    for prospect in prospects:
        for team_id, team_ctx in teams.items():
            result     = evaluate_team_fit(prospect, team_ctx)
            fit_score  = _recompute_composite(result)
            fit_tier   = _fit_tier(fit_score)
            explanation = _fit_explanation(prospect, team_ctx, result)
            records.append((
                prospect["prospect_id"],
                team_id,
                SEASON_ID,
                fit_score,
                fit_tier,
                result["deployment_fit"],
                result["pick_fit"],
                result["fm_risk_score"],
                result["verdict"],
                json.dumps(result["why_for"]),
                json.dumps(result["why_against"]),
                result["confidence"],
                explanation,
                ts,
            ))
    return records


def _print_delta_vs_db(conn, records: list[tuple], prospects: list[dict]) -> None:
    """Compare computed fit_score/fit_tier with the rows currently in team_prospect_fit."""
    exists = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='team_prospect_fit'"
    ).fetchone()[0]
    if not exists:
        print("Delta vs DB : team_prospect_fit does not exist yet (all rows new).\n")
        return
    current = {
        (r["prospect_id"], r["team_id"]): (r["fit_score"], r["fit_tier"])
        for r in conn.execute(
            "SELECT prospect_id, team_id, fit_score, fit_tier FROM team_prospect_fit WHERE season_id = ?",
            (SEASON_ID,),
        )
    }
    meta = {p["prospect_id"]: p for p in prospects}
    changed, tier_moves, by_pos = [], 0, {}
    for rec in records:
        old = current.get((rec[0], rec[1]))
        if old is None or abs((old[0] or 0) - rec[3]) > 1e-9:
            changed.append((rec, old))
            pos = meta[rec[0]]["position_group"]
            by_pos[pos] = by_pos.get(pos, 0) + 1
            if old is None or old[1] != rec[4]:
                tier_moves += 1
    print(f"Delta vs DB : {len(changed)} of {len(records)} rows change score; {tier_moves} change tier")
    for pos, n in sorted(by_pos.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {pos:<5} : {n}")
    big = sorted(changed, key=lambda t: -abs(t[0][3] - (t[1][0] if t[1] else 0)))[:10]
    if big:
        print("Largest moves:")
        for rec, old in big:
            o = f"{old[0]:>5.1f} {old[1]:<6}" if old else "  new       "
            print(f"  pid={rec[0]:>5d} {meta[rec[0]]['display_name'][:22]:<22} {rec[1]:<4} "
                  f"{o} -> {rec[3]:>5.1f} {rec[4]}")
    print()


def _rows_to_drop(conn, prospects: list[dict]) -> tuple[list[tuple], list[tuple]]:
    """
    Prospects with stored season rows that the rewrite will not recreate.
    Returns (inactive_or_out_of_universe, active_unscored):
      - active_unscored: prospects.is_active=1 with NO apex_v2.3 score row.
        These rows exist because scores existed when the table was last built;
        dropping them silently would hide score loss.
    """
    exists = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='team_prospect_fit'"
    ).fetchone()[0]
    if not exists:
        return [], []
    keep = {p["prospect_id"] for p in prospects}
    rows = conn.execute(
        """
        SELECT f.prospect_id, COUNT(*) AS n, p.display_name, p.is_active,
               EXISTS (SELECT 1 FROM apex_scores a
                       WHERE a.prospect_id = f.prospect_id AND a.season_id = f.season_id
                         AND a.model_version = ?) AS has_v23
        FROM team_prospect_fit f
        LEFT JOIN prospects p ON p.prospect_id = f.prospect_id AND p.season_id = f.season_id
        WHERE f.season_id = ?
        GROUP BY f.prospect_id
        ORDER BY f.prospect_id
        """,
        (MODEL_VERSION, SEASON_ID),
    ).fetchall()
    out_of_universe, active_unscored = [], []
    for r in rows:
        if r["prospect_id"] in keep:
            continue
        item = (r["prospect_id"], r["display_name"] or "?", r["n"])
        if r["is_active"] == 1 and not r["has_v23"]:
            active_unscored.append(item)
        else:
            out_of_universe.append(item)
    return out_of_universe, active_unscored


def _run(apply: bool, allow_unscored_drop: bool = False) -> None:
    with connect() as conn:
        # ------------------------------------------------------------------
        # Load universe
        # ------------------------------------------------------------------
        prospects = _load_prospects(conn)
        teams     = _load_teams(conn)

        teams_with_needs    = sum(1 for t in teams.values() if t["premium_needs"])
        teams_with_pressure = sum(1 for t in teams.values() if t["depth_chart_pressure"])
        print(f"Prospects loaded                    : {len(prospects)}")
        print(f"Teams loaded                        : {len(teams)}")
        print(f"Teams with premium_needs populated  : {teams_with_needs}/{len(teams)}")
        print(f"Teams with depth_pressure populated : {teams_with_pressure}/{len(teams)}")
        print(f"Rows to compute                     : {len(prospects) * len(teams)}")
        print(f"Mode                                : {'APPLY' if apply else 'DRY RUN'}")
        print(f"Context source                      : v_team_fit_context_2026")
        print()

        if len(prospects) == 0:
            print("ERROR: No prospects found. Check apex_v2.3 model_version in apex_scores.")
            sys.exit(1)
        if len(teams) == 0:
            print("ERROR: No teams found. Run seed_team_draft_context_2026 first.")
            sys.exit(1)

        # ------------------------------------------------------------------
        # Compute all records (no DB writes yet)
        # ------------------------------------------------------------------
        ts      = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        records = _build_records(prospects, teams, ts)
        print(f"Records computed : {len(records)}")

        # Tier distribution summary
        tier_counts: dict[str, int] = {}
        for r in records:
            tier_counts[r[4]] = tier_counts.get(r[4], 0) + 1
        for tier in ("IDEAL", "STRONG", "VIABLE", "FRINGE", "POOR"):
            print(f"  {tier:<7} : {tier_counts.get(tier, 0)}")
        print()

        _print_delta_vs_db(conn, records, prospects)

        dropped, unscored = _rows_to_drop(conn, prospects)
        print(f"Rows dropped by rewrite (inactive / out of universe): "
              f"{sum(n for _, _, n in dropped)} rows, {len(dropped)} prospects")
        print(f"Rows dropped by rewrite (ACTIVE, no {MODEL_VERSION} score): "
              f"{sum(n for _, _, n in unscored)} rows, {len(unscored)} prospects")
        for pid, name, n in unscored:
            print(f"  pid={pid:>5d}  {name:<26s} rows={n}")
        print()
        if unscored and apply and not allow_unscored_drop:
            print("REFUSED: active prospects would lose fit rows because they have no "
                  f"{MODEL_VERSION} score row. Restore or re-score them first, or re-run with "
                  "--allow-unscored-drop 1 after confirming the loss is intended.")
            sys.exit(2)

        if not apply:
            # Sample: top-5 fit scores across all pairs
            sorted_recs = sorted(records, key=lambda r: r[3], reverse=True)
            print("Top-5 fit pairs (dry run preview):")
            for rec in sorted_recs[:5]:
                print(f"  pid={rec[0]:>5d}  team={rec[1]:<5s}  score={rec[3]:>5.1f}  tier={rec[4]}  {rec[12][:60]}")
            print()
            print("Dry run complete. No changes written.")
            return

        # ------------------------------------------------------------------
        # Apply
        # ------------------------------------------------------------------
        backup_path = backup_db()
        print(f"Backup : {backup_path}")

        table_created = _ensure_fit_table(conn)
        if table_created:
            print("team_prospect_fit table created (new).")
        else:
            print("team_prospect_fit table already exists.")

        # sqlite3 opens an implicit transaction at the DELETE; commit covers
        # DELETE + INSERTs together, rollback restores the prior rows.
        try:
            deleted = conn.execute(_DELETE_SEASON_SQL, (SEASON_ID,)).rowcount
            conn.executemany(_INSERT_SQL, records)
            conn.commit()
        except Exception:
            conn.rollback()
            print("ERROR: rewrite failed; transaction rolled back. DB unchanged.")
            raise
        print(f"Deleted  : {deleted} rows (season_id={SEASON_ID})")
        print(f"Inserted : {len(records)} rows")

        # Verify
        count = conn.execute(
            "SELECT COUNT(*) FROM team_prospect_fit WHERE season_id = ?",
            (SEASON_ID,),
        ).fetchone()[0]
        print(f"Verified : {count} rows in team_prospect_fit (season_id={SEASON_ID})")

        tier_dist = conn.execute(
            """
            SELECT fit_tier, COUNT(*) cnt
            FROM team_prospect_fit
            WHERE season_id = ?
            GROUP BY fit_tier
            ORDER BY cnt DESC
            """,
            (SEASON_ID,),
        ).fetchall()
        print("Tier distribution (DB):")
        for r in tier_dist:
            print(f"  {r['fit_tier']:<7} : {r['cnt']}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rebuild team-fit layer for all 300 APEX v2.3 prospects × 32 teams."
    )
    parser.add_argument(
        "--apply",
        type=int,
        default=0,
        choices=[0, 1],
        help="0 = dry run (default), 1 = write to DB",
    )
    parser.add_argument(
        "--allow-unscored-drop",
        type=int,
        default=0,
        choices=[0, 1],
        help="1 = allow dropping fit rows for ACTIVE prospects with no score row",
    )
    args = parser.parse_args()
    _run(apply=bool(args.apply), allow_unscored_drop=bool(args.allow_unscored_drop))


if __name__ == "__main__":
    main()
