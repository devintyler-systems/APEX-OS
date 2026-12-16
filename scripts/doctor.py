from __future__ import annotations

# Allow running as:
#   python scripts/doctor.py
#   python -m scripts.doctor
#
# When run as a file path, Python sets sys.path[0] to /scripts which breaks
# `import draftos`. We explicitly add repo root.

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from draftos.db.connect import connect  # noqa: E402
from draftos.config import PATHS  # noqa: E402

REQUIRED_TABLES = [
    "meta_migrations",
    "sources",
    "seasons",
    "prospects",
    "source_players",
    "source_player_map",
    "source_rankings",
    "models",
    "model_outputs",
]


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise SystemExit(f"FAIL: {msg}")


def main() -> None:
    print(f"ROOT: {PATHS.root}")
    print(f"DB:   {PATHS.db}")

    _require(PATHS.db.exists(), "DB file does not exist. Run migrate first.")

    with connect() as conn:
        tables = {
            r["name"]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
        }

        missing = [t for t in REQUIRED_TABLES if t not in tables]
        _require(not missing, f"missing tables: {missing}")

        # Phase 1 invariants (seeded basics)
        season = conn.execute(
            "SELECT season_id FROM seasons WHERE draft_year = ?;",
            (2026,),
        ).fetchone()
        _require(season is not None, "season 2026 not seeded (draft_year=2026)")

        model = conn.execute(
            """
            SELECT m.model_id
            FROM models m
            JOIN seasons s ON s.season_id = m.season_id
            WHERE s.draft_year = ? AND m.model_key = ?;
            """,
            (2026, "v1_default"),
        ).fetchone()
        _require(model is not None, "model v1_default not seeded for 2026")

        for t in ["sources", "seasons", "prospects", "source_players", "source_rankings", "models"]:
            c = conn.execute(f"SELECT COUNT(*) AS n FROM {t};").fetchone()["n"]
            print(f"{t}: {c}")


        # Active sources (post-migration 0005)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(sources);").fetchall()}
        if "is_active" in cols:
            active = conn.execute("SELECT COUNT(*) AS n FROM sources WHERE is_active = 1;").fetchone()["n"]
            print(f"sources_active: {active}")

        # Draft Mode checks (migrations 0055–0056)
        views = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='view';"
            ).fetchall()
        }

        if "drafted_picks_2026" in tables:
            drafted_n = conn.execute(
                "SELECT COUNT(*) AS n FROM drafted_picks_2026;"
            ).fetchone()["n"]
            print(f"drafted_picks_2026: {drafted_n} rows")

            # No duplicate pick numbers within a season
            dup_picks = conn.execute(
                """
                SELECT COUNT(*) AS n FROM (
                    SELECT season_id, pick_number, COUNT(*) AS c
                    FROM drafted_picks_2026
                    GROUP BY season_id, pick_number
                    HAVING c > 1
                )
                """
            ).fetchone()["n"]
            _require(dup_picks == 0, f"drafted_picks_2026: {dup_picks} duplicate pick_number rows")

            # No duplicate prospect_ids within a season
            dup_pids = conn.execute(
                """
                SELECT COUNT(*) AS n FROM (
                    SELECT season_id, prospect_id, COUNT(*) AS c
                    FROM drafted_picks_2026
                    GROUP BY season_id, prospect_id
                    HAVING c > 1
                )
                """
            ).fetchone()["n"]
            _require(dup_pids == 0, f"drafted_picks_2026: {dup_pids} duplicate prospect_id rows")

            # All season_id values must be 1
            bad_season = conn.execute(
                "SELECT COUNT(*) AS n FROM drafted_picks_2026 WHERE season_id != 1;"
            ).fetchone()["n"]
            _require(bad_season == 0, f"drafted_picks_2026: {bad_season} rows with season_id != 1")

        _require("v_draft_remaining_2026" in views,   "view v_draft_remaining_2026 missing (migration 0056)")
        _require("v_draft_team_board_2026" in views,  "view v_draft_team_board_2026 missing (migration 0056)")

        # PVC archetype weights sanity check
        if "pvc_archetype_weights" in tables:
            w_total = conn.execute(
                "SELECT COUNT(*) AS n FROM pvc_archetype_weights;"
            ).fetchone()["n"]
            w_trusted = conn.execute(
                "SELECT COUNT(*) AS n FROM pvc_archetype_weights WHERE trusted = 1;"
            ).fetchone()["n"]
            w_untrusted = w_total - w_trusted
            _require(w_total >= 60, f"pvc_archetype_weights: only {w_total} rows (expected >=60)")
            print(f"pvc_archetype_weights: {w_total} rows  trusted={w_trusted}  untrusted={w_untrusted}")

            if w_untrusted > 0:
                untrusted_rows = conn.execute(
                    """
                    SELECT position_group, archetype_code, weight, n_contracts, notes
                    FROM pvc_archetype_weights
                    WHERE trusted = 0
                    ORDER BY position_group, archetype_code;
                    """
                ).fetchall()
                for ur in untrusted_rows:
                    note = ur["notes"] or ""
                    print(
                        f"  untrusted: {ur['position_group']}/{ur['archetype_code']}"
                        f"  w={ur['weight']:.3f}  n={ur['n_contracts']}"
                        f"  ({note[:60]})"
                    )

            # Sample join: scored prospects -> weights table
            # ILB/OLB mapped to LB to match normalization in the weights builder.
            sample = conn.execute(
                """
                SELECT p.display_name,
                       p.position_group,
                       substr(a.matched_archetype, 1, instr(a.matched_archetype || ' ', ' ') - 1) AS archetype_code,
                       w.weight,
                       w.trusted
                FROM apex_scores a
                JOIN prospects p ON p.prospect_id = a.prospect_id
                LEFT JOIN pvc_archetype_weights w
                  ON w.position_group = CASE
                       WHEN p.position_group IN ('ILB','OLB') THEN 'LB'
                       ELSE p.position_group
                     END
                 AND w.archetype_code = substr(a.matched_archetype, 1,
                       instr(a.matched_archetype || ' ', ' ') - 1)
                WHERE a.season_id = 1
                  AND a.matched_archetype IS NOT NULL
                  AND p.is_active = 1
                ORDER BY a.apex_composite DESC
                LIMIT 20;
                """
            ).fetchall()

            scored_with_weight = sum(1 for r in sample if r["weight"] is not None)
            scored_without_weight = sum(1 for r in sample if r["weight"] is None)
            print(
                f"pvc_archetype_weights join (top-20 scored sample): "
                f"matched={scored_with_weight}  unmatched={scored_without_weight}"
            )
            if scored_without_weight > 0:
                for r in sample:
                    if r["weight"] is None:
                        print(
                            f"  no weight: {r['display_name']} "
                            f"{r['position_group']}/{r['archetype_code']}"
                        )
        else:
            print("pvc_archetype_weights: table missing (run build_pvc_archetype_weights.py)")

    # -----------------------------------------------------------------------
    # Non-2026 universe boundary check (added S110)
    # Rule 1: no is_active=0 + is_calibration_artifact=0 prospect may have
    #         a season_id=1 apex_scores row. These are garbage or stale
    #         wrong-pid rows that must be purged.
    # Rule 2: no prospect in the known NON_2026_PROSPECT_PIDS list may have
    #         any season_id=1 apex_scores row, calibration or otherwise.
    # -----------------------------------------------------------------------
    NON_2026_PIDS = (
        455, 230, 304, 1050, 313,           # non-2026 draftees (Group B)
        813, 885, 838, 1717, 1254, 1591,    # stale wrong-pid rows (Group A)
        1405, 916, 1736, 450, 842,
        3567, 3570, 3694, 239,              # S ghost pids (cleaned S110)
    )

    with connect() as conn:
        conn.row_factory = __import__("sqlite3").Row

        # Rule 1
        ghost_rows = conn.execute("""
            SELECT p.prospect_id, p.display_name, COUNT(*) AS cnt
            FROM apex_scores s
            JOIN prospects p ON p.prospect_id = s.prospect_id
            WHERE s.season_id = 1
              AND p.is_active = 0
              AND s.is_calibration_artifact = 0
            GROUP BY p.prospect_id
            ORDER BY p.prospect_id
        """).fetchall()

        if ghost_rows:
            names = ", ".join(
                f"pid={r['prospect_id']} {r['display_name']} ({r['cnt']} rows)"
                for r in ghost_rows
            )
            raise SystemExit(
                f"FAIL [non-2026 boundary]: {len(ghost_rows)} inactive non-calibration "
                f"prospect(s) have season_id=1 apex_scores: {names}. "
                f"Run: python -m scripts.purge_non2026_apex_scores --apply 1"
            )

        # Rule 2
        placeholders = ",".join("?" * len(NON_2026_PIDS))
        blocked_rows = conn.execute(
            f"""
            SELECT p.prospect_id, p.display_name, COUNT(*) AS cnt
            FROM apex_scores s
            JOIN prospects p ON p.prospect_id = s.prospect_id
            WHERE s.season_id = 1
              AND s.prospect_id IN ({placeholders})
            GROUP BY p.prospect_id
            """,
            NON_2026_PIDS,
        ).fetchall()

        if blocked_rows:
            names = ", ".join(
                f"pid={r['prospect_id']} {r['display_name']} ({r['cnt']} rows)"
                for r in blocked_rows
            )
            raise SystemExit(
                f"FAIL [non-2026 boundary]: {len(blocked_rows)} blocked prospect(s) "
                f"have season_id=1 apex_scores: {names}. "
                f"Run: python -m scripts.purge_non2026_apex_scores --apply 1"
            )

        print(
            f"non-2026 boundary: OK "
            f"(0 inactive-non-cal violations, 0 blocked-pid violations)"
        )

    # -----------------------------------------------------------------------
    # Identity-hygiene check (added S110, hardened S110 global pass)
    # FAIL if any (display_name, position_group) pair has more than one
    # active prospect_id. One active pid per player per position is the
    # hard invariant enforced by global_ghost_pid_cleanup.py.
    # -----------------------------------------------------------------------
    with connect() as conn:
        conn.row_factory = __import__("sqlite3").Row

        ghost_violations = conn.execute("""
            SELECT display_name, position_group, COUNT(*) AS n_pids
            FROM prospects
            WHERE is_active = 1
            GROUP BY LOWER(display_name), position_group
            HAVING COUNT(*) > 1
            ORDER BY n_pids DESC, display_name, position_group
        """).fetchall()

        if ghost_violations:
            detail = ", ".join(
                f"{r['display_name']}/{r['position_group']} ({r['n_pids']} pids)"
                for r in ghost_violations
            )
            raise SystemExit(
                f"FAIL [identity-hygiene]: {len(ghost_violations)} (display_name, position_group) "
                f"pair(s) have multiple active pids: {detail}. "
                f"Run: python -m scripts.global_ghost_pid_cleanup --apply 1"
            )

        print(f"identity-hygiene: OK (0 (display_name, position_group) pairs with multiple active pids)")

        # Same player, different position labels (S125): name_key clusters with >1 active pid.
        # WARN only — unresolved clusters need analyst review, and must not block session close.
        nk_dupes = conn.execute("""
            SELECT name_key, GROUP_CONCAT(prospect_id || ':' || COALESCE(position_group, '?'), ' ') AS pids
            FROM prospects
            WHERE is_active = 1 AND season_id = 1 AND name_key IS NOT NULL
            GROUP BY name_key
            HAVING COUNT(*) > 1
            ORDER BY name_key
        """).fetchall()
        if nk_dupes:
            print(
                f"WARN [identity-name_key]: {len(nk_dupes)} player(s) have more than one active pid "
                f"across positions: " + "; ".join(f"{r['name_key']}=({r['pids']})" for r in nk_dupes[:10])
                + (" ..." if len(nk_dupes) > 10 else "")
                + ". Review: python -m scripts.merge_active_duplicate_pids_2026 --apply 0"
            )
        else:
            print("identity-name_key: OK (0 players with multiple active pids)")

    # -----------------------------------------------------------------------
    # Pre-draft baseline (MS-1, Session 125, migration 0062)
    # Not frozen yet -> informational. Frozen -> every draft_results pick must
    # join to a pre-R1 v2.3 score and consensus row, counts must match meta.
    # -----------------------------------------------------------------------
    with connect() as conn:
        conn.row_factory = __import__("sqlite3").Row
        has_meta = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='predraft_baseline_meta_2026'"
        ).fetchone()
        frozen = has_meta and conn.execute(
            "SELECT 1 FROM predraft_baseline_meta_2026 WHERE season_id=1").fetchone()
        if not frozen:
            print("predraft baseline: NOT FROZEN "
                  "(run: python -m scripts.freeze_predraft_baseline_2026 --apply 1)")
        else:
            from scripts.freeze_predraft_baseline_2026 import verify as _verify_baseline
            fails = _verify_baseline(conn)
            if fails:
                raise SystemExit(f"FAIL [predraft-baseline]: {'; '.join(fails)}")
            from scripts.freeze_predraft_baseline_2026 import apex_coverage as _apex_coverage
            scored, n = _apex_coverage(conn)
            print(f"predraft baseline: OK ({n}/{n} picks joined to pre-R1 consensus; "
                  f"{scored}/{n} have a pre-R1 APEX score)")

        # MS-3: apex_v2.4 provenance (migration 0063). SQL only; the full
        # replay check is: python -m scripts.run_apex_scoring_v24_2026 --verify
        has_calls = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='apex_llm_calls'").fetchone()
        if not has_calls:
            print("apex v2.4: migration 0063 not applied")
        else:
            v24 = conn.execute(
                """
                SELECT COUNT(*),
                       SUM(a.llm_call_id IS NULL OR a.weights_version IS NULL
                           OR a.scorer_version IS NULL),
                       SUM(a.apex_composite > 100),
                       SUM(a.llm_call_id IS NOT NULL AND c.call_id IS NULL)
                FROM apex_scores a
                LEFT JOIN apex_llm_calls c ON c.call_id = a.llm_call_id
                WHERE a.season_id = 1 AND a.model_version = 'apex_v2.4'
                """).fetchone()
            n24, no_prov, over100, orphan = (v or 0 for v in v24)
            if no_prov or over100 or orphan:
                raise SystemExit(
                    f"FAIL [apex-v2.4]: {no_prov} rows without provenance, "
                    f"{over100} composites > 100, {orphan} orphan llm_call_ids")
            n_calls = conn.execute("SELECT COUNT(*) FROM apex_llm_calls").fetchone()[0]
            print(f"apex v2.4: OK ({n24} rows, {n_calls} recorded calls, all with provenance)")

    print("OK: doctor checks passed")


if __name__ == "__main__":
    main()