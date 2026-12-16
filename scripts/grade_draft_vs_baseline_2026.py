"""
scripts/grade_draft_vs_baseline_2026.py — grade APEX vs consensus against the 2026 draft.

Read-only. Every number comes from the frozen pre-draft baseline (migration
0062_predraft_baseline_2026, MS-1): v_draft_audit_2026, apex_predraft_2026 and
consensus_predraft_2026. Live tables (apex_scores, prospect_consensus_rankings)
are never read, so re-scores and consensus rebuilds cannot move the grade.

What it reports
---------------
  1. Spearman rank correlation of each signal with actual pick number
     (pre-R1 APEX composite, pre-R1 APEX raw_score, pre-R1 consensus rank,
     and the values recorded in draft_results for contrast).
  2. Hit rate: of each signal's top N, how many were drafted in the picks covered.
     APEX pool = canonical pre-R1 apex_v2.3 rows (calibration artifacts excluded).
     Consensus is reported on its full pool and restricted to the APEX pool.
  3. Pre-R1 APEX tier by actual round.
  4. Head to head: within the APEX pool, whose rank was closer to the actual pick.
  5. The largest APEX-vs-consensus rank gaps among drafted players.

Draft slot is a market outcome, not ground truth. Use career_outcome once populated.

Usage
-----
  python -m scripts.grade_draft_vs_baseline_2026
  python -m scripts.grade_draft_vs_baseline_2026 --json data/exports/draft_grade_2026.json
  python -m scripts.grade_draft_vs_baseline_2026 --db path/to/copy.sqlite --top 8
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from draftos.config import PATHS

SEASON_ID = 1
AUDIT_MODEL_VERSION = "apex_v2.3"
TIERS = ["ELITE", "DAY1", "DAY2", "DAY3", "UDFA-P", "UDFA"]

REQUIRED = ("v_draft_audit_2026", "apex_predraft_2026", "consensus_predraft_2026")


# ---------------------------------------------------------------------------
# Statistics (stdlib only)
# ---------------------------------------------------------------------------

def average_ranks(values: list[float]) -> list[float]:
    """1-based ranks; ties share the mean of their positions."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(x: list[float], y: list[float]) -> float | None:
    if len(x) != len(y) or len(x) < 3:
        return None
    a, b = average_ranks(x), average_ranks(y)
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    var = (sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b)) ** 0.5
    return cov / var if var else None


# ---------------------------------------------------------------------------
# Grade
# ---------------------------------------------------------------------------

def load(conn: sqlite3.Connection) -> tuple[list[dict], dict[int, dict], dict[int, int]]:
    missing = [t for t in REQUIRED if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone() is None]
    if missing:
        raise SystemExit(f"missing {missing}: apply migration 0062_predraft_baseline_2026 "
                         f"and run scripts.freeze_predraft_baseline_2026 first")
    picks = [dict(r) for r in conn.execute(
        "SELECT * FROM v_draft_audit_2026 WHERE season_id=? ORDER BY pick_overall", (SEASON_ID,))]
    if not picks:
        raise SystemExit("v_draft_audit_2026 is empty: is the baseline frozen and draft_results loaded?")
    apex = {r["pid"]: dict(r) for r in conn.execute(
        "SELECT canonical_prospect_id AS pid, apex_composite, raw_score, apex_tier "
        "FROM apex_predraft_2026 WHERE season_id=? AND model_version=? "
        "AND is_canonical_row=1 AND is_calibration_artifact=0 AND canonical_prospect_id IS NOT NULL",
        (SEASON_ID, AUDIT_MODEL_VERSION))}
    cons = {r[0]: r[1] for r in conn.execute(
        "SELECT canonical_prospect_id, consensus_rank FROM consensus_predraft_2026 "
        "WHERE season_id=? AND is_canonical_row=1 AND canonical_prospect_id IS NOT NULL",
        (SEASON_ID,))}
    return picks, apex, cons


def _rank_map(items: dict[int, float], descending: bool) -> dict[int, int]:
    order = sorted(items, key=lambda p: ((-items[p]) if descending else items[p], p))
    return {p: i + 1 for i, p in enumerate(order)}


def grade(conn: sqlite3.Connection, top_gaps: int = 10) -> dict:
    picks, apex, cons = load(conn)
    n_picks = len(picks)
    drafted = {p["prospect_id"] for p in picks}

    signals = [
        ("consensus_pre_r1", "predraft_consensus_rank", 1),
        ("apex_raw_pre_r1", "predraft_raw_score", -1),
        ("apex_composite_pre_r1", "predraft_apex_composite", -1),
        ("consensus_recorded_at_draft", "recorded_consensus_rank_at_draft", 1),
        ("apex_recorded_at_draft", "recorded_apex_score_at_draft", -1),
    ]
    corr = {}
    for name, col, sign in signals:
        rows = [(p["pick_overall"], p[col]) for p in picks if p[col] is not None]
        rho = spearman([r[0] for r in rows], [sign * r[1] for r in rows])
        corr[name] = {"rho": None if rho is None else round(rho, 3), "n": len(rows)}

    apex_comp_rank = _rank_map({p: a["apex_composite"] for p, a in apex.items()
                                if a["apex_composite"] is not None}, descending=True)
    apex_raw_rank = _rank_map({p: a["raw_score"] for p, a in apex.items()
                               if a["raw_score"] is not None}, descending=True)
    cons_full_rank = _rank_map(cons, descending=False)
    cons_pool_rank = _rank_map({p: r for p, r in cons.items() if p in apex}, descending=False)

    def hits(rank_map: dict[int, int]) -> int:
        return sum(1 for p, r in rank_map.items() if r <= n_picks and p in drafted)

    hit = {
        "top_n": n_picks,
        "consensus_full_pool": {"hits": hits(cons_full_rank), "pool": len(cons_full_rank)},
        "consensus_apex_pool": {"hits": hits(cons_pool_rank), "pool": len(cons_pool_rank)},
        "apex_raw": {"hits": hits(apex_raw_rank), "pool": len(apex_raw_rank)},
        "apex_composite": {"hits": hits(apex_comp_rank), "pool": len(apex_comp_rank)},
    }

    by_round: dict[int, Counter] = {}
    for p in picks:
        by_round.setdefault(p["pick_round"], Counter())[p["predraft_apex_tier"] or "none"] += 1
    tiers = {f"R{rd}": {t: c[t] for t in TIERS + ["none"] if c[t]} for rd, c in sorted(by_round.items())}

    h2h = Counter()
    gaps = []
    for p in picks:
        pid, pick = p["prospect_id"], p["pick_overall"]
        a, c = apex_comp_rank.get(pid), cons_pool_rank.get(pid)
        if a is None or c is None:
            h2h["unranked"] += 1
            continue
        da, dc = abs(a - pick), abs(c - pick)
        h2h["apex_closer" if da < dc else "consensus_closer" if dc < da else "tie"] += 1
        gaps.append({"pick": pick, "prospect_id": pid, "name": p["display_name"],
                     "position": p["position_group"], "apex_rank": a, "consensus_rank": c,
                     "gap": a - c, "closer": "apex" if da < dc else "consensus" if dc < da else "tie"})
    gaps.sort(key=lambda g: (-abs(g["gap"]), g["pick"]))

    return {
        "season_id": SEASON_ID,
        "model_version": AUDIT_MODEL_VERSION,
        "picks": n_picks,
        "rounds": sorted(by_round),
        "spearman_vs_pick": corr,
        "hit_rate": hit,
        "predraft_tier_by_round": tiers,
        "head_to_head_apex_pool": {"apex_closer": h2h["apex_closer"],
                                   "consensus_closer": h2h["consensus_closer"],
                                   "tie": h2h["tie"], "unranked": h2h["unranked"]},
        "largest_gaps": gaps[:top_gaps],
    }


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

LABELS = {
    "consensus_pre_r1": "Consensus, pre-R1",
    "apex_raw_pre_r1": "APEX raw score, pre-R1",
    "apex_composite_pre_r1": "APEX composite, pre-R1",
    "consensus_recorded_at_draft": "Consensus, recorded in draft_results",
    "apex_recorded_at_draft": "APEX, recorded in draft_results",
}


def print_report(g: dict) -> None:
    print(f"2026 draft grade vs frozen pre-R1 baseline ({g['model_version']}, "
          f"{g['picks']} picks, rounds {g['rounds']})")
    print("\nSpearman rank correlation with actual pick (higher = tracked draft order better)")
    for k, v in g["spearman_vs_pick"].items():
        rho = "n/a" if v["rho"] is None else f"{v['rho']:.3f}"
        print(f"  {LABELS[k]:<40} {rho:>6}  n={v['n']}")
    h = g["hit_rate"]
    print(f"\nTop {h['top_n']} -> drafted in these picks")
    for k, lab in (("consensus_full_pool", "Consensus (full pool)"),
                   ("consensus_apex_pool", "Consensus (APEX-scored pool)"),
                   ("apex_raw", "APEX raw score"), ("apex_composite", "APEX composite")):
        print(f"  {lab:<30} {h[k]['hits']:>3}  (pool {h[k]['pool']})")
    print("\nPre-R1 APEX tier by actual round")
    for rd, t in g["predraft_tier_by_round"].items():
        print(f"  {rd}: " + ", ".join(f"{k} {v}" for k, v in t.items()))
    hh = g["head_to_head_apex_pool"]
    print(f"\nCloser to actual pick (ranked within APEX pool): consensus {hh['consensus_closer']}, "
          f"APEX {hh['apex_closer']}, tie {hh['tie']}, unranked {hh['unranked']}")
    print("\nLargest APEX-vs-consensus rank gaps among drafted players")
    print(f"  {'pick':>4}  {'name':<26} {'pos':<5} {'APEX':>5} {'cons':>5}  closer")
    for x in g["largest_gaps"]:
        print(f"  {x['pick']:>4}  {(x['name'] or '?'):<26} {(x['position'] or ''):<5} "
              f"{x['apex_rank']:>5} {x['consensus_rank']:>5}  {x['closer']}")
    print("\nNote: draft slot is a market outcome, not ground truth. Re-grade on career_outcome.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Grade APEX vs consensus against the 2026 draft (read-only).")
    ap.add_argument("--db", type=Path, default=PATHS.db)
    ap.add_argument("--json", type=Path, default=None, help="also write the result as JSON")
    ap.add_argument("--top", type=int, default=10, help="number of largest gaps to list")
    args = ap.parse_args(argv)

    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        g = grade(conn, top_gaps=args.top)
    finally:
        conn.close()
    print_report(g)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(g, indent=2))
        print(f"\nJSON: {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
