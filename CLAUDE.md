# CLAUDE.md — DraftOS Persistent Instructions
project_handle: claude_md_draftos_persistent_instructions

APEX OS is a deterministic draft operating system that turns 16 ranking sources, measurables, and film context into one board you can defend after the draft, not just before it. It is season-scoped (2026, `season_id=1`), migration-safe, and designed for full auditability: every source, score, tag, and override is versioned and traceable. The engine builds a weighted consensus spine, runs deterministic APEX scoring against archetype and measurables libraries, and then layers divergence, tags, and decision cards on top. Public entry points are `https://apexsignal.app` for the marketing front door and `https://apexsignal.streamlit.app/` for the live app runtime.

---

This file is the authoritative instruction set for all Claude Code sessions on this project.
Read this file completely before writing any code, running any scripts, or making any architectural decisions.

---

## What This System Is

DraftOS is a deterministic, local-first NFL Draft analytics engine.
Current scope: 2026 NFL Draft (season_id=1, draft_year=2026).
Python package: `draftos` | Python requirement: >=3.12 | Version: 0.1.0
Canonical DB: `C:\DraftOS\data\edge\draftos.sqlite`
Repo: `C:\DraftOS` (Git-tracked, branch: main)
Dev environment: Windows, Claude Code CLI in terminal

This is a long-lived production system. Every decision must prioritize determinism, auditability, and continuity over speed or convenience.

---

## Core Design Principles (Non-Negotiable)

These rules govern every decision. Any suggestion that violates them must be rejected.

- **DETERMINISTIC ONLY** — Same input always produces same output. No probabilistic scoring without explicit versioning.
- **ADDITIVE MIGRATIONS ONLY** — Never destructive schema changes. Never modify historical data. Always backup before write operations.
- **SEASON SCOPED** — All queries must be season-aware (season_id=1 for 2026). No cross-season contamination.
- **ACTIVE SOURCES ONLY** — All ranking math must respect `sources.is_active=1`. Use `source_canonical_map` to resolve duplicates. Never count all is_active rows as distinct sources.
- **IDEMPOTENT SCRIPTS** — Running any script twice must not duplicate data. Upserts only. All scripts use `--apply 0` (dry run) and `--apply 1` (write).
- **FULL FILE REPLACEMENTS** — No partial edits. Always provide complete file content when modifying scripts. Never provide diffs only.
- **ENGINE FIRST** — No UI logic inside engine scripts. Model outputs are a contract layer. Streamlit app is a stub — do not build into engine.
- **BACKUP BEFORE WRITE** — Every DB-write operation backs up the database first.
- **MECHANISM OVER OPTICS** — APEX archetypes describe how players win, not what they look like.
- **BUST VALIDATION REQUIRED** — Every positional library includes hit AND bust cases with FM mechanism.
- **OVERRIDES ARE VISIBLE** — Every analyst override logged with rationale. No silent adjustments.

---

## Pipeline Architecture (Non-Negotiable)

```
RAW CSVs          (data/imports/rankings/raw/{season}/)
-> STAGING        stage_rankings_csv.py -> data/imports/rankings/staged/{season}/
-> INGEST         ingest_rankings_staged.py -> sources, source_players, source_rankings
-> BOOTSTRAP      bootstrap_prospects_from_sources_2026.py -> prospects, source_player_map
-> UNIVERSE APPLY apply_prospect_universe_2026.py -> enforces is_active filter
-> CANONICALIZATION patch_source/school/prospect_canonicalization_2026.py -> canonical maps
-> CONSENSUS      build_consensus_2026.py -> prospect_consensus_rankings
-> MODEL OUTPUTS  build_model_outputs_v1_default_2026.py -> prospect_model_outputs
-> SNAPSHOTS      snapshot_board.py + compute_snapshot_*.py -> prospect_board_snapshot_*
-> EXPORTS        export_*.py -> exports/
-> PACKET         build_snapshot_packet.py + verify + publish -> exports/packets/
-> TAG TRIGGERS   run_tag_triggers_2026.py -> prospect_tag_recommendations (Step 19)
```

Each layer has exactly one responsibility. No layer may recompute logic that belongs to another layer.

Weekly orchestrator: `run_weekly_update.py` (19 steps). Universe apply runs as Step 3b — after bootstrap, before source canonicalization. Step 19 evaluates tag_trigger_rules.

---

## Prospect Universe — CRITICAL

**The universe CSV holds 861 prospects** (`data/universe/prospect_universe_2026.csv`, built from RAS ∪ jfosterfilm_2026).
**The active board is 853 prospects** (`prospects.is_active=1, season_id=1`): 891 after the April 2026 ghost-PID
remediation (commit 5ba5494), then 38 duplicate PIDs deactivated Session 125 by
`scripts/merge_active_duplicate_pids_2026.py` (see Identity). Cite 853 as the active board and 861 as the universe
CSV, never the raw table. The universe-CSV gap is not reconciled.

The `prospects` table has 4,571 rows; everything with `is_active=0` is soft-deprecated garbage/ghost history
retained for audit only. These rows NEVER appear in any active query. All downstream pipeline layers enforce `is_active=1`.

**Never cite the raw `prospects` table row count as the prospect universe. That number is misleading.**

The 2026 draft is complete. `draft_results` holds 252 of 257 picks (R1–R2 from migration 0061; R3–R7 seeded
Session 126 by `scripts/seed_draft_results_r3_r7_2026.py`; 5 picks have no prospect row).

---

## Current System State (Post-Session 127 v2.4 full board + migration 0064, synced to DB 2026-12-18)

Authority note: these numbers were read from the committed DB on `main` (c7d4770). If they disagree with the DB
you are looking at, the DB wins (see Snapshot Authority Hierarchy) — update this section.

### Database
- Size: ~39MB (40,402,944 bytes). 67 tables.
- Migrations applied: 66 rows in `meta_migrations`, numbered 0001–0064. Prefixes 0002–0005, 0008, 0009, 0049 and
  0062 are each used by more than one migration (`0062_consensus_benchmarks`, `0062_predraft_baseline_2026`).
  `0063_apex_v24_reproducibility` adds `pvc_position_versions`, `apex_prompt_texts`, `apex_llm_calls` (write-once)
  and provenance columns on `apex_scores`. `0064_apex_v24_borderline_capital` adds `apex_scores.tier_borderline` and
  `analyst_capital` (v2.4 rows only). **Next migration: 0065.** Two sessions have written to this repo concurrently — pull before adding one.
- **Post-draft audit baseline = `0062_predraft_baseline_2026` (authoritative).** Write-once tables
  `predraft_baseline_meta_2026`, `apex_predraft_2026` (358 rows, all model versions) and `consensus_predraft_2026`
  (997 rows), copied from the DB at commit 9d699b7 (blob hash pinned), every row before Round 1 started
  (2026-04-24T00:00Z). Ghost rows map to today's active PID. `v_draft_audit_2026` joins all 63 picks to their pre-R1
  v2.3 score + consensus rank. Frozen by `scripts/freeze_predraft_baseline_2026.py`; graded read-only by
  `scripts/grade_draft_vs_baseline_2026.py`; doctor fails if any pick loses its join.
- `0062_consensus_benchmarks` / `prospect_consensus_benchmarks` (`pre_draft_2026`, 1,041 rows) is **NOT a pre-draft
  board**: it froze the consensus built 2026-04-24T14:07Z, ~14h after Round 1 began, and is the only build with
  consensus_master_2026 (ingested 04-24T08:07Z, ranking_date 04-23). It equals `draft_results.consensus_rank_at_draft`
  on 63/63 picks, so it is the record of what the board said at R2, not before R1. Keep it (write-once, additive);
  use it only as a with-anchor comparison. Spearman vs actual pick: pre-R1 0.732, this build 0.676.
- Doctor: PASSED (post-Session 125)
- Git: branch=main

### Measurables Pipeline
- `prospect_measurables`: 1,412 rows from two sources:
  - `jfosterfilm_2026`: 716 rows (Session 69, Migration 0048). OVR, POS, CON, AGE, HEIGHT, WEIGHT, ARM, WING,
    HAND, 10Y, 40Y, SHUTTLE, 3Cone, VRT, BRD, PROD, ATH, SIZE, SPEED, ACC, AGI. CON = reference/prompt only,
    never a consensus weight. Ingest: scripts/ingest_jfosterfilm_measurables_2026.py.
  - `bigboard_2026`: 696 rows (Session 118, `0049_bigboard_measurables`). Timed testing + percentiles.
    **KNOWN BUG: `height_in` is stored in scout notation (6003 = 6'0 3/8"), not inches.** Always filter by source
    when reading height. Fix requires an additive migration.
- `ras`: 929 rows.
- APEX scoring prompt: `_get_measurables_context()` injected after the RAS block. No-op if no row exists.

### Sources

**NGS RULE: Model-output/algorithmic composite scores (ngs_2026) stored with `is_active=0`. A model score is not a scout ranking. Deactivate at ingest time.**

**18 active sources** (`sources.is_active=1`). Weights live in `SOURCE_WEIGHTS` in `scripts/build_consensus_2026.py`
(unlisted sources fall back to `DEFAULT_WEIGHT = 1.0`).

| Tier | Sources | Weight |
|------|---------|--------|
| Anchor | consensus_master_2026 (source_id=35, Session 77, `consensusdatabase_4-23-26.csv`, 741 prospects) | 10.0x |
| T1 | pff_2026, thedraftnetwork_2026, theringer_2026 | 1.3x |
| T2 | nfldraftbuzz_2026_v2, cbssports_2026, espn_2026, nytimes_2026, pfsn_2026, jfosterfilm_2026, nflcom_2026, combine_ranks_2026, bleacherreport_2026, fantasypros_2026 | 1.0x |
| T3 | bnbfootball_2026, tankathon_2026, drafttek_2026, perplexity_agg_2026 (source_id=34, AI aggregation, 5 prospects; weighted 0.7 since Session 125) | 0.7x |
| Inactive (model) | ngs_2026 (source_id=29) | — |
| Inactive (decommissioned) | combine_2026 (source_id=31) → canonical combine_ranks_2026 | — |

- **consensus_master_2026 dominates the weighted base.** `CONSENSUS_MASTER_FLOOR = sqrt(10/18) ≈ 0.745` coverage
  floor when it covers a prospect; `CONSENSUS_MASTER_SINGLE_SOURCE_SCALAR = 0.80` when it is the only source.
- `source_canonical_map` (5 entries): espn (1)→espn_2026, pff (1)→pff_2026, pfsn-consensus-2026-02-27→pfsn_2026,
  theringer→theringer_2026, combine_2026→combine_ranks_2026.
- SOURCE NAMING RULE: source name must match file and methodology exactly. combine_2026.csv rankings → combine_ranks_2026. nflcom_2026.csv editorial board → nflcom_2026.
- jfosterfilm_2026 (source_id=1): ranking columns (OVR, POS) feed consensus; measurables columns do NOT.
- combine_2026 DECOMMISSIONED Session 69. ingest_combine_2026.py prints a decommission message and exits.

### Consensus
- `prospect_consensus_rankings` (season_id=1): **772 rows, all active prospects** — rebuilt Session 125 after the
  identity merge. Still join `prospects.is_active=1` in queries.
- Top 5: #1 Fernando Mendoza (QB) | #2 Arvell Reese (ILB) | #3 Caleb Downs (S) | #4 Jeremiyah Love (RB) |
  #5 David Bailey (EDGE).
- Coverage: avg 6.81 sources/prospect (5.32 in the 4/24 build); 137 single-source rows (was 177).
  Spearman vs consensus_master_2026 = 0.98 (4/24 build 0.90).
- **Ghost-PID resolution:** `fetch_prospect_ranks` resolves INACTIVE mapped PIDs through `prospect_canonical_map`
  (alias -> canonical) before the active filter; active PIDs are never redirected; one vote per source (best rank).
  `prospect_canonical_map` (season 1): 451 rows — 68 legacy, 344 from `scripts/map_ghost_pids_to_canonical_2026.py`
  (ghost -> single active twin by name_key + school; run_weekly_update.py step 4b) and 39 from the identity merge.
  1,129 ranking rows are credited this way.
- **Identity (Session 125):** `scripts/merge_active_duplicate_pids_2026.py` merges players with >1 ACTIVE PID
  (mostly bogus catch-all "LB" PIDs): canonical = sole v2.3 score > sole draft result > legacy canonical map >
  source-position majority (>=2 rows) > sole consensus_master coverage; alias deactivated + mapped +
  `override_log` `IDENTITY_MERGE`. Never drops a scored/drafted alias. Analyst-run (not in the weekly run);
  doctor WARNs on any name_key with >1 active PID. Measurables on deactivated aliases were not moved.
- **Pre-draft board for the audit** is `apex_predraft_2026` / `consensus_predraft_2026` via `v_draft_audit_2026`,
  never the live table and never `prospect_consensus_benchmarks` (built after R1 began — see Database).
- Build method: full DELETE + INSERT per season on each rebuild. Safe — consensus is derived data.
- Latest board snapshot: snapshot_id=7 (2026-04-21, "Pre-Draft S93 2026"), 989 rows.

### APEX Engine
- Version: `apex_v2.3` (MODEL_VERSION in run_apex_scoring_2026.py) is the live board. Scoring calls `claude-sonnet-4-20250514`.
- `apex_scores` rows: apex_v2.3=277, apex_v2.2=60 (draft-night history), apex_v2.4=268.
- **APEX v2.4** (`scripts/run_apex_scoring_v24_2026.py`, migration 0063): record-and-replay (a re-run with identical
  inputs replays the stored response, no API call); composite = raw × frozen position PVC from
  `pvc_position_versions` (`pvc_pos_v2.4`, no archetype weights). **Full board: 268 rows** (Session 127, Message
  Batch via `--submit-batch` / `--collect-batch`, needs `--fallbacks 0`). All post-draft: never use v2.4 rows for
  the 2026 audit. NOT the live board yet — divergence, team fit and the audit read v2.3.
  v2.4 tiers: ELITE 2 | DAY1 27 | DAY2 129 | DAY3 105 | UDFA-P 5. Capital = `derive_capital_range(composite)`;
  the analyst pre-draft `capital_range` is kept in `analyst_capital`. `tier_borderline` flags composites within
  `BORDERLINE_BAND` (2.0) of a cutoff (72 rows). `--rewrite-stored` recomputes those fields with no API call.
  Repeatability (20 identical requests): archetype 90%, primary FM 90%, tier 75% — show `tier_borderline`
  with any v2.4 tier. Pre-batch review: `docs/reviews/apex_premium_misses_2026.md`.
- **Active board: 269 v2.3 scores** (is_active=1, is_calibration_artifact=0), incl. 8 restored Session 124
  (scripts/restore_lost_apex_scores_2026.py, logged in override_log as RESTORE).
- **Canonical tier labels: ELITE (≥85), DAY1 (≥70), DAY2 (≥55), DAY3 (≥40), UDFA-P (≥28), UDFA (<28)** — `TIER_THRESHOLDS` in `draftos/apex/engine.py`.
- Tier dist (269, after the PVC ceiling): ELITE=2 (Styles 90.1, Mendoza 87.2), DAY1=33, DAY2=93, DAY3=90, UDFA-P=47, UDFA=4.
- Position mix (269): WR 40, EDGE 32, CB 31, IDL 27, OT 25, OG 24, ILB 23, S 19, RB 19, TE 18, QB 11.
- PVC (`PVC_TABLE`): QB/CB/EDGE=1.00 | WR/OT/S/IDL/DT=0.90 | ILB/OLB/LB=0.85 | OG/TE/C/OL=0.80 | RB=0.70.
  Archetype-level overrides: `pvc_archetype_weights` (trusted=1 rows) via `get_archetype_pvc()`.
  **Effective PVC is capped: `PVC_CEILING = 1.0` in engine.py** — `get_archetype_pvc` returns
  min(position × archetype weight, 1.0), so no composite exceeds its raw score. Session 126 applied it to 31 stored
  v2.3 rows (`scripts/apply_pvc_ceiling_2026.py`, override_log `PVC_CEILING`); max v2.3 composite 113.4 → 90.1.
  `build_pvc_archetype_weights.py` Pass D codifies the CB/EDGE weight cap so a rebuild reproduces the live table.
  The pre-R1 baseline keeps the old weights (composites up to 115.0) — it is a historical record.
- Capital range: `derive_capital_range(apex_composite)` in engine.py (single source of truth since Session 124).
  ≥85 R1 1-10 | ≥80 R1 11-32 | ≥74 R2 Top | ≥68 R2 Mid–R3 Top | ≥62 R3 | ≥56 R4 | ≥50 R5–R6 | else R7–UDFA.
  ARCHETYPE_OVERRIDES `override_capital` takes priority.
- Divergence: rank-relative (`consensus_rank` vs `apex_ovr_rank`). Recomputed Session 126 after the PVC ceiling.
  Dist (269 active): ALIGNED=19, APEX_HIGH=123, APEX_LOW=52, APEX_LOW_PVC_STRUCTURAL=75
  (S124 was 20/201/21/27 — ~86 old APEX_HIGH flags were consensus undercounting from ghost-split rankings).
  Rank deltas inflate below ~rank 250 (small score gaps = large rank gaps).
  26 v2.3 rows on inactive prospects were not recomputed; 11 carry the legacy label `APEX LOW` (space).
- `--batch divergence` makes no API calls but `run_apex_scoring_2026.py` imports `anthropic` at load —
  the SDK must be installed.
- `--force` re-scores replace rows only after a validated new score (Session 124 fix; not yet exercised live).
- **CRITICAL OVERRIDE NOTE**: TOP50_POSITION_OVERRIDES and ARCHETYPE_OVERRIDES in run_apex_scoring_2026.py use prospect_ids. If DB is ever rebuilt, re-verify ALL prospect_ids in both dicts before running any batch scoring.
- Calibration artifacts with flagged apex rows: 8 PIDs — 504 (Chris Paul), 880 (Tate Ratledge), 1278 (Nick Emmanwori),
  1371 (Armand Membou), 1391 (Jared Wilson), 1729 (Donovan Ezeiruaku), 1925 (Carson Schwesinger), 3011 (Treydan Stukes).
  PIDs 230, 304, 313, 455, 1050 are inactive with no apex rows. Do NOT re-score calibration artifacts.

### Team Fit / Draft Outputs
- `team_prospect_fit` (season_id=1): 8,608 rows = 269 prospects × 32 teams. Rebuilt Session 126 (after the PVC ceiling) by
  `scripts/rebuild_team_fit_2026.py` (full DELETE + INSERT; refuses if an active prospect lacks a v2.3 score).
  Evaluator: `draftos/team_fitevaluator.py` (S-4 rules + secondary-need credit added Session 124).
- `draft_results`: 252 rows (R1 32, R2 32, R3 36, R4 40, R5 41, R6 34, R7 37). At-draft columns are NULL for R3–R7 by
  design; the R1–R2 `apex_score_at_draft` values are mostly post-R1 rescores (Spearman 0.288) — grade from
  `v_draft_audit_2026` only. Doctor: 252/252 joined to pre-R1 consensus, 204/252 have a pre-R1 APEX score.
- Grade vs pre-R1 baseline (Spearman vs actual pick, 252 picks): consensus 0.707, APEX raw 0.533, composite 0.454.
- `historical_comps`: 358 rows. `prospect_comps`: 5 rows (expansion still pending).
- `override_log`: 142 rows (IDENTITY_MERGE 39, PVC_CEILING 31, CAPITAL_POLICY_V24 21, RESTORE 18, …).
- Draft Cards: `scripts/export_draft_card_2026.py` (read-only, HTML to data/exports/draft_cards/, gitignored).

### Positional Archetype Libraries — All 13 Complete

| Position | Archetypes | Notes |
|----------|-----------|-------|
| QB | 6 (QB-1 through QB-6) | SAA mandatory. C2 base weight 11%. |
| EDGE | 5 | PAA. Ezeiruaku 2026 calibration. |
| CB | 5 | PAA. Hunter two-way origin case. |
| ILB | 5 | v2.2 weights. Schwesinger origin. |
| OLB | 5 | C. Paul Jr. 2026 calibration. |
| OT | 5 | PAA. Membou 2026 calibration. |
| IDL | 5 | Table A (Disruptor) + Table B (Anchor). |
| S | 5 | v2.2 SOS gate. Emmanwori calibration. |
| OG | 5 | PAA. Ratledge 2026 calibration. |
| C | 6 | PAA. Wilson Rimington validation. |
| TE | 5 | PAA. Helm 2026 calibration. |
| RB | 5 | PVC 0.70. Carry Accumulation Clock. |
| WR | 5 | PAA. Hunter two-way validation. |

---

## Tag System

- Schema: tag_definitions (29), tag_trigger_rules (14), prospect_tag_recommendations, prospect_tags, prospect_tag_history
- Step 19 in pipeline: `run_tag_triggers_2026.py` evaluates rules → writes recommendations
- Acceptance workflow: `accept_tag_recs_2026.py` (--list / --accept / --dismiss / --accept-all)
- Triage helper: `triage_pending_tags_2026.py` for batch review
- PREMIUM_POSITIONS = {QB, CB, EDGE, OT, S} for divergence rules only
- `prospect_tag_recommendations` has NO season_id column — do not filter by it
- `tag_trigger_rules` use `=` operator (not `==`) for equality; eval_condition handles both
- Current rec status: accepted=509, dismissed=36, pending=0

---

## Snapshot Authority Hierarchy

When state is in conflict, resolve by this priority order (highest to lowest):

1. Database state
2. Migration history (meta_migrations)
3. Git commit state
4. STATE_SNAPSHOT.md
5. Conversation history

Conversation is last and lowest authority. Never infer system state from chat history.

---

## Known Data Quirks

- **Travis Hunter school=Unknown** — Not in universe CSV. Known, non-blocking.
- **Tate Ratledge position_group=TE** — Should be OG per CALIBRATION_OVERRIDES. Pre-existing issue. Non-blocking.
- **APEX tier label migration** — Old labels (APEX/SOLID/DEVELOPMENTAL) replaced by DAY1/DAY2/DAY3 in Session 14. All rows standardized. Board display script (`app/app.py`) already has all 6 tier labels — no fix needed.
- **Jalon Kilgore (pid=309)** — Re-scored Session 18 from CB-3 ELITE 90.0 to S-3 Multiplier Safety DAY2. ARCHETYPE_OVERRIDES entry at pid=309. Combine gate cleared Session 64 (forty=4.40s, shuttle S-tier). Score: 64.1 DAY2, APEX_HIGH +23.
- **Calibration batch GEN traits** — 12 calibration prospects (is_calibration_artifact=1) still have generic trait vectors. Calibration-only — do not re-score for 2026 board signal.
- **Stale override IDs** — If DB is ever rebuilt, re-verify all prospect_ids in TOP50_POSITION_OVERRIDES and ARCHETYPE_OVERRIDES before running batch scoring.
- **RAS join workaround** — `get_big_board()` uses `AND r.ras_total IS NOT NULL` instead of season_id filter. Two-generation RAS data artifact. Revert to season_id join after RAS re-ingest post pro days.
- **jfosterfilm encoding** — `jfosterfilm_2026.csv` is latin-1 encoded. Stage script handles this.
- **jfosterfilm ranked vs unranked** — 293 ranked rows (rank=1..293) + 442 unranked. Ingest ingests ranked only. 322 unranked/RAS-only players inserted directly into prospects during rebuild.
- **TANKATHON + THERINGER** — Raw CSVs use combined Position,School column. `stage_rankings_csv.py` handles with column detection. Do NOT break this logic.
- **Gunnar Helm (pid=842)** — 2025 draftee, ghost row from spamml. `apex_scores` row force-deleted Session 6. Do NOT re-score. Cross-season contamination.
- **CALIBRATION_OVERRIDES position overrides** — Schwesinger=ILB, Membou=OT, Ratledge=OG, Emmanwori=S, Williams=IDL, Paul/Wilson=C
- **D'Angelo Ponds (pid=3236)** — No consensus ranking row; divergence batch skips him. Non-blocking.
- **LB ghost PID splits** — Root cause: early ingests labeled EDGE/QB players as LB → bootstrap LB PID → later correct-position PIDs. 6 cases consolidated Session 62 via consolidate_lb_ghost_pids_s62.py. If new coverage anomalies appear, check for ghost PID splits before acting on divergence signals.
- **bigboard_2026 height_in** — stored as scout notation (6003), not inches. See Measurables Pipeline.
- **perplexity_agg_2026** — 5 prospects (ranks 1-5), so `1 - rank/max_rank` scores its #5 (Caleb Downs) as 0.
  Weighted 0.7 in code (Session 125); a rebuild with 0.7 changes zero ranks vs 1.0 (scores only).
- **Ghost-split pre-draft board (Session 125 finding)** — ghost cleanups deactivated PIDs without re-pointing
  `source_player_map`, so rankings on ghosts were dropped. Fixed via `prospect_canonical_map` + consensus resolution
  (see Consensus). Both frozen boards still reflect the split (e.g. Cade Klubnik #440 on 3 sources in the 4/24
  build; #136 on 12 after the fix): they record what the board said, not a clean consensus. Factor that into grading.
  Rebuilding consensus is safe again; rerun `--batch divergence` after any rebuild.
- **Duplicates left for analyst review** — DJ Williams (523 LB / 4518 QB; sources say RB), Jordan Hall
  (1037 OL / 2287 LB; sources say DL), Noah Avinger (2494 CB / 3946 S; one source row). Doctor WARNs on these.
  The Session 125 skips (J'Onre Reed, Jack Strand, Barion Brown) are resolved.
- **Lost-score incident (Session 124)** — commit 5ba5494's forced re-score dropped 8 active prospects' v2.3 rows;
  restored from commit 4365c83. The DB is git-tracked: `git show <commit>:data/edge/draftos.sqlite` recovers history.
- **Unsourced APEX narrative details** — Bailey v2.3 (apex_id 793) "Red River Showdown"; Stroman v2.3 2024 Clemson game.
  Treat strengths/red_flags/signature_play text as unverified until checked; the Draft Card exporter suppresses known bad plays.
- **The `APEX` board column showing `<NA>`** — This is `apex_rank` (analyst-assigned rank from `prospect_tags`), not the tier label. Expected when no analyst rank is set.

---

## APEX Engine Run Notes

```powershell
# Set API key
$env:ANTHROPIC_API_KEY = "sk-ant-..."

# Re-score top-50 (always use --force to overwrite)
python -m scripts.run_apex_scoring_2026 --batch top50 --force --apply 0   # dry run
python -m scripts.run_apex_scoring_2026 --batch top50 --force --apply 1   # execute

# Re-score calibration batch
python -m scripts.run_apex_scoring_2026 --batch calibration --force --apply 1

# Recompute divergence only (no API calls)
python -m scripts.run_apex_scoring_2026 --batch divergence --apply 1

# ALWAYS export after any re-score
sqlite3 .\data\edge\draftos.sqlite ".mode json" ".output data/apex_top50_rescored_sessionN.json" "SELECT * FROM apex_scores;"
```

APEX LOW on non-premium positions (ILB, OLB, OG, C, TE, RB) is structural PVC behavior, not actionable. Monitor APEX_HIGH on premium positions (QB, CB, EDGE, OT, S) only.

---

## Current Priorities (Ordered)

Source of truth for the next milestone is STATE_SNAPSHOT.md `## Next Milestone`. As of Session 127:

1. **Session 128: Draft Mode hide_drafted** — exclude drafted prospects from Best Available automatically. No DB changes.
2. **Post-draft audit framework** — APEX Framework Section 9. Grade against `v_draft_audit_2026`
   (`scripts/grade_draft_vs_baseline_2026.py`). draft_results covers 252/257 picks. Review premium-position misses
   (Ty Simpson, Brandon Cisse, Colton Hood, Zion Young) reviewed in `docs/reviews/apex_premium_misses_2026.md`;
   Heidenreich now scored as RB. Next: decide the v2.4 cutover (divergence, team fit, Draft Cards on v2.4).
3. **Narrative integrity** — review APEX strengths/red_flags/signature_play for unverifiable facts before distributing Draft Cards.
4. **bigboard_2026 height_in migration** (0065) — additive fix for scout-notation heights.
5. **prospect_comps expansion** — 5 rows today; seed from historical_comps (358) by mechanism.
6. **Wire new layers into run_weekly_update.py** — team-fit rebuild, Draft Card export (production-ready definition).

---

## Session Start Protocol (Required Every Session)

1. Read this file (CLAUDE.md) completely
2. Read STATE_SNAPSHOT.md
3. Run `python scripts/doctor.py` and review output
4. Confirm the Next Milestone before writing any code

If STATE_SNAPSHOT.md is missing or doctor fails — pause and resolve before proceeding.

---

## Session End Protocol (Required)

`scripts/end_session.py` requires a CLEAN working tree and commits + pushes STATE_SNAPSHOT.md and BOOTSTRAP_PACKET.txt itself.

1. Write the session block in STATE_SNAPSHOT.md: `## Last Completed Milestone` (starts "Session N close") and `## Next Milestone`.
2. Set `CURRENT_SESSION = N` at the top of `scripts/end_session.py` (the stale-snapshot guard compares against it).
3. Commit ALL session work, including `data/edge/draftos.sqlite` if it changed. Stage files explicitly; do not
   `git add .` over unrelated WIP.
4. Run `python scripts/end_session.py`. It runs migrate + doctor + doctor_snapshot, validates the snapshot,
   writes BOOTSTRAP_PACKET.txt (goal = first `## Next Milestone` heading), then commits and pushes.
5. Copy BOOTSTRAP_PACKET.txt for the next session handoff. No session may end without a clean snapshot.

---

## Files Updated Every Session (Mandatory)

| File | Who Updates | How |
|------|-------------|-----|
| STATE_SNAPSHOT.md | You (manually) | Write milestone block, layer status, next target BEFORE committing |
| BOOTSTRAP_PACKET.txt | end_session.py | Auto-generated and committed by end_session.py. Copy contents for next session handoff |
| CLAUDE.md | You (every ~5 sessions) | Sync source list, migration count, priorities with STATE_SNAPSHOT.md |

STATE_SNAPSHOT.md must be updated BEFORE running end_session.py. end_session.py does NOT write
milestone detail (it only refreshes the timestamp) — only you can write the narrative of what changed in the session.

---

## Trigger Phrases

- `"Initiate DraftOS Session Close."` → Stop all feature work. Walk through end-of-session steps exactly. Do not continue development.
- `"DRAFTOS CONTINUATION"` → Treat pasted artifacts as authoritative. Reconstruct state from artifacts only. Confirm Next Milestone before any code.

---

## Output Standards for All Changes

Every modification or addition must include:
- Full migration SQL file (if schema changes)
- Full script file — no partials
- Full updated script (if modifying existing)
- Explicit run order
- Verification command
- Dry-run first (`--apply 0`), then apply (`--apply 1`)

No summaries. No partial edits. No placeholders. No "you can add this yourself."

---

## Definition of Production Ready

A feature is production-ready only when ALL of the following are true:
- Idempotent (safe to re-run without data drift)
- Respects `is_active=1` AND `source_canonical_map` deduplication logic
- Writes through the correct pipeline layer
- Passes all doctor checks
- Survives re-run without data drift
- Integrated into `run_weekly_update.py`

---

## What Claude Must Never Do

- Modify historical data or snapshot rows after write
- Run destructive schema changes without a backup step
- Skip idempotency checks
- Write cross-season queries
- Include UI logic in engine scripts
- Provide partial file edits or diffs as the final deliverable
- Treat all `is_active` sources as distinct — always check `source_canonical_map`
- Cite the raw `prospects` table row count as the prospect universe (includes soft-deprecated garbage rows — the universe CSV is 861; the active board is 853)
- Continue development after `"Initiate DraftOS Session Close."` is triggered
- Infer system state from conversation history instead of artifacts
- Score comps by optics instead of mechanism
- Apply generic bust risk ratings without naming the specific FM code
- Make archetype assignments based on size or position instead of winning mechanism

---

## When this session exceeds significant depth (many exchanges, large outputs), flag once: "Session is running long — consider opening a fresh session and pasting the current state summary." Do not flag repeatedly.
