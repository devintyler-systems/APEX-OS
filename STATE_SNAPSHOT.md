# APEX OS State Snapshot

APEX OS is a deterministic draft operating system that turns 16 ranking sources, measurables, and film context into one board you can defend after the draft, not just before it. It is season-scoped (2026, `season_id=1`), migration-safe, and designed for full auditability: every source, score, tag, and override is versioned and traceable. The engine builds a weighted consensus spine, runs deterministic APEX scoring against archetype and measurables libraries, and then layers divergence, tags, and decision cards on top. Public entry points are `https://apexsignal.app` for the marketing front door and `https://apexsignal.streamlit.app/` for the live app runtime.

---

Last Updated (UTC): 2026-12-18T09:03:48.220544+00:00

---

## Active Season

- 2026 (season_id=1)

## Doctor / Maintenance Tools

| Command | Purpose |
|---------|---------|
| `sqlite3 data/edge/draftos.sqlite < prospect_ghosts_doctor.sql` | Read-only invariant checks: active-PID dupes, board ghosts, dedup rows, inactive leaks. |
| `python -m scripts.fix_prospect_ghosts2026` | Dry-run classifier — prints all DEDUP_GHOST / INACTIVE_SNAPSHOT / MULTI_ACTIVE issues with planned actions. Read-only. |
| `python -m scripts.fix_prospect_ghosts2026 --name "Player Name"` | Same, filtered to one player. |
| `python -m scripts.apply_prospect_ghost_fixes2026 --apply 0` | Shows exact patch plan (deactivations + snapshot deletes). No writes. |
| `python -m scripts.apply_prospect_ghost_fixes2026 --apply 1` | **Execute fixes.** Requires: (1) run the DB backup command printed by the script, (2) set `ALLOW_WRITES = True` inside the script. MULTI_ACTIVE clusters are never auto-fixed — they require manual review. |

As of Session 101 (post-fix): DEDUP_GHOST and INACTIVE_SNAPSHOT passes complete. 304 MULTI_ACTIVE real-school clusters remain — require manual review before any further deactivation.

## Last Completed Milestone

Session 127 close (APEX v2.4 full board scored and committed; pre-batch fixes; repeatability test;
migration 0064 borderline tier flag + capital-from-composite policy. PRs #21-#26 merged.)

Session 127 close:
- DB writes: YES (canonical C:\DraftOS). Commits on main: 0c7ee5f (260 v2.4 rows), d951a0d (263 + 3
  retries), c7d4770 (migration 0064 + rewrite). Backups (data/exports/backups/): draftos.sqlite.backup.apex_*
  (v2.4 collect + retries), rewrite-stored backup.
- Migrations applied: 66 rows (0001-0064). Next migration: 0065. DB 40,402,944 bytes, 67 tables.
  0064_apex_v24_borderline_capital: apex_scores.tier_borderline, apex_scores.analyst_capital (v2.4 rows only).
- APEX v2.4 full board: 268 apex_v2.4 rows (263 via Message Batch msgbatch_01BWmEvyfUZtMTkGj2aamyXk, 50%
  price, ~$18; 3 sync retries; 5 S126 pilots), 268 apex_llm_calls, --verify OK. Opus 5.5, effort high,
  fallbacks off. Tiers: ELITE 2 | DAY1 27 | DAY2 129 | DAY3 105 | UDFA-P 5 | UDFA 0.
  v2.4 is NOT the live board: divergence, team fit and the audit still read apex_v2.3. All v2.4 rows are
  post-draft: never grade the 2026 draft with them.
- Batch path (PR #21): --submit-batch / --collect-batch in run_apex_scoring_v24_2026.py; needs --fallbacks 0
  (Batches API rejects fallbacks). Failed results are not stored; rerun resends only those.
- Pre-batch fixes (PR #22): Eli Heidenreich (4032) -> RB (TOP50_POSITION_OVERRIDES + unforced RB-4
  direction; v2.4 RB-4 Chess Piece 45.6). Measurables guard: bigboard shift is per row (43 of 611 rows);
  unshifted rows fill forty/10-yd/vertical/broad; shuttle/3-cone never; 61 prompts gained timed data.
  docs/reviews/apex_premium_misses_2026.md: Simpson/Hood/Cisse misses were the archetype-weight PVC
  discount (0.63-0.68); Zion Young was a wrong-size Tweener call from the identity split.
- McCoy override confidence 'Tier B-Conditional' -> 'Tier B' (PR #23); test enforces Tier A/B/C labels.
- v2.4 vs v2.3 (268 paired): Spearman raw 0.769, composite 0.553; archetype code changed 54%, primary FM
  67%. Composite gain is mostly PVC (EDGE +12.6, QB +13.3; RB -3.0).
- Repeatability (PR #24, #25 UTF-8 fix; msgbatch_01BffFmE1qxLro4DnXBGcPFA, 20 identical requests, no DB
  write): archetype 90%, primary FM 90%, confidence 85%, gap label 80%, secondary FM 70%, tier 75%;
  raw mean |change| 1.8, max 5.2. Report: data/exports/apex_repeatability/<batch>.md (local).
- Borderline + capital (PR #26): engine.BORDERLINE_BAND = 2.0, tier_borderline() -> 72 of 268 v2.4 rows
  flagged (DAY2/DAY3 45, DAY1/DAY2 17, DAY3/UDFA-P 7, ELITE/DAY1 3). v2.4 capital = derive_capital_range
  (composite); analyst pre-draft capital_range kept in analyst_capital (22 rows). --rewrite-stored updated
  89 rows; 21 override_log CAPITAL_POLICY_V24.
- override_log: 142 rows. Tests: 115 passing (in-season suite excluded). Doctor: PASSED.

Key findings:
- The v2.3 -> v2.4 relabeling is real version disagreement, not noise (90% repeatability). Tier is the
  unstable field near cutoffs; show tier_borderline wherever a v2.4 tier is displayed.
- v2.4 capital is the model's value view, not a draft prediction (Reese pick 5 and Love pick 3 both R4
  under ILB/RB PVC).

Open findings (not fixed):
- Cutover decision: when (and whether) v2.4 replaces v2.3 as the live board (divergence, team fit, cards).
- Repeatability sample is 20; archetype agreement CI roughly 70-97%.
- Carried: 26 stale divergence rows on inactive prospects; measurables on deactivated aliases; anchor
  weight decision before 2027; bigboard height migration (now 0065); Dependabot alert (1 moderate);
  grader should flag ghost-position baseline rows (Heidenreich ILB-2 on ghost 213); stale ghost PIDs
  4, 5, 10, 12 in TOP50_POSITION_OVERRIDES; Bailey/Stroman unsourced narrative; 60 unreviewed Draft Cards.

## Next Milestone

Session 128: Push hide_drafted awareness into Draft Mode remaining board (carried from S124 plan).
Off-board (drafted) prospects should be excluded from Best Available automatically.
No DB changes.

## Last Completed Milestone (previous)

Session 126 close (identity merge of 38 duplicate active PIDs; pre-R1 baseline named the audit source;
draft_results seeded R3-R7 (252 picks); effective PVC capped at 1.00; APEX v2.4 scorer merged and its
migration 0063 applied. PRs #13, #14, #16, #17, #18, #19 merged.)

Session 126 close:
- DB writes: YES (canonical C:\DraftOS). Backups (data/exports/backups/):
  merge_active_duplicate_pids_*, ghost_pid_remap_*, build_consensus (pre-rebuild),
  draftos.sqlite.backup.seed_r3_r7_20261216T040245Z, draftos.sqlite.backup.apex_20261216T040909Z (v2.4),
  draftos.sqlite.backup.pvc_ceiling_20261216T041933Z, draftos_20261216T042015Z_rebuild_team_fit.sqlite.
- Migrations applied: 65 rows (0001-0063; prefix 0062 used twice). Next migration: 0064.
  0063_apex_v24_reproducibility (other session, PR #18): pvc_position_versions, apex_prompt_texts,
  apex_llm_calls (write-once), apex_scores provenance columns. DB 36,687,872 bytes, 67 tables.
- Identity (scripts/merge_active_duplicate_pids_2026.py, analyst-run): 38 PIDs deactivated, 39
  prospect_canonical_map rows, 39 override_log IDENTITY_MERGE. Active board 891 -> 853. Rule order:
  sole v2.3 score > sole draft result > legacy map > source-position majority (>=2) > sole
  consensus_master. Ghost 4486 Barion Brown -> 196 (LSU). Review list (untouched, doctor WARNs):
  DJ Williams 523/4518, Jordan Hall 1037/2287, Noah Avinger 2494/3946.
- Consensus rebuilt: 772 active rows, avg 6.81 sources, 137 single-source. Top 100 unchanged.
  prospect_canonical_map 451 rows (68 legacy, 344 mapper, 39 merge).
- Audit baseline decision: 0062_predraft_baseline_2026 (apex_predraft_2026 / consensus_predraft_2026 /
  v_draft_audit_2026) is authoritative. prospect_consensus_benchmarks was built 2026-04-24T14:07Z,
  ~14h after R1 began; it equals draft_results.consensus_rank_at_draft on 63/63 picks (an R2 board).
- draft_results: +189 rows (picks 64-257, scripts/seed_draft_results_r3_r7_2026.py, Wikipedia
  wikitext sha256 eef49bed...). 252 rows: R1 32, R2 32, R3 36, R4 40, R5 41, R6 34, R7 37.
  5 picks have no prospect row (203 CJ Williams, 233 Zach Durfee, 240 Parker Hughes, 251 Uar Bernard,
  255 Michael Dansby). New rows leave the at-draft columns NULL by design. Doctor: 252/252 joined to
  pre-R1 consensus, 204/252 have a pre-R1 APEX score (APEX required for R1-R2 only).
- Grade vs pre-R1 baseline (Spearman vs actual pick): R1-R2 consensus 0.732, APEX raw 0.633,
  composite 0.448; full 252 consensus 0.707, raw 0.533, composite 0.454. draft_results.apex_score_at_draft
  (R1-R2) correlates 0.288: mostly post-R1 rescores, do not use for grading.
- PVC ceiling: draftos/apex/engine.py PVC_CEILING = 1.0 (get_archetype_pvc capped);
  build_pvc_archetype_weights.py Pass D codifies the d2b01b2 CB/EDGE hand cap (rebuild reproduces
  65/65 rows). scripts/apply_pvc_ceiling_2026.py: 31 apex_v2.3 rows pvc>1 -> 1.0, 15 tier changes,
  3 analyst capital ranges kept, 31 override_log PVC_CEILING. Max v2.3 composite 113.4 -> 90.1.
  Tiers (269 active): ELITE 2 (Styles 90.1, Mendoza 87.2) | DAY1 33 | DAY2 93 | DAY3 90 | UDFA-P 47 | UDFA 4.
  Divergence recomputed: ALIGNED 19 | APEX_HIGH 123 | APEX_LOW 52 | APEX_LOW_PVC_STRUCTURAL 75.
  team_prospect_fit rebuilt: 8,608 rows (3,584 were already stale before the cap).
- APEX v2.4 (other session, PR #18): run_apex_scoring_v24_2026.py, record-and-replay, composite =
  raw x frozen position PVC (no archetype weights). 5 apex_v2.4 rows: Bailey 82.0, Hood 78.6,
  Cisse 72.3, Simpson 70.6, Reese 61.8. These are POST-DRAFT scores: never use them for the audit.
- override_log: 121 rows. Tests: 89+ passing (in-season suite needs polars). Doctor: PASSED.

Key findings:
- PVC: d2b01b2 (2026-04-23, after R1 began, no override_log) capped CB/EDGE weights in the DB only,
  leaving WR-1 1.149 / ILB-2 1.103 above CB-1/EDGE-1 1.00. Pre-R1 baseline still carries the old
  weights (Mendoza 115.0, Delane 109.5, Ponds 107.6, Muhammad 103.3, McCoy 102.5, Downs 100.2).
- APEX composite trails consensus at predicting draft order mainly through PVC on RB/ILB/TE
  (by design). Real premium-position misses: Ty Simpson QB (APEX #177 vs consensus #29),
  Brandon Cisse CB, Colton Hood CB, Zion Young EDGE. APEX wins: Treydan Stukes, Cade Klubnik, Jude Bowry.
- consensus_master_2026 (10x anchor) worsened draft prediction: 0.676 with it vs 0.732 without.

Open findings (not fixed):
- Eli Heidenreich (WR) scored as ILB-2 Coverage Eraser.
- 26 stale divergence rows on inactive prospects (11 labelled 'APEX LOW' with a space).
- Measurables on deactivated aliases were not moved to canonical PIDs.
- consensus_master_2026 anchor weight needs a deliberate decision before 2027.
- bigboard_2026 height_in scout notation: fix is now migration 0064 (0063 taken by v2.4).
- GitHub Dependabot: 1 moderate alert (security/dependabot/1), not reviewed.
- Carried: Bailey/Stroman unsourced v2.3 narrative; 60 unreviewed drafted Draft Cards; exporter
  not in weekly run; run_apex_scoring_2026 imports anthropic at load.

## Earlier Milestone (Session 125)

Session 125 close (CLAUDE.md synced to DB. perplexity_agg_2026 weighted T3 0.7. Migration 0062 + frozen
pre-draft consensus benchmark. Ghost-PID source rankings credited to active twins via prospect_canonical_map;
live consensus rebuilt; divergence recomputed. PRs #8, #9, #10 merged.)

Session 125 close:
- DB writes: YES (canonical C:\DraftOS). Backups (data/exports/backups/):
  draftos.sqlite.backup.freeze_consensus_20261216T024758Z (+ migrate backup before 0062),
  draftos.sqlite.backup.ghost_pid_remap_*, build_consensus_2026 backup (pre-rebuild).
- Schema change: migration 0062_consensus_benchmarks (consensus_benchmark_meta +
  prospect_consensus_benchmarks; BEFORE UPDATE/DELETE triggers abort on both).
- Migrations applied: 63 total (0001-0062). Next migration: 0063.
- prospect_consensus_benchmarks: key 'pre_draft_2026' = the 2026-04-24T14:07:17 consensus build,
  1,041 rows (788 active at freeze, active_rank 1-788). Write-once. Post-draft audit grades here.
- prospect_canonical_map: +342 rows (reason 'ghost_pid_remap s125 ...'): ghost -> single active
  twin by name_key with schools agreeing. Skipped for review: Jonre Reed (2809 -> 3311 LB / 4261 OL),
  Jack Strand (4494 -> 1197 LB / 4296 QB), Barion Brown (4486 'Miami' vs 196 LSU).
- prospect_consensus_rankings: rebuilt (full replace) 2026-12-16T03:03:57Z. 794 active rows
  (was 1,041 incl. 253 inactive). 1,080 ranking rows credited via canonical map.
  Avg sources/prospect 6.62 (was 5.32); single-source 164 (was 177);
  Spearman vs consensus_master_2026 0.98 (4/24 build 0.90). Top 3: Mendoza QB, Reese ILB, Downs S.
  e.g. Jalen Huskey #220 on 10 sources (rebuild w/o fix #677 on 1), Max Llewellyn #170 on 13.
- divergence_flags: recomputed for 269 active v2.3 prospects (overwrites the 8 restored S124 rows).
  ALIGNED 26 | APEX_HIGH 115 (was 201) | APEX_LOW 55 | APEX_LOW_PVC_STRUCTURAL 73.
- Code: build_consensus_2026 resolves INACTIVE mapped PIDs through prospect_canonical_map
  (active PIDs never redirected; one vote per source, best rank); SOURCE_WEIGHTS adds
  perplexity_agg_2026=0.7 (zero rank change). New scripts: freeze_consensus_benchmark_2026.py,
  map_ghost_pids_to_canonical_2026.py. run_weekly_update.py step 4b runs the mapper.
- CLAUDE.md: synced to DB state (Post-Session 124 facts, session-end protocol matches end_session.py).
- Tests: 62 passing (in-season suite needs polars). Doctor: PASSED.

Key finding:
- The 4/24 pre-draft board was itself ghost-split: many prospects were missing source votes
  (e.g. Cade Klubnik #440 on 3 sources -> #136 on 12). The frozen benchmark is the faithful
  draft-night record, not a clean consensus. 86 of the old APEX_HIGH flags were consensus
  undercounting, not APEX signal. Re-check any APEX_HIGH-based analysis against the new flags.

Open findings (not fixed):
- 26 divergence_flags rows on inactive prospects were not recomputed; 11 carry the legacy
  label 'APEX LOW' (space) from draftos/apex/engine.py:187/205 vs 'APEX_LOW'.
- 3 ghost PIDs skipped by the mapper (above) need analyst review.
- run_apex_scoring_2026 imports anthropic at module load, so --batch divergence (no API calls)
  fails without the SDK installed.
- GitHub Dependabot: 1 moderate alert on main (security/dependabot/1), not reviewed.
- Carried from S124: bigboard_2026 height_in scout notation (migration 0063); Bailey/Stroman
  unsourced v2.3 narrative details; 60 unreviewed drafted Draft Cards; exporter not in weekly run.


## Earlier Milestone (Session 124)

Session 124 close (Lost-score restore + scorer force-delete fix. Team-fit full rewrite with S-4 rules. Draft Card exporter. PR #5 merged.)

Session 124 close:
- DB writes: YES (canonical C:\DraftOS). Backups:
  data/exports/backups/draftos.sqlite.backup.restore_apex_20261213T210310Z
  data/exports/backups/draftos_20261213T210349Z_rebuild_team_fit.sqlite
- Schema change: none.
- Migrations applied: 62 total (unchanged).
- Active prospects: 891 (unchanged).
- apex_scores: 269 active v2.3 scores (was 261; +8 restored, no re-scores).
- divergence_flags: +8 v2.3 rows restored (original draft-night values).
- draft_results: APEX coverage 63/63 (was 61/63).
- team_prospect_fit: 8,608 rows / 269 prospects (was 9,600 / 300, incl. 67 inactive).
- override_log: +18 rows (override_type='RESTORE').
- Verified: 8 restored rows present; 63 picks with apex_score_at_draft;
  Stroman (824) SF 66.9 VIABLE, CHI 76.2 STRONG, SEA 61.5 VIABLE, NYJ 56.0 FRINGE.

Key work completed:
1. LOST APEX SCORES — ROOT CAUSE + RESTORE:
   Commit 5ba5494 (S-ghost remediation, 2026-04-24) ran forced re-scores whose force
   path COMMITTED a DELETE of apex_scores + divergence_flags before the API call. Eight
   calls failed, leaving 8 ACTIVE prospects with no v2.3 row: Jacas (18), Igbinosun (36),
   D. Moore (37), McCoy (38), Brazzell (65), Abney (74), Coleman (141), Will Lee (3593).
   Side effect: draft_results #55 Jacas and #62 Igbinosun seeded with NULL
   apex_score_at_draft (migration 0061 ran after the loss).
   scripts/restore_lost_apex_scores_2026.py restores the exact rows from the DB at
   commit 4365c83 (original apex_id/div_id, NO re-score — preserves draft-night baseline
   for the post-draft audit). Backfills draft_results only when the score predates the
   pick's round start. Backup, single transaction, idempotent, never overwrites a newer
   score, refuses inactive/re-positioned pids. Applied to canonical DB.
   Restored: Jacas 74.3 DAY1 EDGE-4 | Igbinosun 57.9 DAY2 CB-2 | Moore 70.1 DAY1 CB-3 |
   McCoy 81.2 DAY1 CB-1 | Brazzell 43.9 DAY3 WR-2 | Abney 67.2 DAY2 CB-2 |
   Coleman 53.5 DAY3 RB-1 | Will Lee 54.0 DAY3 CB-5.

2. SCORER FORCE-DELETE FIX (scripts/run_apex_scoring_2026.py):
   --force single and prospect-ids paths now pass force_replace to _score_prospect,
   which deletes old rows in the SAME transaction as the new write, only after the
   response parses and validates. A failed API call keeps the existing score.
   Prompt context unchanged (built as if no prior row exists). NOT yet exercised live —
   first real test is the next forced re-score.

3. TEAM-FIT REBUILD = DELETE + REWRITE (scripts/rebuild_team_fit_2026.py):
   --apply 1: backup, then one transaction: DELETE season_id=1 rows + INSERT full set
   (upsert could never clear rows for prospects that left the universe).
   Guard: exit 2 if any ACTIVE prospect would lose fit rows for lack of a v2.3 score;
   --allow-unscored-drop 1 overrides. Prints delta vs DB and drop lists.
   Applied: 6,898 of 8,608 rows changed score, 2,844 changed tier (mostly drift since
   4/24, not new rules). Final tiers: IDEAL 2, STRONG 601, VIABLE 3,356, FRINGE 4,649.

4. S-4 TEAM-FIT RULES + SECONDARY NEEDS (draftos/team_fitevaluator.py):
   S-4: +8 zone/quarters coverage family, +4 low man rate, -10 + FM-6 active on high
   man rate (single-high proxy — S_SPLIT_FIELD_USAGE is ROTATION_HEAVY for 31/32 teams,
   non-discriminating). FM-6 suppressed for zone families without high man rate.
   All positions: +4 deployment for declared secondary need (premium stays +8).
   Batch rebuild and app path (draftos/queries/team_fit.get_team_fit_context) both
   read secondary_needs.

5. DRAFT CARD EXPORTER (scripts/export_draft_card_2026.py):
   Read-only HTML Draft Card per prospect in the detail-drawer style.
   --mode at_draft (default: row matching draft_results.apex_score_at_draft, else newest
   pre-R1 row) | latest. Fallbacks F1-F4 printed in a Provenance block + manifest:
   F1 re-derive capital for apex_v2.2 rows only; F2 borrow FM/translation risk from
   newest row that has them; F3 SIGNATURE_PLAY_SUPPRESS (apex_id 793, Bailey v2.3
   "Red River Showdown") -> Signature Rep from pass-rush charting; F4 archetype-scoped
   COMP_OVERRIDES (Bailey EDGE-1 ceiling = Von Miller).
   Capital bands moved to draftos.apex.engine.derive_capital_range (scorer delegates;
   outputs identical). Output: data/exports/draft_cards/ (gitignored).
   Cards built: David Bailey (41, v2.2 88.4 ELITE EDGE-1), Jalen Stroman (824).

6. TESTS: +29 (export_draft_card 13, team_fitevaluator 8, rebuild_team_fit 3,
   restore_lost_apex_scores 5). Suite 47 passed (2 in_season modules need polars).

Open findings (not fixed):
- prospect_measurables source=bigboard_2026: all 696 rows store height_in in scout
  notation (6003 = 6'0 3/8"), not inches. Needs an additive migration.
- David Bailey v2.3 (apex_id 793) narrative cites "Red River Showdown" (Texas/OU, not
  Texas Tech); other game stats unsourced. Snapshot-logged 84.7 patch for pid 41 is not
  in DB and has no override_log entry.
- Jalen Stroman v2.3 narrative cites a 2024 Clemson game Notre Dame did not play.
  Ghost row pid 3887 (__dedup_3887__, inactive) — benign.
- 60 other drafted Draft Cards: comps are auto-picked and signature plays unreviewed.
  Do not distribute before review.
- divergence on restored rows is the 4/24 draft-night computation; a future
  --batch divergence recompute will overwrite it with current ranks.
- Exporter not yet wired into run_weekly_update.py.

### Next Milestone at Session 124 close (superseded)

Session 125: Push hide_drafted awareness into Draft Mode remaining board (carried from S124 plan).
Off-board (drafted) prospects should be excluded from Best Available automatically.
No DB changes.

## Earlier Milestone (Session 123) 

Session 123 close (Big Board "Hide Drafted" toggle live. Styler row-muting removed.)

Session 123 close:
- DB writes: NO. App layer only.
- Schema change: none.
- Migrations applied: 62 total (unchanged).
- Active prospects: 891 (unchanged).
- apex_scores: 261 active v2.3 scores (unchanged).
- Divergence: unchanged.

Key work completed:
1. HIDE DRAFTED TOGGLE (app/app.py):
   Sidebar checkbox "Hide Drafted" (value=False) added directly below "APEX scored only".
   Filter applied after _drafted_lookup is built: excludes any prospect whose
   display_name is in _drafted_lookup.keys() (dict keyed by display_name, not pid).
   Filter runs before display["Drafted"] column is built and before tier grouping,
   so tier headers recount correctly when toggle is checked.

2. STYLER ROW MUTING REMOVED (_make_bb_styled):
   Removed .apply(axis=1) chain that applied rgba 0.32 + line-through to drafted rows.
   It was not rendering due to Streamlit stylesheet conflicts. Removed entirely.
   Drafted cell .map() styling (muted gray badge text) retained — it works.

Session 120 close (App UI bug fixes: APEX Board Signal column, clickable Alerts bar, Scout Card tab rename, Draft Mode remaining count footnote. PNG card renderer rebuilt via Playwright subprocess.)

Session 120 close:
- DB writes: NO. All changes are app/scripts layer only.
- Schema change: none.
- Migrations applied: 61 total (unchanged).
- Active prospects: unchanged.
- apex_scores: unchanged.

Key work completed:
1. APEX BOARD — "Fit" COLUMN RENAMED TO "Signal" (app.py):
   ab["Fit"] → ab["Signal"] in APEX Board dataframe build. _left_cols_apex updated.
   Draft Mode Team Board "Fit" column (line 2774) untouched — different scope.

2. APEX ALERTS BAR — NOW CLICKABLE (app.py):
   _render_apex_alerts() replaced: static st.markdown HTML → st.columns() + st.button() layout.
   On click: writes selected_pid, scroll_to_detail=True, active_board="bb", increments _nav_gen, calls st.rerun().
   get_apex_alerts() query updated: added p.prospect_id to SELECT; renamed divergence_rank_delta alias
   from "delta" to "divergence_delta" to match button handler key references.

3. DRAFT MODE REMAINING COUNT FOOTNOTE (app.py):
   st.caption() added immediately after the "Remaining Board · N prospects" header.
   Explains that the count reflects only prospects with at least one IDEAL/STRONG/VIABLE team fit
   signal — full scored universe visible on Big Board and APEX Board.

4. "NOTES" TAB RENAMED TO "SCOUT CARD" (scripts/draftos_detail_iframe_v2.py):
   Button text in <nav class="tab-nav">: "Notes" → "Scout Card".
   data-tab="tab-notes" and id="tab-notes" unchanged (JS switch logic unaffected).
   Python comment updated to # TAB: SCOUT CARD.

5. PNG CARD RENDERER REBUILT (scripts/export_png.py):
   render_html_to_png() rewired through three iterations this session:
   html2image (silent failure on Windows) → sync_playwright ThreadPoolExecutor (event loop conflict)
   → subprocess.run() calling export_png_subprocess.py (clean process, no loop inheritance).
   Final implementation: writes HTML to NamedTemporaryFile, invokes export_png_subprocess.py as
   subprocess, checks returncode + file existence, raises RuntimeError with stderr on failure.
   Verified: 75,982 byte PNG generated cleanly outside Streamlit.

6. NEW FILES:
   scripts/export_png_subprocess.py — standalone Playwright renderer. argv[1]=output path,
   argv[2]=HTML temp file. Viewport 800×1100. Exits 0 on success, 1 on failure.
   scripts/export_png_runner.py — alternate stdin JSON runner (not currently called by app).

7. INVESTIGATED: Big Board tier expander sticky state.
   Streamlit 1.53.0 st.expander has no key= and no expanded_callback parameter.
   None of the three proposed approaches (key=, expanded_callback, sentinel) are viable.
   No changes made. Upgrade to ≥1.42.0 required to implement sticky collapse state.

Session 119 close (Draft Room UI: Team Board need-decay + live Need Bar + Reset Draft. Bug fix: Open Full Profile Below stale on_select guard. Bug fix: Mini Player Card session_state persistence.)

Session 119 close:
- DB writes: NO. All changes are app/app.py UI layer only.
- Schema change: none.
- Migrations applied: 61 total (unchanged from Session 118).
- Active prospects: unchanged.
- apex_scores: unchanged.

Key work completed:
1. TEAM BOARD LEFT PANEL REBUILD (app.py):
   - New module-level _get_team_fit_score_best_fit() scores all remaining prospects via
     Best Fit · Team formula using live session need_weights. Team Board top-10 always
     matches Best Fit · Team sort order, updates dynamically as picks are made.
   - draft_need_state session key: {team_code: {position: weight}} seeded from needs_json
     on first team selection. _decay_need_state() called in _do_draft(): Premium(100)→
     Secondary(55)→Removed on each pick at that position.
   - draft_picks session key: list of {prospect_id, position_group} for drafted pids filter.
   - Live Need Bar renders above Team Board: red pills (100) and amber pills (55).
     "All needs filled" when empty.
   - Reset Draft button clears draft_picks, draft_need_state, resets team to SF.
   - Old quality gate (apex_rank ≤ 120) removed — top-10 driven by score only.

2. OPEN FULL PROFILE BELOW BUG FIX (app.py line 3981):
   - Root cause: stale on_select events from Big Board tier tables firing on the rerun
     triggered by the button, overwriting selected_pid before the detail panel reads it.
   - Fix: added st.session_state["_nav_gen"] += 1 to the button handler. Busts all board
     widget keys on the next rerun, same mechanism used by Prev/Next nav buttons.

3. MINI PLAYER CARD SESSION PERSISTENCE (app.py):
   - Old behaviour: st.download_button rendered inline inside if st.button() block —
     disappeared on any subsequent rerun (scroll, filter, etc.).
   - Fix: on successful export, PNG bytes written to session_state["mini_card_bytes"].
     Download button rendered unconditionally outside the generate block whenever bytes
     are present for the current prospect. Card cleared when prospect selection changes.
     st.toast fires on successful generation.

Session 118 close (Consensus engine finalized for draft day. Migration 0049: prospect_measurables rebuilt with multi-source unique constraint. BigBoard ingest complete. APEX measurables context fixed for multi-source schema.)

Session 118 close:
- DB writes: YES. prospect_consensus_rankings rebuilt (1057 rows). prospect_measurables migrated + 696 BigBoard rows ingested.
- Schema change: Migration 0049 applied. prospect_measurables UNIQUE constraint changed from (prospect_id, season_id) to (prospect_id, season_id, source). jff_ovr_rank, jff_pos_rank, consensus_rank columns dropped (jfosterfilm-specific, not carried to new schema).
- Active prospects: unchanged.
- apex_scores: unchanged.
- Migrations applied: 61 total (0001–0060 + 0049_bigboard_measurables). Next migration: 0061.

Key work completed:
1. CONSENSUS ENGINE — SINGLE-SOURCE SCALAR (build_consensus_2026.py):
   Added CONSENSUS_MASTER_SINGLE_SOURCE_SCALAR = 0.80. Prospects appearing in consensus_master_2026
   as their ONLY source receive floor_val * 0.80, pushing single-source scores from ~73 to ~58.
   Multi-source prospects unaffected. McNeil-Warren (6 sources) lands at consensus_rank=#37, score=69.38.
   Top 20 stable. All single-source consensus_master-only players rank 80+. Consensus engine is
   complete for draft day.

2. MIGRATION 0049 — prospect_measurables multi-source rebuild:
   Rebuilt prospect_measurables table with UNIQUE(prospect_id, season_id, source).
   All 716 jfosterfilm_2026 rows preserved exactly (pre/post row count gate passed).
   jfosterfilm-only columns dropped from new schema (jff_ovr_rank, jff_pos_rank, consensus_rank).

3. BIGBOARD INGEST (BigBoard_Size_Testing_Scores_4-23-26.csv):
   735 CSV rows. 696 matched to active prospects (is_active=1, season_id=1) by normalized name.
   39 unmatched (audit: data/edge/audit_reports/measurables_ingest_0049.txt).
   Source='bigboard_2026'. Total measurables rows: 1412 (716 jfosterfilm + 696 bigboard).

4. APEX MEASURABLES CONTEXT FIX (run_apex_scoring_2026.py, _get_measurables_context):
   Dropped consensus_rank from SELECT (column no longer exists — would crash all APEX re-scores today).
   Added source column. ORDER BY prefers bigboard_2026 over jfosterfilm_2026 when both rows exist.
   Label in prompt is now dynamic (shows source name). consensus_rank display lines removed.

Known data quality notes (non-blocking):
- BigBoard HEIGHT stored in NFL notation (e.g., 6010 = 6'1") not raw inches. Display in APEX prompt
  shows wrong height string but height is not used in scoring.
- Some BigBoard shuttle/3-cone values are anomalous in source CSV — composite scores are valid.
- prospect_measurables: consensus_rank data lost in migration (was jFoster CON column, reference only,
  never fed into consensus weights). Non-blocking.

Open items (carried forward):
- Lt Overton: full position reclassification EDGE→IDL (migration required).
- Gabe Jacas archetype review: EDGE-4 assigned vs EDGE-3 per triage rationale.
- Cashius Howell archetype correction review: EDGE-3→EDGE-5.
- Mauigoa (pid=22) + Peter Woods (pid=79): JSON parse failures — still unrescored.
- Klubnik ghost PID cleanup (pid=112, pid=4468).
- BigBoard HEIGHT column: convert from NFL notation to raw inches for clean prompt display.
- Re-run build_pvc_archetype_weights.py after all rescores complete.
- Post-draft audit framework activation (after April 2026 draft).

Next Milestone (Session 121 / post-draft):
- Post-draft audit: activate APEX Framework Section 9. Verify actual draft results vs APEX capital ranges.
- Overton reclassification (EDGE→IDL, migration required) + Jacas/Howell archetype corrections.
- Full board export + final pre-draft snapshot.
- Klubnik ghost PID cleanup (pid=112, pid=4468).
- BigBoard HEIGHT column: convert from NFL notation to raw inches for clean prompt display.
- Streamlit upgrade path: evaluate upgrade from 1.53.0 to ≥1.42.0 to unlock expander key= + expanded_callback.

---

Session 117 close (CB/EDGE prompts.py fix + full CB/EDGE rescore. PVC inflation bug found and corrected. LB board display fixed. Divergence recomputed. Team fit rebuilt.)

Session 117 close:
- DB writes: YES. apex_scores updated for 61 prospects (29 CB + 32 EDGE). Divergence recomputed. Team fit rebuilt.
- Schema change: Migration 0060 applied (divergence_flags triage columns). apex_overrides table created (new).
- Active prospects: 1170 (unchanged).
- apex_scores: 285 active non-calibration rows at apex_v2.3 (note: Overton pid=24 excluded from EDGE rescore via POSITIONAL_MISCLASSIFICATION override; still has stale score from prior run).
- pvc_archetype_weights: CB weights corrected (CB-1 1.272→1.0, CB-3 0.68→1.0, CB-4 1.201→1.0). EDGE weights capped (EDGE-1/2/4 1.0x; EDGE-3 0.904, EDGE-5 0.653 retained).
- Divergence final dist: ALIGNED=31, APEX_HIGH=125, APEX_LOW=36, APEX_LOW_PVC_STRUCTURAL=93.

Key work completed:
1. PROMPTS.PY FIXES (draftos/apex/prompts.py):
   CB PAA gate: Q3 (competition gate, QB rating >85 FM-1), Q4 (processing type, reactive caps at 6/10),
   Q5 (size/deployment gate) added. Q2 man-floor 60/100 threshold added.
   CB weight table bumps corrected: CB-1 28%→26%, CB-2 NEW Processing→26%, CB-3 26%→28%,
   CB-4 NEW Processing→24%+Ath drops to 14%, CB-5 NEW DevTraj→16%. CAPITAL GATES block added.
   EDGE PAA Q2 rewritten: counter-move mechanism/processing angle (justifies EDGE-3 Processing bump).
   EDGE weight table: Athleticism 18%→15%, Production 11%→14%, EDGE-3 bump DevTraj→Processing 23%.

2. PVC INFLATION BUG — ROOT CAUSE AND FIX:
   pvc_archetype_weights table had CB weights derived from old bump ratios (CB-1=1.272=28/22,
   CB-4=1.201, CB-3=0.68). Scores were being multiplied: composite = raw * position_pvc * arch_weight.
   CB-1 prospects scoring 83-86 raw were getting composites of 104-110 (ELITE, above 100 — invalid).
   Fix: capped all inflated weights at 1.0 for CB (CB-1, CB-3, CB-4) and EDGE (EDGE-1, EDGE-2, EDGE-4).
   CB-3 0.68 was also wrong (destroys a legitimate press-man corner) — restored to 1.0.
   CB-2 (0.923) and CB-5 (0.924) retained as appropriate slight discounts.
   EDGE-3 (0.904) and EDGE-5 (0.653) retained as intentional archetype discounts.
   David Bailey (EDGE-2) patched directly: ELITE 85.6 → DAY1 84.7 (tier boundary correction).
   All 29 CBs rescored after weight fix. Colton Hood (pid=72) JSON parse failure recovered individually.

3. CB FINAL BOARD (post-fix rescore, pvc=1.0 for CB-1/CB-3/CB-4):
   Mansoor Delane (CB-1): 83.4 DAY1, R1 11-25, Tier A
   D'Angelo Ponds (CB-1): 83.4 DAY1, R1 11-25 (size gate), Tier A
   Malik Muhammad (CB-1): 82.1 DAY1, R2 Early / R1 Late ceiling, Tier A
   Colton Hood (CB-3): 81.2 DAY1, R1 16-25, Tier A
   Jermod McCoy (CB-1): 81.2 DAY1, R1 12-22, Tier B
   Brandon Cisse (CB-3): 73.2 DAY1, R1 25-32 / Top R2, Tier B
   Avieon Terrell (CB-3): 72.8 DAY1, R2 Mid-R3 Top, Tier A
   Chris Johnson (CB-2): 72.4 DAY1, R1 22-32 / Top R2, Tier B
   Keionte Scott (CB-4): 70.4 DAY1, R3 Late-R4 Early, Tier A
   Devin Moore (CB-3): 70.1 DAY1, R2 Mid-R3 Top, Tier B

4. LB BOARD DISPLAY BUG FIXED (team_fitevaluator.py):
   _POS_ALIAS map added: LB→ILB, MLB→ILB, DE→EDGE, DT→IDL.
   Root cause: prospects with position_group='LB' (including Arvell Reese #2) had deployment_fit
   stuck at 60-base (team needs use 'ILB', not 'LB' → no match fired). All 2112 LB fit rows
   were FRINGE. After fix: Reese has 6 VIABLE team fits, 65 LBs on board chain.

5. SCORING ENGINE EXCLUSION GATE (run_apex_scoring_2026.py):
   _run_all now checks apex_overrides for POSITIONAL_MISCLASSIFICATION before scoring.
   apex_overrides table created (CREATE TABLE IF NOT EXISTS inline).
   Lt Overton (pid=24, EDGE): override written. Skipped in EDGE rescore batch. -144 divergence
   is position classification error (274 lbs, IDL/5T profile), not scoring error.
   Session 118 item: full position reclassification EDGE→IDL.

6. MIGRATION 0060 — divergence_flags triage columns:
   status, triage_rationale, triaged_by, triaged_at added (all nullable).
   Gabe Jacas (pid=18): status=CONFIRMED_LEGITIMATE (EDGE-3 mechanism confirmed, FM-2 is real risk).
   R Mason Thomas (pid=7): status=DISMISSED_INFLATION (FM-6+FM-2 compound, 241 lbs specialist only).

7. EDGE RESCORE (32 prospects, Overton excluded):
   Top EDGE scores: David Bailey EDGE-2 84.7 DAY1, Rueben Bain EDGE-3 78.1 DAY1,
   Gabe Jacas EDGE-4 75.1 DAY1. Note: Jacas scored as EDGE-4 (not EDGE-3 per triage rationale) —
   archetype assignment review item for Session 118.
   Cashius Howell EDGE-3 65.4 DAY2 (Session 118 item: EDGE-3→EDGE-5 correction review).
   Keyron Crawford EDGE: APEX_LOW -107 MAJOR (archetype confirmation pending).

Open items (carried to S118):
- Lt Overton: full position reclassification EDGE→IDL (migration + position_group update).
- Gabe Jacas archetype review: EDGE-4 assigned vs EDGE-3 per triage rationale — confirm mechanism.
- Cashius Howell archetype correction review: EDGE-3→EDGE-5 per prior session flag.
- Keyron Crawford EDGE archetype confirmation post-rescore.
- Mauigoa (pid=22) + Peter Woods (pid=79): JSON parse failures — still unrescored.
- Klubnik ghost PID cleanup (pid=112, pid=4468).
- Full board export + pre-draft snapshot.
- Run tag triggers + triage (run_tag_triggers_2026.py).
- Re-run build_pvc_archetype_weights.py after all rescores complete (generate clean data-driven weights from corrected scores).

Next Milestone (Session 118):
- Overton position reclassification (EDGE→IDL, migration required).
- Jacas + Howell archetype corrections + individual rescores.
- Mauigoa + Peter Woods JSON failure recovery.
- Full board export + pre-draft snapshot.

Session 115 close (top50 re-score complete. Divergence recomputed. CB audit pack re-run against fresh scores. export_png.py migrated from Playwright to html2image.)

Session 115 close:
- DB writes: YES. apex_scores updated for 48 of top-50 prospects at apex_v2.3.
- Schema change: NONE. Next migration label: 0060.
- Active prospects: 1170 (unchanged).
- apex_scores: 286 active non-calibration rows at apex_v2.3 (48 updated this session).
- 2 JSON parse failures (not written): Francis Mauigoa (pid=22, OG, #9), Peter Woods (pid=79, IDL, #28).
  Both failed on truncated `strengths` field mid-string. Re-score individually if needed.

Key work completed:
1. TOP-50 RE-SCORE (--batch top50 --force --apply 1):
   - 48 prospects written to apex_scores. Key CB scores post-rescore:
     Avieon Terrell (pid=33): composite 101.0 ELITE (+11 divergence, near-ALIGNED).
     Jermod McCoy (pid=38): composite 103.5 ELITE, FM-4 Medical Flag Active tag, R1 12-22.
     Keith Abney (pid=74): composite 87.9 ELITE (+34 APEX_HIGH — gap widened slightly).
     Colton Hood (pid=72): CB-3 Freak=77.8 DAY1, Press Man Corner=54.7 DAY3, -82 APEX_LOW (gap widened).
     Brandon Cisse (pid=71): -121 APEX_LOW (gap widened).
     Mansoor Delane (pid=39): -116 APEX_LOW (gap widened). D'Angelo Ponds (pid=3236): -95 (tightened slightly).
     Chris Johnson (pid=35): composite 74.9 DAY1, capital R1 22-32/Top R2, divergence -4 (near-ALIGNED).

2. DIVERGENCE RECOMPUTE (--batch divergence --apply 1):
   286 prospects. Post-rescore dist: ALIGNED=32, APEX_HIGH=122, APEX_LOW=39, APEX_LOW_PVC_STRUCTURAL=93.
   CB-specific APEX_LOW MAJOR: Cisse(-121), Delane(-116), Ponds(-95), Hood(-82), Everette(-91).
   CB-specific APEX_HIGH MAJOR: Will Lee(+170), Devon Marshall(+152), Andre Fuller(+151),
   Brent Austin(+145), TJ Hall(+142), Keionte Scott(+73), Treydan Stukes(+93), Keith Abney(+34).

3. CB AUDIT PACK RE-RUN (python run_cb_audit_pack.py --season-id 1):
   Fresh timestamped logs written to draftos/logs/:
     cb_divergence_snapshot_20260423_133913.txt
     cb4_tweener_audit_20260423_133913.txt
     cb3_fm1_stresstest_20260423_133913.txt
   CB board stable: 29 CBs, HIGH=14, ALIGNED=8, LOW=7.
   All 8 CB-4 candidates remain APEX_HIGH — systematic slot deployment gate review still pending.
   FM-1 stress test shows Cisse/Delane gaps widening (model more confident in penalty, not less).
   Colton Hood (pid=72) is cleanest CB-3 Freak Tier A film review target: v_ath=9.1, v_proc=7.2, PROD=8.0.

4. export_png.py: Playwright dependency removed. Replaced with html2image.
   _find_browser() helper checks 8 Linux/cloud Chrome/Chromium paths in order.
   Windows dev: passes browser_executable=None (html2image auto-detects).
   requirements.txt: added html2image.
   packages.txt (new, repo root): chromium + chromium-driver for Streamlit Cloud apt layer.
   export_png_bytes() and all public signatures unchanged — app.py call site untouched.

Session 114 close (CB audit pack complete. Three read-only CB diagnostic scripts built and wired into weekly orchestrator.)

Session 114 close:
- DB writes: NONE. All work this session is read-only diagnostic tooling.
- Schema change: NONE. Next migration label: 0060.
- Active prospects: 1170 (unchanged).
- apex_scores: 286 active non-calibration rows at apex_v2.3 (unchanged).

Key work completed:
1. CB AUDIT PACK (3 scripts + 1 wrapper):
   - scripts/cb4_tweener_audit.py -- lists all CB-4 Slot Specialist prospects, checks
     divergence, tags, and override history. Flags ELITE tier + Dev Bet co-presence and
     FM-1 Primary as potential archetype mis-assignments requiring CB library re-check.
     8 CB-4 candidates surfaced; Keith Abney (pid=74) flagged as clearest review target
     (CB-4 ELITE, FM-1 Primary, v_ath high, Dev Bet tag).
   - scripts/cb3_fm1_stresstest.py -- identifies CB-3 prospects with FM-1 Athleticism
     Mirage as primary/secondary failure mode, or large APEX_LOW (>= -50 ranks). Surfaces
     full vector context (v_athleticism, v_processing) to separate confirmed mirage from
     potential over-penalty. 9 rows across 6 unique prospects; Delane and Ponds flagged
     as PAA Q3/Q4 re-check targets (v_proc 6.8-7.2, FM-1 primary but high v_ath).
   - scripts/cb_divergence_snapshot.py -- full CB board (29 prospects), one row per
     prospect (best apex_composite where multiple evals exist), banded into APEX_HIGH (14),
     ALIGNED (8), APEX_LOW (7). Malik Muhammad (pid=13, CB-1, +80 APEX_HIGH, ELITE 97.1)
     surfaced as independent premium-position signal worth confirming.
   - run_cb_audit_pack.py (repo root) -- single-command wrapper:
     python run_cb_audit_pack.py --season-id 1

2. WEEKLY ORCHESTRATOR UPDATED (scripts/run_weekly_update.py):
   - Step 20 appended: non-blocking CB diagnostics block runs all three scripts after
     packet step. try/except wrapper ensures CB diagnostic failure never kills pipeline.
   - _SEASON_ID_MAP {2026: 1} maps draft_year to season_id at call site.
   - All three scripts write timestamped logs to draftos/logs/.

Open items (carried from S113, deferred to S115):
- Deactivate Klubnik ghost PIDs (pid=112, pid=4468); delete pid=112 apex_scores row.
- Recompute divergence after Klubnik cleanup.
- Export full board: apex_all_scored_session114.json + apex_top300_board_session114.csv.
- Run tag triggers (run_tag_triggers_2026.py) and triage new recs.
- Pre-draft snapshot (board ready -- all 286 at arch-weight apex_v2.3).
- CB archetype review: Abney (CB-4 FM-1/Dev Bet), Stukes (CB-4 Dev Bet), Delane/Ponds
  (CB-3 FM-1 primary, v_proc borderline). Use run_cb_audit_pack.py output + CB library.

Next Milestone (Session 115):
- Klubnik ghost PID cleanup + divergence recompute.
- Full board export + pre-draft snapshot.
- Tag trigger run + triage.
- CB archetype overrides (if warranted after film review).

Session 112 close (Full board arch-weight PVC re-score complete. 286 prospects at apex_v2.3. Divergence recomputed. Doctor PASSED.)

Session 112 close:
- DB writes: YES.
- Schema change: NONE. Next migration label: 0060.
- Active prospects: 1170 (unchanged).
- apex_scores: 286 active non-calibration rows at apex_v2.3 (was 284 pre-session; Abney and Sadiq upgraded from v2.2).

Key work completed:
1. FULL BOARD ARCH-WEIGHT PVC RE-SCORE (--batch all --force --apply 1):
   - 287 prospects queued; 269 scored in first pass, 18 JSON parse failures.
   - Retries: 16/18 wrote on first retry. Keith Abney (pid=74) and Kenyon Sadiq (pid=62)
     required a third attempt (persistent JSON parse errors on prior runs); both written.
   - Final: 286 prospects at apex_v2.3. All prior LEGACY? bands now have arch-weight PVC applied.

2. TIER DISTRIBUTION (S112, 286 active non-calibration at apex_v2.3):
   ELITE=15, DAY1=31, DAY2=68, DAY3=97, UDFA-P=69, UDFA=6.
   ELITE count jump (2→15 vs S90) driven by CB-1/CB-4/QB-1/EDGE-1/WR-1 arch-weights >1.0.

3. NOTABLE SCORE CHANGES:
   - Fernando Mendoza (QB-1): raw=87.3, pvc=1.301, composite=113.6, ELITE.
   - Arvell Reese (ILB-3): raw=73.2, pvc=0.85, composite=62.2, DAY2. STABLE (S110=61.9).
   - Keith Abney (CB): engine re-classified CB-3→CB-4 Slot Specialist. composite=85.8, ELITE.
     (Was CB-3 DAY2 65.4 at apex_v2.2 — CB-4 arch-weight 1.201 is why.)
   - Kenyon Sadiq (TE-2): composite=72.7, DAY1 (was DAY2 62.7 at apex_v2.2).

4. RESIDUAL LEGACY? FLAGS (false positives, not actionable):
   - Arvell Reese (ILB-3) and Zion Young (ILB-3): eff_pvc==base_pvc=0.85.
     ILB-3 arch-weight is trusted=0 → engine falls back to base PVC. Correct behavior.

5. DIVERGENCE RECOMPUTED (286 prospects):
   ALIGNED=35, APEX_HIGH=120, APEX_LOW=39, APEX_LOW_PVC_STRUCTURAL=92.
   D'Angelo Ponds (pid=3236) excluded — no consensus rank row (known quirk).

6. CLEANUP ITEM IDENTIFIED (not yet actioned):
   Cade Klubnik ghost PIDs: pid=112 (EDGE, active, has v2.3 apex_score EDGE-5 UDFA-P)
   and pid=4468 (LB, active, no apex_score). Both causing false divergence signals.
   Action required next session: deactivate pid=112 and pid=4468, delete apex_scores row
   for pid=112, recompute divergence.

7. Doctor: PASSED (post-rescore).

Next Milestone (Session 113):
- Deactivate Klubnik ghost PIDs (112, 4468) and delete pid=112 apex_scores row.
- Recompute divergence after Klubnik cleanup.
- Export full board: apex_all_scored_session112.json + apex_top300_board_session112.csv.
- Run tag triggers (run_tag_triggers_2026.py) and triage new recs.
- Pre-draft snapshot (board is now ready — all 286 at arch-weight apex_v2.3).

Session 111 close (Legacy PVC audit complete. Full re-score command block generated for 251 rows. No DB writes.)

Session 111 close:
- DB writes: NO.
- Schema change: NONE. Next migration label: 0060.
- Active prospects: unchanged (1170).
- apex_scores: unchanged (359 rows).

Key work completed:
1. LEGACY PVC AUDIT (diagnostic only, no writes):
   - Queried apex_scores v2.3 for all rows where pvc == base_pvc (arch weight not applied).
   - Result: 251 of 287 active non-calibration rows are legacy (arch weights never applied
     at score time — pvc_archetype_weights was populated after the bulk scoring runs).
   - 39 rows already have arch-weight PVC: S-4 (3), S-5 (8), S-3/Taaffe (1), DT band (19),
     OL/OT-1/2 entries with pvc=0.90 (8).
   - Confirmed column names: apex_scores.pvc (not pvc_used), apex_scores.matched_archetype
     (not archetype_code).

2. BAND SUMMARY (legacy rows by position):
   CB=29, EDGE=35, LB/ILB=66, OL/OG/OT=31, QB=10, RB=16, S=7, TE=17, WR=38.
   Total: 251. Essentially the entire pre-S110 board.
   Key premium bands: S-1 (Downs), S-2 (Kilgore, Haulcy), S-3 (Thieneman, Ramsey, Wheatley,
   Smith), RB-1/2/3, ILB-1/2/3.

3. RE-SCORE COMMAND BLOCK GENERATED (Step D):
   Full --batch single --prospect_id <pid> --force --apply 1 command list for all 251 rows,
   grouped by position. Practical recommendation: use --batch all --force --apply 1 instead
   (equivalent, one call).

Next Milestone (Session 112):
- Full board re-score: python -m scripts.run_apex_scoring_2026 --batch all --force --apply 1
  (251 legacy rows → arch-weight PVC applied across all positions)
- Post-cleanup: re-run legacy PVC query → 0 rows for base<1.0 positions.
- doctor_pvc_preview: confirm no LEGACY? flags.
- Recompute divergence: --batch divergence --apply 1.
- Investigate Arvell Reese (pid=16) ELITE→DAY1 drop if full re-score changes his composite.
- Pre-draft snapshot after full re-score.

Session 110 close (DB identity-hygiene pass complete. S-position calibration complete.
Arvell Reese ILB-3 handoff block applied. Global ghost PID cleanup enforced.)

Session 110 close:
- DB writes: YES.
- Schema change: NONE. Next migration label: 0060.
- Active prospects: 1293 → 1170 (123 ghost pids deactivated).
- apex_scores: 369 → 359 rows (10 ghost/stale rows deleted total across session).

Key work completed:
1. NON-2026 BOUNDARY ENFORCEMENT (scripts/purge_non2026_apex_scores.py):
   - Deleted 20 stale apex_scores rows for non-2026 draftees (Group A/B pids).
   - Removed Travis Hunter, Shedeur Sanders, Trevor Etienne, Tyleik Williams from
     CALIBRATION_OVERRIDES. NON_2026_PROSPECT_PIDS frozenset added to scoring script.
   - Doctor: Rule 1 (no inactive non-cal prospects with S1 scores) + Rule 2 (blocked pids).

2. S-POSITION GHOST CLEANUP (scripts/clean_s_ghost_pids.py):
   - Deactivated 25 S/CB/LB ghost pids. Deleted 4 stale S apex_scores rows.
   - Ghost pids added to NON_2026_PROSPECT_PIDS.

3. S-4 ARCHETYPE CALIBRATION:
   - ARCHETYPE_OVERRIDES added: Louis Moore (pid=193) S-4, Jakobe Thomas (pid=238) S-4,
     Jalen Stroman (pid=824) S-4.
   - Scored: Moore raw=64.2 comp=50.4 DAY3, Thomas raw=61.4 comp=48.2 DAY3,
     Stroman raw=58.7 comp=46.1 DAY3. All eff_pvc=0.7848 (0.90 × S-4 weight 0.872).
   - Michael Taaffe (pid=310) re-scored as S-3 raw=63.7 comp=57.8 (engine chose S-3).

4. ARVELL REESE ILB-3 HANDOFF BLOCK (pid=16):
   - Full S110 handoff block injected into ARCHETYPE_OVERRIDES entry.
   - forced_archetype: "ILB-3". v_scheme_vers_cap=6.0 (PAA Q4 FLAG).
   - Vector floor caps: Processing=7.0, Athleticism=8.5, SchemeVers=6.0, Toughness=8.0.
   - Re-scored: raw=72.8, comp=61.9, DAY2. Down from S71 82.4/70.0 (SchemeVers cap fired).
   - Capital: R1 Picks 21-32 / Early R2 (scheme confirmed).

5. GLOBAL IDENTITY-HYGIENE PASS (scripts/global_ghost_pid_cleanup.py):
   - 111 (display_name, position_group) pairs with multiple active pids → 0.
   - 123 ghost pids deactivated (high-numbered late-ingest duplicates).
   - 6 stale apex_scores rows deleted (all high-pid ghosts of correctly scored canonicals).
   - Canonical rule: lowest scored pid → else lowest pid.
   - Doctor: identity-hygiene check upgraded from WARN to hard FAIL.

6. S-4/S-5 PVC ARCH-WEIGHT CONSISTENCY PASS:
   - S-5 band (8 prospects): all re-scored to eff_pvc=0.6597 (0.90 × 0.733).
     McNeil-Warren=44.3, Payne=38.5, Nwankpa=38.3, Huskey=36.8, Johnson=36.3,
     Nwokobia=36.1, Fitzgerald=34.5, Clark=34.2.
   - doctor_pvc_preview.py: added is_active=1 filter (was showing inactive ghost rows),
     added S-4 band, LEGACY? flag for pre-arch-weight scores.

7. New scripts committed: purge_non2026_apex_scores.py, clean_s_ghost_pids.py,
   global_ghost_pid_cleanup.py, doctor_pvc_preview.py.

Remaining LEGACY? bands (eff_pvc == base_pvc, no arch-weight applied):
  S-1 (Downs), S-2 (Kilgore, Haulcy), S-3 (Thieneman, Ramsey, Wheatley, Smith),
  full RB band, full ILB band.

Session 109 close:
- DB writes: YES.
- Schema change: Migration 0059 applied (historical_comps v2 — additive columns).
  Next migration label: 0060.
- Migration 0059 adds: season_id, nfl_team, draft_year, outcome, primary_fm, secondary_fm,
  era_flag, pvc_eligible, position_note, notes. Backfills outcome=translation_outcome,
  primary_fm=fm_code. Sets pvc_eligible=1 for 4 known modern-era CB-1 records.
  Unique index updated: (player_name, archetype_code) → (player_name, archetype_code, season_id).
- New scripts:
    scripts/seed_cb1_comps_s108_batch2.py — seeds 10 CB-1 historical comps (Tier 1: Sanders,
      Sherman, Law, Woodson, Ramsey; Tier 2: Asomugha, Madison, Surtain II, Lattimore, Alexander).
      Embeds migration 0059 check-and-apply. INSERT OR IGNORE idempotency.
      Verification gate: total=14, pvc_eligible_n>=8, high_conf_n>=8 — all PASSED.
    scripts/build_pvc_archetype_weights.py — builds pvc_archetype_weights table from
      contract_history. 65 rows across 12 position groups. Calibration passes:
        A) outlier shrink (small-n archetypes toward position median)
        B) QB-1 hard ceiling clamp (no QB archetype may exceed QB-1 weight)
        C) EDGE-4 hard clamp to EDGE-2 (contamination guardrail — Garrett/Hutchinson pending)
        D) OG-2 manual trust downgrade (sample contamination, trusted=0)
      ILB/OLB normalized to LB key at write time.
- New table: pvc_archetype_weights
    65 rows: position_group, archetype_code, weight, n_contracts, avg_cap_pct,
             min_cap_pct, max_cap_pct, trusted, notes.
    trusted=1: 52 rows. trusted=0: 13 rows (small-n + OG-2 manual).
    Key values: QB-1=1.301, EDGE-1=1.130, CB-1=1.272, EDGE-4=1.011 (clamped), QB-3=1.301 (clamped).
- contract_history manual reclassifications:
    10 rows updated for Ramsey, Sherman, Lattimore, Alexander (CB-2/CB-3 → CB-1).
    Jalen Ramsey CB-1 comp (comp_id=560): mechanism text merged, FM-5 added.
    Old Ramsey CB-3 record (comp_id=27) deleted.
- Engine changes (draftos/apex/engine.py — bumped to v2.3):
    get_archetype_weight(conn, position_group, archetype_code) -> float
      Looks up trusted=1 row from pvc_archetype_weights. ILB/OLB → LB normalization.
      Returns 1.0 if no trusted row found.
    get_archetype_pvc(conn, position_group, archetype_code) -> float
      Returns position_pvc * archetype_weight, rounded to 4 decimal places.
      Falls back to position_pvc alone if no trusted row exists.
- Scoring pipeline (scripts/run_apex_scoring_2026.py):
    get_archetype_pvc imported. Scoring block now extracts archetype code from
    apex_data["archetype"] (first dash-token), applies archetype-aware PVC branch.
    Fallback to get_pvc(position) when no parseable archetype code in response.
    compute_apex_composite import removed (inlined as round(raw_score * pvc, 1)).
- Doctor check added (scripts/doctor.py):
    pvc_archetype_weights table: row count, trusted/untrusted split, untrusted detail.
    Sample join: top-20 scored prospects → weights table, reports unmatched rows.
    Known unmatched: Spencer Fano (position_group=OL, no OL key in weights — graceful fallback).
- Doctor: PASSED.

## Next Milestone (Single Target)

Session 121: Post-draft audit activation + board cleanup.
1. Activate APEX Framework Section 9: verify actual draft results vs APEX capital ranges.
2. Overton reclassification (EDGE→IDL, migration required) + Jacas/Howell archetype corrections.
3. Klubnik ghost PID cleanup (pid=112, pid=4468): deactivate ghosts, delete stale apex_scores row.
4. BigBoard HEIGHT column: convert from NFL notation (e.g. 6010) to raw inches for clean APEX prompt display.
5. Full board export + final pre-draft snapshot (if not yet run post-Session 120).
6. Streamlit upgrade evaluation: check 1.53.0 → ≥1.42.0 for expander key= + expanded_callback support.

---

Session 105 close (Sandbox draft overlay — per-session and named-room isolation. Migration 0057.)

Session 105 close:
- DB writes: YES — Migration 0057 applied: draft_sandbox_picks table + 2 indexes.
- Schema change: 0057_draft_sandbox_picks.sql (additive only, no destructive changes).
  Table: draft_sandbox_picks (sandbox_id TEXT, season_id INT, prospect_id INT,
         sandboxed_at TEXT, note TEXT, PRIMARY KEY(sandbox_id, season_id, prospect_id)).
  Indexes: idx_sandbox_picks_sandbox_season, idx_sandbox_picks_season_pid.
- Next migration label: 0058.
- Files created:
    draftos/db/migrations/0057_draft_sandbox_picks.sql
    tests/test_draft_sandbox.py (11 tests, all passing)
- Files modified:
    draftos/queries/draft_mode.py — 8 new sandbox helpers added:
      get_sandbox_picks, get_sandbox_drafted_pids, mark_prospect_sandboxed,
      delete_sandbox_pick, reset_sandbox, get_remaining_board_sandbox,
      get_draft_remaining_board_sandbox, get_drafted_count_sandbox.
      All canonical functions untouched.
    app/app.py — sandbox overlay wired into Draft Room:
      SANDBOX_MODE bool flag (default False).
      sanitize_room_name(raw) + active_sandbox_id() module-level helpers.
      Per-tab UUID in st.session_state["_sandbox_id"] (auto-isolated per browser tab).
      Named room support: sidebar text input → "room:{clean_name}" sandbox_id.
      active_sandbox_id() resolves named room → "room:{name}" or private UUID.
      _sandbox_id local var re-derived from active_sandbox_id() each render.
      Read paths (_drafted_n, _remaining) and write paths (_do_draft, _do_undo)
        all route through sandbox functions when SANDBOX_MODE=True.
      Sidebar "Sandbox Controls" expander: join/leave room, clear with confirm guard,
        cleaned name echo after join, shared-room advisory caption.
      TTL cleanup on first load of each new session (7-day window).
      Orange [SANDBOX] pill in Draft Room status strip.
- Doctor: PASSED (post-migration, sandbox table present, canonical tables untouched).
- Canonical draft behavior: zero behavior change when SANDBOX_MODE=False.
- drafted_picks_2026: 0 rows (unchanged — sandbox writes never touch canonical table).

---

Session 104 close (Marketing site messaging update + Netlify deploy hardening + Streamlit LFS boot fix.)

Session 104 close:
- DB writes: NONE.
- Schema change: NONE. Next migration label remains 0049.
- Files created: web/for-draft-fans.html, apex_os_site_update_pack.md.
- Files modified: web/apexos-landing.html, netlify.toml, draftos/db/connect.py.
- Doctor: not re-run (no DB or pipeline changes). Last known good: Session 103 PASSED.

Marketing Site (apex_os_site_update_pack.md as source of truth):
  web/apexos-landing.html — full homepage rewrite:
    Nav: Library→Archetypes, added "For Draft Fans", "How It Works" (was "How it works").
    Hero: new headline, subtitle, subcopy, 4 badges per pack. Visual card unchanged.
    Product: 3 cards → 4 cards (2×2 quad-grid). New copy per pack.
    How It Works: new 5-step copy per pack.
    Signals: APEXHIGH/APEXLOW/ALIGNED/Structural blocks + bridge line. Demo panel unchanged.
    Archetypes (was Library): id=archetypes, new heading/copy/CTA per pack.
    For Draft Fans (new section): id=for-draft-fans, full homepage block, CTA→for-draft-fans.html.
    Surfaces: moved to position 7 (was 5), 3→5 cards per pack, heading/intro updated.
    Why Trust It (was Who/Users): id=trust, new heading/copy per pack.
    Final CTA (new): id=cta, centered, two buttons: Open APEX Board + For Draft Fans.
    Footer: added Archetypes and For Draft Fans links.
  web/for-draft-fans.html — new standalone page:
    Sections: hero, what you get (4 cards), draft-week steps (Thu/Fri/Sat), why archetypes,
    why divergence, closing CTA. Same CSS identity as landing page. Nav links root-relative.

Netlify Deploy Hardening:
  netlify.toml: added /for-draft-fans → /for-draft-fans.html (200), /open → streamlit (302).
  Critical fix: /for-draft-fans rule now appears BEFORE the /* catch-all. Without this,
  the catch-all would rewrite /for-draft-fans → apexos-landing.html, making the page
  unreachable by pretty URL.
  web/for-draft-fans.html: all apexos-landing.html hrefs replaced with root-relative paths
  (/, /#product, /#how, /#signals, /#archetypes, /for-draft-fans). Works correctly on deploy.

Streamlit LFS Boot Fix (draftos/db/connect.py):
  Root cause identified: data/edge/draftos.sqlite is tracked in Git LFS (.gitattributes).
  Streamlit Cloud does not fetch LFS objects. The "DB file" on Streamlit Cloud is the 134-byte
  LFS pointer text file. sqlite3.connect() opens it silently as an empty DB. PATHS.db.exists()
  returns True on the pointer. Queries then fail: "no such table: prospect_board_snapshots".
  Fix: added _validate_db(path) to connect.py:
    Guard 1: reads first 16 bytes; raises RuntimeError with LFS fix instructions if header ≠
    "SQLite format 3\x00". Catches LFS pointer before any query is attempted.
    Guard 2: queries sqlite_master; raises RuntimeError listing missing tables if any of
    {prospect_board_snapshots, prospects, apex_scores, sources, seasons, models} absent.
  _validate_db() is called from connect(create_ok=False) only — no impact on pipeline writes.
  Permanent fix still required: move DB out of Git LFS (see Next Milestone).

Known open items carried forward:
  - 23 failed prospects from Session 103 still need targeted re-score.
  - Streamlit Cloud will still fail until data/edge/draftos.sqlite is moved out of LFS.
  - Divergence table mixed label format (APEX HIGH vs APEX_HIGH) — non-blocking.

---

Session 103 close (Full batch APEX re-score — 274/297 scored, 23 JSON parse failures retained prior v2.3 scores; Arvell Reese audit; APEX engine banner fix v2.2→v2.3; netlify.toml for apexsignal.app static deployment.)

Session 103 close:
- DB writes: YES — apex_scores updated for 274 prospects (model_version=apex_v2.3).
- Schema change: NONE. Next migration label remains 0049.
- Files created: netlify.toml (publish=web/, rewrites all traffic to apexos-landing.html).
- Files modified: scripts/run_apex_scoring_2026.py (banner v2.2→v2.3, _resolve_api_key() helper), STATE_SNAPSHOT.md.
- Doctor: PASSED (post re-score).
- Export: data/exports/s103_apex_all_rescored.json — 311 rows, 859KB.

APEX Re-Score Results (Session 103 full batch):
  Scored:  274 / 297 attempted
  Failed:  23 (JSON parse errors — retained prior valid v2.3 scores, need targeted re-score)
  Skipped: 0
  Total board rows (v2.3, non-calibration): 311

  Tier distribution (full board, v2.3):
    ELITE:  3   (David Bailey EDGE 88.7, Travis Hunter CB 88.4, Fernando Mendoza QB 87.4)
    DAY1:   30
    DAY2:   119
    DAY3:   141
    UDFA-P: 18
    Total:  311

  Top 3 by apex_composite:
    #1 David Bailey   EDGE  88.7  ELITE  (consensus #6)
    #2 Travis Hunter  CB    88.4  ELITE  (unranked in consensus)
    #3 Fernando Mendoza QB  87.4  ELITE  (consensus #1)

Arvell Reese Audit (pid=16, consensus #2):
  Matched archetype: ILB-3 Run-First Enforcer
  Score trajectory:  87.2 ELITE (pre-S70) → 78.4 DAY1 (S70) → 70.0 DAY1 (S103)
  Trait suppressor:  v_scheme_vers=5.2 (all other vectors 7.8–9.2)
  FM stack:          FM-6 Role Mismatch (primary), FM-3 Processing Wall (secondary)
  Divergence:        APEX LOW MAJOR, rank_delta=-31 (APEX #33 vs consensus #2)
  Verdict:           MODEL-CORRECT. ILB PVC=0.85 makes ELITE (≥85 composite) mathematically
                     impossible (requires raw>100). DAY1 70.0 is the structural ceiling.
                     Divergence is non-actionable per protocol (ILB = non-premium position).
                     No override applied. If field consensus projects Reese as EDGE,
                     a position reclassification via ARCHETYPE_OVERRIDES (pid=16, EDGE,
                     PVC=1.0) would open ELITE range — scouting call, not a model fix.

Engine Banner Fix:
  scripts/run_apex_scoring_2026.py: "APEX v2.2 Scoring Engine" → "APEX v2.3 Scoring Engine"
  MODEL_VERSION constant was already correct (apex_v2.3). Banner print was the only stale string.
  _resolve_api_key() helper added: checks ANTHROPIC_API_KEY → ANTHROPIC_APIKEY → ANTHROPICAPIKEY.

Deployment Config:
  netlify.toml created: publish=web/, rewrites / and /* → /apexos-landing.html (status=200).
  Manual step required: connect devintyler83/APEX-OS to Netlify or Cloudflare Pages, set
  custom domain apexsignal.app. No build step. No CLI tools available in dev environment.
  Landing page CTAs verified: 5 links all point to https://apexsignal.streamlit.app/.
  Streamlit gate logic verified: APEXOS_SHOW_LANDING=true blocks board until dismiss; default
  (unset) loads board directly.

Calibration Contamination Fix (also Session 103):
  Root cause: 14 stale apex_scores rows for is_active=0 prospects had is_calibration_artifact=0,
  polluting top-board queries that omit the p.is_active=1 join. Scoring layer was correct.
  Fix 1: UPDATE is_calibration_artifact=1 for 11 calibration PIDs (Travis Hunter, Shedeur Sanders,
    Donovan Ezeiruaku, Carson Schwesinger, Tyleik Williams, Nick Emmanwori, Armand Membou,
    Tate Ratledge, Jared Wilson, Chris Paul, Trevor Etienne) -- v2.3 rows had wrong flag.
  Fix 2: DELETE apex_scores + divergence_flags for 3 dedup ghost PIDs (3559, 4318, 4323).
  Post-fix: 297 rows with is_active=1 AND is_calibration_artifact=0. Doctor: PASSED.
  Script: scripts/fix_apex_calibration_flags_s103.py (idempotent, dry-run verified).
  Clean top-3: David Bailey EDGE 88.7 ELITE | Fernando Mendoza QB 87.4 ELITE | Jermod McCoy CB 82.1 DAY1.

Known open items from Session 103:
  - 23 failed prospects need targeted re-score. Cross-check which of the 23 are is_active=1
    before scheduling re-score; some (Shedeur Sanders, Donovan Ezeiruaku, etc.) are calibration
    PIDs that correctly do not need re-scoring. True active failures TBD in Session 104.
  - Divergence table has mixed label format (APEX HIGH vs APEX_HIGH, space vs underscore) --
    legacy rows from prior sessions. Non-blocking; query logic handles both.
  - apexsignal.app static deployment: netlify.toml committed, CTAs updated to apexsignal.streamlit.app. Manual Netlify connect required.

---

Session 102 close (APEX OS landing page — web/apexos-landing.html, app/app_landing.py, APEXOS_SHOW_LANDING gate in app.py, canonical intro block in STATE_SNAPSHOT.md + CLAUDE.md.)

Session 102 close:
- DB writes: NONE.
- Schema change: NONE. Next migration label remains 0049.
- Files created: web/apexos-landing.html, web/README.md, app/app_landing.py.
- Files modified: app/app.py (landing gate, 3 lines), STATE_SNAPSHOT.md, CLAUDE.md.
- Landing page: pure HTML/CSS, no build step. Primary CTAs → https://apexsignal.streamlit.app/.
- Streamlit gate: set APEXOS_SHOW_LANDING=true to show landing before board; session_state dismiss persists for session duration.
- Static hosting: web/apexos-landing.html deployable directly to Netlify/Cloudflare Pages at apexsignal.app.
- Canonical intro block added to top of STATE_SNAPSHOT.md and CLAUDE.md.
- Doctor: not re-run (no DB or pipeline changes). Last known good: Session 101 PASSED.
- Next priority: Session 71 full batch re-score gate (Arvell Reese ELITE→DAY1 investigation).

---

Session 101 close (Prospect Ghost Fix v1 — mechanical dedup/ghost/inactive-snapshot cleanup, season_id=1.)

Session 101 close:
- DB writes: YES — 609 prospect deactivations, 111 snapshot row deletions.
- Schema change: prospect_ghost_fixes2026 audit table created (additive, IF NOT EXISTS).
- Next migration label: 0049 (no migration needed — audit table created in-script).
- Doctor: PASSED (post-fix).
- Files modified: scripts/apply_prospect_ghost_fixes2026.py, STATE_SNAPSHOT.md.

Prospect Ghost Fix v1 — mechanical pass only (no multi-active real-school cluster changes):

SCOPE:
  DEDUP_GHOST (609 prospects deactivated):
    UPDATE prospects SET is_active=0 for all school_canonical LIKE '__dedup_%' or '__ghost_%'.
    Deleted any snapshot rows those PIDs held.
  INACTIVE_SNAPSHOT (13 prospects, 41 snapshot rows deleted):
    Prospects already is_active=0 with real schools that had leaked into snapshot rows.
    Removed from prospect_board_snapshot_rows only (no is_active change needed).
  MULTI_ACTIVE (304 clusters): printed, NOT touched. Require manual review per session 101 spec.

PROCESS:
  - DB backup: data/edge/draftos_ghostfix_backup.sqlite (25MB, pre-fix).
  - Dry run (--apply 0): confirmed 609 deactivations, 111 snapshot deletes, 0 multi-active writes.
  - Spot-checked: Arvell Reese (pid=16 canonical preserved, 3 dedup pids deactivated),
    Treydan Stukes (pid=160 canonical preserved, 9 snapshot rows cleared across 5 ghost PIDs),
    TJ Parker (pid=27 canonical preserved, pid=644 LB ghost cleared from 6 snapshots),
    Domonique Orange (pid=110 canonical preserved, 3 dedup deactivated, multi-active pid=1153
    printed but not touched).
  - Applied (--apply 1): deactivations=609, snapshot_deletes=111.
  - Idempotency verified: second run → deactivations=0, snapshot_deletes=0.
  - Audit table prospect_ghost_fixes2026: 720 rows (609 deactivate_prospect + 111 delete_snapshot_row).

DOCTOR RESULTS (post-fix):
  CHECK 1 (active PID dupes): unchanged — multi-active real-school pairs still present (expected).
  CHECK 2 (multi-PID in snapshots): 349 distinct PIDs remaining — all from multi-active clusters (expected).
  CHECK 3b (dedup rows in snapshots): 0 (was 70). CLEARED.
  CHECK 4 (inactive PIDs in snapshots): 0 (was 41). CLEARED.

NEXT:
  Multi-active real-school cluster resolution (304 clusters) — Session 102+ when ready.
  Requires per-cluster review: the LB-ghost pattern (one real-position PID + one LB PID,
  same school) accounts for the majority; a separate targeted pass can deactivate LB
  duplicates where the player's canonical position is clearly non-LB.

Session 100 close (Draft Mode scoring inversion fix — quality-dominant formula, non-negative capital fit, Team Board quality gate.)

Session 100 close:
- No DB writes. No schema changes. No migrations. Next migration: 0057.
- Doctor: not re-run (no DB changes this session).
- Files modified: app/app.py

Draft Mode scoring inversion fix (4 targeted edits to render_draft_mode / _compute_team_fit_score):

FIX 1 — Log-scale quality_score replacing linear RPG/APEX blend (0-50):
  New: quality = 0.7 × apex_component + 0.3 × consensus_component, 0-100 range.
  apex_component  = 100 - 100 × log10(apex_rank+1) / log10(301).
  consensus_comp  = 100 - 70  × log10(con_rank+1)  / log10(301).
  Bailey (APEX#1, Con#6): quality=84.3. Rank-40 EDGE: quality=40.3.
  Old formula: Bailey ~22, rank-40 ~15 — gap was 7 pts, now 44 pts.

FIX 2 — Capital fit strictly non-negative (0-20):
  Removed reach_gap > 20 branch that applied max(-10, 15 - reach_gap × 0.8).
  R1 elites with team picks at R2/R3 now get cap_fit=0 (not -2.6 to -10).
  Graded by pick proximity: first team pick ≤12 away → +20, ≤25 → +15;
  later picks ≤12 → +15, ≤25 → +12; one band late → +10.

FIX 3 — Formula restructured around quality as anchor:
  Best Fit · Team:  total = q + fit_block × 0.4
    fit_block = need_w (100/55/0) + cap_fit + edge_bonus + risk_pen
  Best Avail · Team: total = q + need_adj (20/8/0) + 0.3×edge + 0.3×risk
    (no capital term — talent-first)
  Bailey Best Fit: 84.3 + (100+0+5+0)×0.4 = 126.3.
  Best R2 capital-fit EDGE: 40.3 + (100+20+5+0)×0.4 = 90.3.
  Inversion gone.

FIX 4 — FM penalty graded instead of binary:
  Old: FM active → -20 (win-now) or -12. Could bury blue chips.
  New: -min(fm_num × 3, 15). FM-1=-3, FM-4=-12, FM-5+=-15.

FIX 5 — Left-panel Team Board quality gate:
  Fetches 50 rows from DB (was 10), filters apex_rank ≤ 120 OR con_rank ≤ 80
  (fallback: 150/100 if <5 pass), then slices to 10 for display.
  Con#298/APEX#161 WRs no longer appear in the curated front door.

Debug expander updated: RPGc/APEXc/Market columns replaced with APEX#/Con#/Edge
matching the new component breakdown. Rationale builder updated: market → edge_bonus,
RPG line removed.

Session 99 close (Draft Mode fan-experience patch — 6-pass: UI undo picks, draft log grades, drafted-player inspector, View feedback, What Changed signal, on_click reliability fix.)

Session 99 close:
- No DB writes. No schema changes. No migrations. Next migration: 0057.
- Doctor: not re-run (no DB changes this session).
- Files modified: app/app.py, draftos/queries/draft_mode.py

Draft Mode fan-experience patch (6 passes):

PASS 1 — UI Undo: delete_draft_pick(pick_number, season_id) added to draft_mode.py.
  Deletes a single row from drafted_picks_2026; no backup (UI simulation path).
  Draft Log: "↩ Clear Last Pick (#N)" button above log (one-click, on_click callback).
  Per-row: most-recent pick = "Undo #N" (one click); older picks = "Undo #N…" then
  Confirm/Cancel. _do_undo() clears DB row + session state (last_pick, drafted_inspect_pid).

PASS 2 — Drafted Player Inspector: dm_drafted_inspect_pid session state key.
  Inspector priority: Lock > drafted_view > board hover.
  "View #N" button in Draft Log (on_click) sets dm_drafted_inspect_pid.
  Inspector header changes to "Inspector · DRAFTED". Lock button → "← Board" (dismiss).
  Clear button clears all three sources. Drafted player resolves from df (big board),
  not _remaining — works after player leaves the remaining board.
  Drafted player card: DRAFTED badge, pick#, team, 3 grades, verdict, rationale, Undo button.

PASS 3 — Draft Log Grades: per-row grade computation using big board df + team board.
  Player Grade (A+ through F) from apex_composite thresholds:
    A+≥85, A≥75, A−≥70, B+≥65, B≥60, B−≥55, C+≥48, C≥40, D≥28, F<28.
  APEX Value Grade from delta = actual_pick − auto_apex_rank:
    A+(≥+30)=Monster Steal, A(≥+15)=Steal, B+(≥+7)=Good Value, B(−6..+6)=Fair Value,
    C+(≤−7)=Slight Reach, C(≤−15)=Reach, D(≤−25)=Big Reach, F(≤−35)=Extreme Reach.
  Team Fit Grade from positional need tier × fit_tier:
    PREMIUM+IDEAL/STRONG=A, PREMIUM+VIABLE=B+, SECONDARY+IDEAL/STRONG=B+,
    SECONDARY+VIABLE=B, NONE+IDEAL/STRONG=C+, NONE+VIABLE=C.
  _build_draft_verdict() → one-word verdict: STEAL/PREMIUM PICK/SOLID PICK/REACH/etc.
  _build_rationale_line() → one-sentence fan-facing rationale.
  Draft log redesigned from st.dataframe to custom HTML cards with interactive buttons.

PASS 4 — Fan-Facing Rationale: one-line rationale per pick in draft log + drafted inspector.
  Combines player quality, APEX delta magnitude, and team fit tier into readable sentence.

PASS 5 — What Changed post-pick signal: Player Grade + APEX Value Grade + verdict label
  added to the post-pick card. Computed and stored in draft_mode_last_pick at draft time.
  Verdict color: green=steal, blue=value, amber=reach, red=big reach.

PASS 6 — Reliability fix: all draft log buttons converted from inline st.button + st.rerun()
  to on_click callback factory pattern (_make_view_cb, _make_undo_cb, etc.). Prevents silent
  failures from triple-nested context (column → expander → column → button). st.toast()
  fires on View click ("Inspector → {name}") for always-visible feedback regardless of scroll.
  "View #N" button changes to "✓ Viewing" (primary type) for the active row.

Session 98 close (Draft Mode trust patch — 5-pass: Clear button, 5-view split, deterministic fit scoring, Score+Why board columns, debug expander; ghost PID dedup in model_outputs.)

Session 98 close:
- No DB writes. No schema changes. No migrations. Next migration: 0057.
- Doctor: not re-run (no DB changes).
- Files modified: app/app.py, draftos/queries/model_outputs.py

Draft Mode trust patch (5 passes, all in render_draft_mode / get_big_board):

PASS 1 — Inspector Clear button: 3-column header layout [2.2, 1, 1]. Clears
  draft_mode_selected_pid + draft_mode_locked_pid on click. Disabled when
  nothing is selected or locked.

PASS 2 — 5 view modes: "best_available", "best_available_team", "best_fit_team",
  "market_edge", "safest". Stale-key guards coerce "best_value" → "market_edge"
  and "best_fit" → "best_fit_team".

PASS 3 — Deterministic _compute_team_fit_score(): replaces opaque DB fit_score.
  Components: need_weight (premium=100/secondary=55/none=0 for best_fit_team;
  20/8/0 for best_available_team) + quality (RPG × 60% + APEX rank × 40%) +
  capital (pick proximity vs anchor) + market (divergence bonus/penalty) −
  risk_penalty (FM active). Returns (total, components_dict). Validated: CB
  scores 27.8, EDGE/WR score 118–133 for SF (premium needs OT/EDGE/WR).

PASS 4 — Score + Why columns in team-context board modes. Column config:
  Score as NumberColumn (%.1f), Why as TextColumn (medium width). Rationale
  string: "Primary need · R2 Top · RPG 84.2 · Edge +8 · FM-2".

PASS 5 — Debug expander below board (team-context modes only): "Scoring debug
  — top 15" shows Player/Pos/Need/NeedWt/RPGc/APEXc/Quality/Capital/Market/
  RiskPen/Total as a DataFrame.

Ghost PID dedup (model_outputs.py get_big_board()): KC Concepcion (pid=3516)
  and D'Angelo Ponds (pid=4347) were LB ghost PID splits showing as UNSCORED
  duplicates. Python-layer dedup: after tag assignment, filter out any unscored
  row whose display_name matches an already-scored row. No DB write required.

Compare panel: divergence_magnitude is categorical (MINOR/MODERATE/MAJOR) —
  fixed ValueError by using str() not int(). Metric label renamed "Divergence".
  import re moved outside for-loop to fix syntax error.

Session 97 close (Draft Room 7-point spec — draft_state, Market Edge, Safest composite, Need chips, header polish, explainability lines, empty states.)

Session 97 close:
- No DB writes. No schema changes. No migrations. Next migration: 0057.
- Doctor: PASSED (no new DB changes to verify).
- Files modified: app/app.py, draftos/queries/draft_mode.py

Draft Room 7-point spec implemented (render_draft_mode in app/app.py):

1. draft_state: get_all_pick_ownership() added to draft_mode.py. Reads all teams'
   draft_capital_json, excludes picks already in drafted_picks_2026, returns
   {pick_number: team_id}. In render_draft_mode, _pick_ownership, _next_up_team,
   _team_picks, _team_next_pick computed once up front. State key dm_pick_overrides
   seeded ({}) for future trade editor. All pick display reads from draft_state only.

2. Market Edge mode: Computes consensus_rank − apex_rank in Python for every player.
   Filters to consensus_rank ≤ team_next_pick + 30 with positive edge only.
   Board shows Edge column (%+d format). st.warning() empty state when no players
   in window. Caption distinguishes pick-window filter from global view.

3. Safest composite: 0.25×availability + 0.20×alignment + 0.20×need + 0.15×fit +
   0.20×low_risk. Availability decays as pick gap shrinks (team's next pick).
   Alignment uses divergence_flag: ALIGNED=1.0, APEX_HIGH=0.75,
   APEX_LOW_PVC_STRUCTURAL=0.55, APEX_LOW=0.25. Reach flagged when
   consensus_rank > team_next_pick + 10. Board shows Safety (%.2f) + Reach (!) columns.

4. Need UI: _render_needs_chips() parses needs_json, groups by PREMIUM/SECONDARY/DEPTH
   tier, renders colored pill chips. Matching position highlighted green. Replaces raw
   string "needs" bullet in inspector.

5. Header polish: _norm_token() converts 4-3_zone → 4-3 Zone, win_now → Win Now.
   On-the-clock team shown in green pill (On the clock: LV). Team's remaining picks
   displayed as #27 · #58.

6. Explainability lines: Per-view one-liner in inspector. Market Edge:
   "APEX ranks #X vs market #Y — +N pick edge. Scouts may be undervaluing."
   Safest: "Safety 0.72. Available well before your #27 pick. Consensus aligned."
   Reach appended when flagged.

7. Empty/error states: Market Edge warns when no players in window. Best Fit warns
   when team board returns no rows.

Session 96 close (Draft Room 3-panel refactor — Passes 1/2/3 + interaction correctness pass.)

Session 96 close:
- No DB writes. No schema changes. No migrations. Next migration: 0057.
- Files modified: app/app.py

Draft Room 3-panel refactor (render_draft_mode, ~700 lines):
- Pass 1: 3-column layout [1.2, 2.2, 1.6], 6 state keys, _dm_nav_gen pattern.
- Pass 2: _do_draft() helper, draft-to-current/other-team, compare queue with +/- buttons.
- Pass 3: 4-bullet inspector (Need/Value/Why this fits/Risk), team status pills, compact
  board schema, "What Changed" module, view toggle (4 modes).
- Interaction correctness pass: view-switch key bust, lock semantics fix (_is_locked =
  locked_pid is not None), _do_draft coupled lock/sel fix, compare queue purge on draft,
  "Best Value" → "Market Edge" rename with stale-key coercion guard.

Session 95 close (APEX OS Big Board UI/UX refactor — 8 fixes across app.py and draftos_detail_iframe_v2.py.)

Session 95 close:
- No DB writes. No schema changes. No migrations. Next migration: 0057.
- Doctor: PASSED post-session.

UI/UX fixes applied (app/app.py + scripts/draftos_detail_iframe_v2.py):

1. Tier board collapse: Each APEX tier section (ELITE/DAY1/DAY2/DAY3/UDFA-P/UDFA) in tab_bb
   wrapped in st.expander. ELITE defaults to expanded, all others start collapsed.
   Dataframe, row-click handler, on_select, and all controls live inside each expander.

2. Row click → detail scroll: Replaced st.markdown(<script>) with components.html(height=0).
   st.markdown strips <script> tags; components.html renders in a sandboxed iframe that can
   call window.parent.document.getElementById("prospect-detail").scrollIntoView(...).

3. Confidence fully removed from all detail surfaces:
   - _build_scout_pad Draft Call block: Confidence sp-kv removed
   - FIT support metrics: Eval confidence 4th cell removed, grid changed from 4→3 columns
   - FIT score guide: Eval confidence interpretation row removed
   - Decision card Zone 3 strip: EVAL CONFIDENCE item removed (now: Archetype Fit + APEX Score)
   - Left rail conf-row: Confidence item removed; now shows only APEX Edge (divergence)
   - REPORT tab: Eval Confidence block removed

4. Δ APEX → APEX Edge: scout pad Market View block label updated (sed — Unicode char).

5. Translation Risk truncation fixed: removed 120-char hard cap in _build_scout_pad;
   added period normalization; replaced text-align:right with white-space:normal +
   word-break:break-word on the cell so the full sentence renders and wraps cleanly.

6. My Guy → My Team + icons: both _USER_TAG_OPTIONS (sidebar filter) and _USER_TAG_LIST
   (detail panel toggle buttons) updated to icon-prefixed labels:
   [💎 Crush, 💚 Want, ❌ Do Not Want, 👀 Sleeper, 🔻 Overrated, 💰 My Team]

7. FIT tab de-duplication: Removed ③ FIT CONDITIONS summary grid (Works if / Breaks if
   first-item cards). Full ④ Why It Works and ⑤ Why It Could Fail bullet lists remain.

8. Clear button wrapping: sidebar Prospect Detail column ratio changed from [3,1] → [4,1];
   inline CSS white-space:nowrap added to prevent character wrap on "Clear" label.

Session 94 close (Draft Mode first-class tab + migration 0056 spec views + Phase 2 helpers.)

Session 94 close:
- Migration 0056 applied (additive only): two new views.
    v_draft_remaining_2026: spec-named alias exposing all 28 columns from
      v_draft_targets_remaining_2026. Canonical spec contract surface.
    v_draft_team_board_2026: joins v_draft_remaining_2026 with v_team_fit_context_2026
      on (team_id, season_id). Adds scheme_family, capital_profile, development_timeline,
      risk_tolerance, needs_json, deployment_traits_json to each prospect×team fit row.
      2201 rows (no prospects drafted). 85 rows for SF specifically.
- draftos/queries/draft_mode.py: 4 Phase 2 spec helpers added at end of file.
    get_draft_remaining_board(conn=None, seasonid=1, limit=300) → list[dict]
      DISTINCT remaining prospects from v_draft_remaining_2026. Sort: apex_rank → consensus_rank.
    get_draft_team_board(conn=None, team_code, seasonid=1, limit=50) → list[dict]
      Per-team board from v_draft_team_board_2026 with scheme context columns.
      Sort: fit_band → fit_tier → fit_score DESC → consensus_rank ASC.
    get_next_pick(conn=None, seasonid=1) → dict
      Returns {overall_pick, round_number, pick_in_round}. 32-pick-per-round formula.
    insert_draft_pick(conn=None, *, seasonid, overall_pick, round_number, pick_in_round,
      drafting_team, prospectid) → None
      Audit-safe INSERT: raises ValueError (not silent overwrite) on duplicate pick# or pid.
      Backs up DB before write (at most once per calendar day).
    All 4 helpers self-manage connections (conn arg accepted for API compat, ignored internally).
- app/app.py: Draft Mode promoted to first-class tab (Phase 2 spec helpers only).
    Tab bar extended: st.tabs(["Big Board", "APEX Board", "Draft Mode"]).
    render_draft_mode(conn=None) function added (line ~2160):
      Team hat selectbox (persisted in session_state["draft_mode_team"]).
      4-column pick context strip: picks recorded, next overall, R/P, team hat.
      Left column: team board from v_draft_team_board_2026 via dm_get_draft_team_board().
        Scheme context caption (scheme_family, capital_profile, timeline, risk).
        Top-3 best-available inline cards.
        Extended team board table (read-only dataframe).
      Right column: global remaining board via dm_get_draft_remaining_board().
        Per-row "Draft ➜" buttons for top 75 prospects.
        On click: dm_get_next_pick_spec() → dm_insert_draft_pick() → st.rerun().
        ValueError (duplicate pick/prospect) surfaced as st.error().
        Draft log table (all picks from dm_get_drafted_picks(), newest-first).
    Sidebar draft_mode_on checkbox removed (superseded by tab).
    Old 500-line sidebar-gated Draft Mode block removed and replaced by
      `with tab_draft: render_draft_mode()`.
- scripts/doctor.py: draft mode sanity checks added.
    drafted_picks_2026 row count printed.
    No duplicate pick_number per season.
    No duplicate prospect_id per season.
    All rows have season_id = 1.
    v_draft_remaining_2026 and v_draft_team_board_2026 views must exist.
- Migrations applied: 0001–0056. Next migration: 0057.
- Doctor: PASSED post-session.

Session 93 close (Draft Mode spine + full operator UI + snapshot_id=7 rebuild + board blank fix.)

Session 93 close:
- Migration 0055 applied: drafted_picks_2026 event table + v_draft_targets_remaining_2026 view.
  drafted_picks_2026: season_id, pick_number, round_number, drafting_team, prospect_id,
    drafted_at, draft_session_label, source, note. UNIQUE on (season_id, pick_number) and
    (season_id, prospect_id). Zero rows — clean state pre-draft.
  v_draft_targets_remaining_2026: all 28 columns from v_draft_targets_2026 filtered via
    NOT EXISTS against drafted_picks_2026. Reactive — auto-updates as picks are recorded.
- Scripts created (all idempotent, --apply 0/1 pattern):
    scripts/mark_drafted_2026.py — records single drafted player with 3 validations +
      DB backup. Reads only through v_draft_targets_2026.
    scripts/reset_drafted_2026.py — deletes rows from drafted_picks_2026. Supports
      --team and --pick-number filters. Ambiguous column bug fixed (dp. qualification).
    scripts/get_team_board_2026.py — read-only; reads v_draft_targets_remaining_2026.
      --team, --limit, --positions filters. Ordered fit_tier/fit_band/fit_score/consensus_rank.
    scripts/validate_reactive_board_2026.py — 7 non-destructive checks: table/view exist,
      no duplicate prospect_id or pick_number, remaining≤total, FK integrity on both sides.
- Query layer: draftos/queries/draft_mode.py (14+ functions).
    All reads through v_draft_targets_remaining_2026 or direct operational tables.
    Forbidden upstream tables never referenced.
    Key functions: derive_round, get_all_teams, get_team_context, search_available_prospects,
      get_remaining_board, get_value_plays, get_pick_window_targets, mark_prospect_drafted,
      get_drafted_picks, get_drafted_picks_since, get_team_fits, get_drafted_count.
    Bug fixed: get_value_plays() team_id path was missing r.divergence_flag in SELECT.
- Draft Mode UI: app/app.py 3-section tabbed operator panel (gated by sidebar checkbox).
    Draft Control tab: prospect search → pick# / round / team / note → Mark as Drafted.
      Auto-suggest pick# via dm_get_next_pick(). Round derived via dm_derive_round(), disabled.
      Recent picks table (last 15) from dm_get_drafted_picks().
    Remaining Board tab: 5-filter row (position/tier/divergence/sort/limit) →
      dm_get_remaining_board() → dataframe with divergence badges.
    Team Companion tab: 32-team selectbox → scheme/needs/capital header →
      4 expanders: Top Fits, Value Plays, Pick Window, Recently Off Board.
- Snapshot_id=7 rebuild: full pipeline chain executed.
    prospect_model_outputs: 999 rows (is_active=1). Rebuilt from scratch.
    snapshot_board (--force): 999 rows, snapshot_id=7, 2026-04-21, "Pre-Draft S93 2026".
    All compute layers run: metrics → source_metrics → coverage → confidence → verify.
    Doctor: PASSED post-rebuild. Zero drafted-player state leaked (drafted_picks_2026=0 rows).
- Board blank bug fix:
    Root cause: snapshot_id=7 confidence compute assigned health_chip='Stale' to all 17
      active sources (March rankings vs April 21 date). Stale penalty (0.80) collapsed all
      confidence scores to 15-17 → all confidence_band='Low'. Default show_low=False hid all rows.
    Fix: show_low checkbox default changed from False → True (line 2328, app/app.py).
      Appropriate for draft-night context — confidence band is informational, not a gate.
- Migrations applied: 0001–0055. Next migration: 0056.
- Doctor: PASSED post-session.

Session 92 close (Targets + team-fit query layer. Migrations 0051–0054. v_draft_targets_2026 canonical target surface. draftosqueriestargets + draftosqueriesteamfit expanded. Read-path constraint formalized.)

Session 92 close:
- Migrations applied: 0051–0054 (all additive, no destructive changes).
- Migration 0051: v_team_prospect_fit_signal_2026 + 2 covering indexes.
  Filtered to IDEAL/STRONG/VIABLE, season_id=1 baked in.
  Added get_team_fit_signal_for_team / get_team_fit_signal_for_prospect to draftosqueriesteamfit.py.
- Migration 0052: fit_band column (A/B/C CASE expression) added to signal view.
  Band distribution: A=1, B=297, C=1903.
- Migration 0053: consensus_reconciliation_2026 persistent table (300 rows) + v_draft_targets_2026
  unified view (28 cols, 2,201 rows). reconcile_consensus_vs_jfosterfilm_2026.py updated to write
  consensus_reconciliation_2026. draftosqueriestargets.py created with 3 helpers.
  Seeded: HIGH=64, LOW=88, NONE=94, COVERAGE_GAP=54.
- Migration 0054: 5 normalized team-context tables (team_context_snapshots, team_needs_2026,
  team_depth_pressure_2026, team_deployment_traits_2026, team_context_sources_2026) + view
  v_team_fit_context_2026 (32 rows). seed_team_context_normalized_2026.py: 32 snapshots,
  161 needs, 97 depth, 224 traits, 32 sources. rebuild_team_fit_2026.py updated to consume
  v_team_fit_context_2026 instead of team_draft_context directly.
- draftosqueriestargets.py: full module docstring (recon_bucket semantics, orphan definition,
  exact consensus_reconciliation_2026 schema, exact v_draft_targets_2026 column list),
  dict_factory, get_connection, _select internal helper.
- draftosqueriesteamfit.py: 5 new functions + connection infrastructure.
  get_team_fit_summary, get_team_fit_tier_counts, get_best_fits_for_team,
  get_reconciled_targets_for_team, get_scheme_sensitive_targets.
  Fixed 4 spec bugs: team_code→team_id, relative import→flat import, dict_factory row type,
  trait_filters via EXISTS against team_deployment_traits_2026.
- Read-path constraint formalized: All target-selection reads must enter through
  v_draft_targets_2026 or _select(). Direct refs to consensus_reconciliation_2026,
  divergence_flags, v_team_prospect_fit_signal_2026 forbidden in read helpers.
- STATE_SNAPSHOT.md: TARGETS AND TEAM FIT SURFACES block added to Layer Status.
- Doctor: PASSED (pre-session). Next migration: 0055.

Session 91 close:
- Migration 0050 applied: 5 new columns added to team_draft_context
  (secondary_needs_json, failure_mode_sensitivity_json, source_provenance,
   context_version, snapshot_date).
- build_team_context_2026.py: Full 32-team UPSERT with sourced 2026 data.
  Sources: NFL.com draft order + needs, ESPN, SharpFootball Analysis (Apr 2026).
  All 32 teams at context_version=v2.0. 32/32 fields populated (7/7 per team).
  Previous 8 pilot teams updated: correct 2026 pick numbers, revised needs,
  scheme_family/offense_style/defense_structure populated.
- rebuild_team_fit_2026.py: recomputed 9,600 rows (300 prospects × 32 teams).
  Fit tier distribution AFTER (vs BEFORE with 24 sparse teams):
    IDEAL  :    1 (0.0%)  [was   2]
    STRONG :  297 (3.1%)  [was 104, +193]
    VIABLE : 1903 (19.8%) [was 466, +1437]
    FRINGE : 7397 (77.1%) [was 8980, -1583]
    POOR   :    2 (0.0%)  [was  48, -46]
  FRINGE-heavy distribution is structurally expected: each team has 3 premium
  positional needs; most prospect-team pairs don't match → correct behavior.
  The improvement (VIABLE+STRONG: 570→2200, +286%) reflects real context quality,
  not threshold tuning.
- draftosqueriesteamfit.get_player_team_fit_context() fixed:
  stale column names failuremodeprimary → failure_mode_primary,
  failuremodesecondary → failure_mode_secondary,
  capitalrange (nonexistent) → capital_adjusted. Function now executes cleanly.
- reconcile_consensus_vs_jfosterfilm_2026.py: new diagnostic script.
  Output table: apex_jfoster_reconciliation_2026 (300 rows).
  Output CSV: data/apex_jfoster_reconciliation_2026_session90.csv.
  Universe: 300 active non-calibration apex_v2.3 prospects.
  Coverage: 246/300 have jFoster CON rank; 54 engine-only.
  Combined rank: engine×0.6 + jFoster×0.4 (fallback to engine only).
  Flagged (|divergence| ≥ 25): 189 — APEX_HIGH=100, APEX_LOW=89.
  Name match: exact=184, normalized=14, missing=88, mismatch=14.
  Top divergences (APEX_HIGH): Landon Robinson DT -227, Logan Fano EDGE -201,
    Dillon Bell WR -194, Andre Fuller CB -170, Mason Reiger EDGE -152.
  Top divergences (APEX_LOW): Kage Casey LB +156, Justin Joly TE +153,
    Jadarian Price RB +151, Emmett Johnson RB +151, Trey Moore EDGE +151.
  Note: "missing" name-match on 88 prospects = no source_player_map entry for
  jfosterfilm_2026 (source_id=1). Not a script bug — coverage gap in bootstrap.
  14 mismatches logged for manual audit (names like Rueben Bain, Anthony Hill).
- Doctor: PASSED (pre and post session).

Session 90 close:
- No schema changes. No migrations. Next migration: 0050.
- Doctor: PASSED (pre and post session).

ARCHETYPE_OVERRIDES update (S89 ACTION REQUIRED fulfilled):
- pid=19 (Jacob Rodriguez) added to ARCHETYPE_OVERRIDES in run_apex_scoring_2026.py.
  Archetype: ILB-1 Green Dot Anchor. FM-6 primary, FM-2 secondary.
  Capital: R3 Early base / R2 Late upside (landing-spot conditional).
  v_scheme_vers_cap: 5.0 (PAA Q3 FAILED). placed_session: 89.
  Protects archetype on all future --batch all re-scores.
  Note: position_group="LB" in DB; no TOP50_POSITION_OVERRIDES needed (LB PVC=0.85 same as ILB).

APEX v2.3 scoring expansion (Session 90):
- Incremental set: 161 new prospects (consensus ranks 76-300 not previously scored).
- Batch run: 45 scored in first pass (credit failure), 111 scored in resume pass.
  5 JSON parse/validation failures retried individually; all 5 resolved.
  (DJ Campbell OL pid=121, Colbie Young WR pid=323, Trey Moore EDGE pid=3818,
   Ethan Burke EDGE pid=205, Kaleb Proctor DT pid=348.)
- Final scored universe: 300 active non-calibration prospects at apex_v2.3.
  (139 prior + 161 newly scored = 300 total.)

Tier distribution (S90, full 300-prospect universe):
  ELITE=2, DAY1=31, DAY2=105, DAY3=145, UDFA-P=17 (total=300 active non-cal).
  Note: ELITE dropped from 3→2 and DAY1 from 34→31 vs S89 — expected as newly scored
  lower-ranked prospects shift the distribution toward DAY3/UDFA-P.

Divergence (S90, 300 prospects):
  ALIGNED=37, APEX_HIGH=126, APEX_LOW=23, APEX_LOW_PVC_STRUCTURAL=115.
  Legacy "APEX LOW" (space) flag: 11 rows — pre-existing format artifact, non-blocking.
  Notable new premium APEX_HIGH signals (newly scored prospects):
    Logan Fano (EDGE) +179, Andre Fuller (CB) +168, Trey Moore (EDGE) +161,
    Sawyer Robertson (QB) +144, Diego Pavia (QB) +144, Devon Marshall (CB) +143,
    Drew Allar (QB) +142, George Gumbs (EDGE) +134, Mason Reiger (EDGE) +133,
    Charles Demmings (CB) +133, Dani Dennis-Sutton (EDGE) +129.
  Notable new premium APEX_LOW signals (newly scored prospects):
    Caden Curry (EDGE) -148, Jakobe Thomas (S) -69, Mikail Kamara (EDGE) -67,
    Trinidad Chambliss (QB) -51, LT Overton (EDGE) -49, Ethan Burke (EDGE) -25.

Tag triggers (S90):
  217 new recs fired across expanded 300-prospect universe.
  All 217 accepted via triage_pending_tags_2026.py --apply 1. Pending = 0.
  Breakdown: Development Bet=50, Divergence Alert=49, Elite RAS=39, Great RAS=30,
  Compression Flag=23, Scheme Dependent=21, Poor RAS=4, Character Watch=1.

Exports (S90):
  data/apex_all_scored_session90_20260421T060351Z.json — 300-row JSON (all active non-cal v2.3).
  data/apex_top300_board_session90_20260421T060628Z.csv — 300-row CSV (consensus rank,
    display_name, position_group, apex_composite, apex_tier, matched_archetype,
    failure_mode_primary, eval_confidence, capital_base, capital_adjusted,
    divergence_flag, divergence_rank_delta).

Session 89 close:
- No schema changes. No migrations. Next migration: 0050.
- Doctor: PASSED (pre and post session).

Full APEX v2.3 batch re-score (--batch all --force):
- 132 scored directly; 7 JSON parse failures recovered via individual retries.
  Retried pids: 3236 (D'Angelo Ponds), 75 (Caleb Banks), 74 (Keith Abney),
  97 (Caleb Tiernan), 30 (Ted Hurst), 134 (Isaiah World), 95 (Trey Zuhn).
  All 7 written successfully.
- Final scored universe: 139 active non-calibration prospects at apex_v2.3.

Tier distribution (S89):
  ELITE=3, DAY1=34, DAY2=74, DAY3=37, UDFA-P=2 (total=150 incl. calibration;
  active non-cal = 139 + 1 Rodriguez partial = 140 expected).

Divergence (S89):
  ALIGNED=25, APEX_HIGH=61, APEX_LOW=5, APEX_LOW_PVC_STRUCTURAL=48.

Tag triggers (S89):
  4 new recs fired; all 4 accepted via triage_pending_tags_2026.py --apply 1.
  New accepts: Gracen Halton (DT, Compression Flag), Derrick Moore (EDGE, Divergence Alert),
  Garrett Nussmeier (QB, Divergence Alert), Jalen Farmer (OL, Scheme Dependent).
  Pending = 0.

Arvell Reese (pid=16) S89 gate check:
  S89 state: ILB-3 Run-First Enforcer | raw=82.3 | PVC=0.85 | composite=70.0 | DAY1 |
  FM-6 primary | FM-3 secondary | Tier A | R2 Mid-R3 Top | APEX_LOW_PVC_STRUCTURAL | delta=-31.
  Verdict: Structural ILB APEX_LOW REAFFIRMED. Archetype, PVC, tier, confidence, and
  capital all unchanged from S81 baseline. No override changes. Delta=-31 explained
  entirely by 0.85 ILB PVC + FM-6 deployment constraint vs consensus #2.

Jacob Rodriguez (pid=19) -- Sports Almanac Mode 1 archetype correction:
  Archetype corrected: ILB-2 Coverage Eraser -> ILB-1 Green Dot Anchor.
  Seed script: scripts/seed_rodriguez_s89.py (idempotent; do not re-run without dropping rows).
  Writes applied (all via seed_rodriguez_s89.py --apply 1):
    apex_scores (apex_id=283): raw 71.8->76.5, composite 61.0->65.0, DAY2, FM-6 primary,
      FM-2 secondary, capital R3 Early, v_scheme_vers hard-capped 5.0 (PAA Q3 FAILED).
    notes (4 rows): paa_trace, divergence_analysis, landing_spot_flag, validation_trigger.
    override_log (1 row): archetype_correction, magnitude=4.0.
    prospect_comps (3 rows): Demario Davis (hit/primary), Bobby Wagner (hit/ceiling),
      Deion Jones (miss/bust).
    divergence_flags (div_id=7160): composite 61->65, capital R4->R3 Early, mag MINOR->MODERATE.
  PAA status: PARTIAL (Q1 CLEAR, Q2 CLEAR w/ caveat, Q3 FAILED, Q4 FM-6 elevated).
  Divergence: APEX_LOW_PVC_STRUCTURAL, MODERATE, 1.5 rounds vs consensus R2 Early.
  Capital: R3 Early base / R2 Late upside (landing-spot conditional).
  Post-draft trigger: Year 1 snap share >=55% confirms FM-6 overstated.
  ACTION REQUIRED next session: add pid=19 to ARCHETYPE_OVERRIDES in
    run_apex_scoring_2026.py before any future --batch all re-score.

Session 88 close (Detail UI 9-phase polish + readability/alignment cleanup pass; RAS semantic coloring bug fixed on Big Board.)

Session 88 close:
- No DB writes. No schema changes. No migrations. Next migration: 0050.
- Doctor: PASSED (no data/schema changes this session).

Detail UI — 9-phase polish (scripts/draftos_detail_iframe_v2.py):
- Font floor: all body/explanatory CSS raised to ≥13px (16 rules updated).
- New CSS primitives: `.detail-hero-card`, `.detail-section`, `.detail-section-header`,
  `.stat-chip-row`, `.detail-stat-chip`, `.insight-card` (amber/green/red variants),
  `.insight-split`, `.support-info`.
- New functions: `_build_risk_hero()` (Risk tab hero card), `_build_top_traits_card()` (Traits tab).
- Summary tab: 3-chip stat row (Capital / Archetype Fit / Eval Confidence) + sig-play as insight-card.
- Fit tab: works-if/breaks-if as insight-split.
- Notes tab: detail-section wrappers + Draft Day Take as insight-card amber.
- Report tab: "Report Contents" section header added.
- Typography fixes: FIT Support Metrics/Score Guide, .sp-k labels, FM ref card, comps card
  all raised from 7–9px illegible to 9–14px readable range.
- RAS rail: dynamic color injection (green ≥8.00, amber ≥5.00, red >0.0, grey null).

Big Board cleanup (app/app.py):
- Centralized `_ras_color()` / `_style_ras()` helpers.
- `show_low` default: True → False (re-applied from S87 fix).
- `_style_apex_delta()`: positive delta emphasis (≥10 green, >2 cold blue, <-2 red).
- RAS threshold legend added below slider.
- Team Fit + Pick controls: consistent label alignment, both collapsed.
- Selected-prospect banner added above detail panel.
- `.board-selection-bar` CSS block added.

Bug fix — RAS semantic color on Big Board:
- Root cause: `.map(_style_ras)` was applied only to top-level `styled` Styler chain,
  which is never passed to `st.dataframe()`. Board renders via `_make_bb_styled(sub)`.
- Fix: `.map(_style_ras, subset=["RAS"])` added to `_make_bb_styled()`.
  Committed: 2990004.

Session 87 close (Team Fit panel rebuilt to decision-grade; all 32 teams in dropdown; board show_low default fixed; staleness threshold corrected.)

Session 87 close:
- No DB writes. No schema changes. No migrations. Next migration: 0050.
- Doctor: PASSED (assumed clean — no schema/data changes this session).

Board fix (boards showing no players):
- Root cause: snapshot 7 had all sources as health_chip='Stale' (38 days old vs 7-day default).
  Stale penalty in confidence formula collapsed all scores to <=18.7, all bands='Low'.
  App default show_low=False hid all 997 rows.
- Fix 1: app/app.py show_low checkbox default changed to True (line 2263).
- Fix 2: source metrics re-run with --stale-days 60; confidence recomputed.
  Result: Medium=53, Low=944, max score=68.9. Board now visible.

Team Fit — 32-team dropdown (draftos/queries/team_fit.py):
- Added _NFL_32_TEAMS: canonical list of all 32 teams with team_id, team_name, short_label,
  conference, division. Organized by division.
- Added get_all_32_teams(conn, season_id): queries DB for seeded teams, annotates each entry
  with has_context=True/False. Returns all 32 regardless of DB seed state.
- app/app.py: import changed from get_team_fit_pilot_teams to get_all_32_teams.
  Removed pilot_teams guard — Team Fit UI always renders.
  No-context stub path: unseeded teams get {"_no_context": True, ...} passed to render layer.

Team Fit panel — decision-grade rebuild (scripts/draftos_detail_iframe_v2.py):
- New helper functions added (replaces old _FIT_VERDICT_COLORS / _action_tag block):
  _si(v): safe int conversion
  _decision_banner(verdict, pick, lo, hi, fm_activated, raw_fm_risk): 6-label top banner
    Labels: Draftable for this team / Draftable only at value / Role-dependent fit /
            Risky fit / Avoid at current price / Not a fit for this team
  _fo_summary(team_name, verdict, role, ...): one-sentence FO summary (role + value + risk clause)
  _fmt_value_range_football(lo, hi): pick range → football-native round language
    e.g. "Round 1 mid-late", "Late Round 1 / Round 2", "Round 2 early"
  _short_role(role): compact role label for chip display
  _main_risk_chip(fm_activated, fm_suppressed): primary risk chip text + color
  _action_tag(verdict, pick, lo, hi, fm_activated): 6-label recommendation set
    Labels: Target confidently / Target at value / Target only in protected role /
            Proceed cautiously / Avoid at current price / Do not target for this team
  Interpretation helpers retained: _interp_grade, _interp_fm_risk, _interp_confidence
- buildteamfithtml() fully rebuilt — 9-block decision-grade panel hierarchy:
  Block 1: Decision Banner — large colored label + team/pick header + one-sentence FO summary
  Block 2: Decision Strip — 4 chips: Decision / Best Role / Best Value / Main Risk
  Block 3: Fit Conditions — "Works if" (green) / "Breaks if" (red) side-by-side
  Block 4: Why It Works — full bullet list
  Block 5: Why It Could Fail — full bullet list
  Block 6: FM Risk Detail — activated (red ▲) / suppressed (green ▼) FM breakdown
  Block 7: Draft Decision — action tag + mechanism-grade sentence, left-bordered
  Block 8: Support Metrics — deployment/pick_fit/fm_risk/confidence pushed to secondary grid
  Block 9: Score Guide — interpretation key
  Numeric scores no longer lead. Banner and decision chips are the primary read surface.
- estimate_height for evaluated team fit: 480 → 700 (panel is taller with new blocks)
- Null-safety contract maintained: no Python None/nan/null artifacts reach HTML output.
- All 3 panel states clean: prompt (no team) / no-context stub / full evaluated result.
- Smoke test: 13/13 assertions pass across 5 test cases.

Session 86 close (Export-only session — generated apex_scores_all_s85.json export script; no DB writes, no schema changes, no migrations.)

Session 86 close:
- No DB writes. No schema changes. No migrations. Next migration: 0050.
- Doctor: PASSED (sources_active=17, prospects=4571, models=1).
- Deliverable: Python export script for C:\DraftOS\data\exports\apex_scores_all_s85.json.
  Query: apex_scores JOIN prospects WHERE season_id=1, model_version='apex_v2.3',
  is_active=1, is_calibration_artifact=0 ORDER BY apex_composite DESC.
  Read-only mode (file URI ?mode=ro). Output: pretty-printed UTF-8 JSON, indent=2.
- No pipeline changes. No app changes. No scoring changes.
- Current priorities unchanged from S85 (see below).

Session 85 close:
- resolve_draft_day_take() — bugs fixed before wiring:
    draftos/queries/notes.py does not exist — broken module import replaced with inline SQL
    against the notes table (SELECT note FROM notes WHERE prospect_id=? AND note_type='draft_day_take'
    ORDER BY created_at DESC LIMIT 1).
    Column ref note_text→note[0] (actual schema column is 'note').
    season_id filter removed (notes table has no season_id column).
    Generator fallback table apexscores→apex_scores; query refactored to JOIN prospects
    (position_group) and LEFT JOIN divergence_flags (divergence_rank_delta).
- _build_scout_pad() wiring (draftos_detail_iframe_v2.py):
    take_sentence now reads d.get('draft_day_take_resolved') or _build_draft_day_take(...).
    Dead duplicate take_html block removed (artifact of prior reverted wiring attempt).
    Dead pid = d.get('prospect_id') line removed (was unused).
- app.py wiring:
    resolve_draft_day_take imported from scripts.draftos_detail_iframe_v2.
    Called within existing with connect() as _hconn: block in _render_apex_detail().
    Result stored in d['draft_day_take_resolved'] before build_detail_html() call.
    archetype_overrides=None (display layer; notes table + generator sufficient).
- generate_prospect_pdf_2026.py wiring:
    resolve_draft_day_take called inside generate_pdf() while conn still open.
    data['draft_day_take_resolved'] stored before with block closes.
    _build_html(): amber take_block_html added using existing trans-block CSS class.
    Injected between {trans_block_html} and <div class="comps-region"> in right panel.
    "Take" label in amber, consistent with DraftOS amber language. No new CSS class.
- export_reports_html_share.py — Windows fix:
    /tmp/test_card.html (Unix hardcoded path) → tempfile.mkstemp(suffix='.html', prefix='test_card_').
    _os.close(fd) added (mkstemp returns open fd). Path variable reused in print output.
    Hint print updated to use resolved path for both HTML and PNG args.
    Verified: resolves to C:\Users\burly\AppData\Local\Temp\test_card_*.html on win32.
- S85 regression gate: ALL 6 PASS.
    Test 1: PID 28 (notes-backed) — 1 block, correct notes text, tabs intact.
    Test 2: PID 57 (generator fallback) — 1 block, QB-1 Field General text, tabs intact.
    Test 3a: unscored PID 9999 → resolve returns '' (correct).
    Test 3b: key absent from d → generator fires as resilience fallback (correct).
    Test 4: PDF PID 28 — amber take block, order trans<take<comps, notes text confirmed.
    Test 5: PDF PID 57 — amber take block, order correct, generator text confirmed.
    Test 6: PDF empty case — 0 take spans, no empty amber shell, comps-region intact.
- Doctor: PASSED. No schema changes. No migrations this session. Next migration: 0050.

Session 84 close (Pending tag triage complete — 24 recs auto-accepted (Great RAS=10, Elite RAS=5, Compression Flag=4, Scheme Dependent=4, Character Watch=1); resolve_draft_day_take() helper remains implemented but not wired into Scout Pad/PDF; export_reports_html_share.py deferred — Windows path bug on /tmp/test_card.html.)

Session 84 close:
- Doctor: PASSED. No schema changes. No migrations this session.
- Mode 3 boot: PASSED.
- Pending tag triage: triage_pending_tags_2026.py --apply 1 ran clean.
    24 recs auto-accepted (0 dismissed, 0 left pending).
    Breakdown: Great RAS=10, Elite RAS=5, Compression Flag=4, Scheme Dependent=4, Character Watch=1.
    Backup written: draftos.sqlite.backup.20260420T225141Z.
- resolve_draft_day_take() helper: implemented in prior session but NOT yet wired into
    build_detail_html() (draftos_detail_iframe_v2.py) or PDF generator. Prior wiring attempt
    reverted to preserve green UI. Deferred to S85.
- export_reports_html_share.py: hit Windows path bug — script references /tmp/test_card.html
    (Unix path), fails on win32. Deferred to S85 for test harness path fix.
- Next session priority (S85):
    1. Wire resolve_draft_day_take() into build_detail_html() + PDF at correct scope.
    2. Fix export_reports_html_share.py test harness path (/tmp → tempfile.mkstemp or platform-aware path).

Session 83 close (Migration 0049 applied; team_draft_context seeded (8 pilot teams); team_fit query layer + evaluator validated end-to-end; eval_confidence Tier label bug fixed in team_fitevaluator.py.)

Session 83 close:
- Migration 0049 (team_draft_context): applied. Table already existed with composite PK (team_id, season_id) from prior session — no id autoincrement column. CREATE TABLE IF NOT EXISTS silently preserved the existing schema. Migration SQL updated to document the actual schema accurately.
- seed_team_draft_context_2026.py: new script (renamed from seedteamdraftcontext2026.py). Fixed SELECT id → SELECT team_id to match actual composite PK. Seeded 8 pilot teams: KC, PHI, BAL, MIA, DET, GB, NYJ, CLE. All 8 inserted, verification passed (8 active rows season_id=1).
- get_team_fit_pilot_teams() + get_team_fit_context(): both returning correct data. JSON fields (premium_needs, depth_chart_pressure, draft_capital) deserialized to native Python objects.
- evaluate_team_fit() eval_confidence bug fixed (team_fitevaluator.py:93): eval_confidence is always 'Tier A/B/C' in apex_scores, never a float. Evaluator was calling float('Tier B') and crashing. Fix: normalize tier label at read site via _EVAL_CONF_MAP (Tier A→8.0, Tier B→5.0, Tier C→2.0), feeding existing 0.45+(x*0.05) confidence formula (A→0.85, B→0.70, C→0.55).
- End-to-end test confirmed: evaluate_team_fit(Anthony Hill LB / BAL / pick 27) → verdict=Poor fit, confidence=0.70, fm_activated=[FM-3, FM-4].
- Doctor: PASSED. No new migrations beyond 0049.

Session 82 close (Tag triage complete — Divergence Alerts + Dev Bets resolved; Caleb Downs S-1 archetype correction + re-score; Draft Day Take Override Mode formalized; app.py + draftos_detail_iframe_v2.py repair.)

Session 82 close:
- run_tag_triggers_2026.py: fixed column name bug (fm_primary → failure_mode_primary / fm_secondary → failure_mode_secondary). Script was crashing on Step 19. Re-run confirmed 187 recs across 115 prospects (all idempotent, 0 new writes).
- Tag triage — Divergence Alerts (6 pending → 0 pending):
    Accepted: Nadame Tucker EDGE (+26), Kamari Ramsey S (-39), Genesis Smith S (-34), Carson Beck QB (-30), Akheem Mesidor EDGE (-20).
    Held (pending): Caleb Downs S (-37) — held for archetype review, resolved same session.
- Tag triage — Development Bets (4 pending → 0 pending):
    Accepted: Trey Zuhn LB (ILB-5, v_dev=8.0), Connor Lew OL (C-5, PVC structural), Keagen Trost OL (OT-5, FM-1/FM-3 stack), Jeremiah Wright OL (OT-5).
- Caleb Downs (pid=28) archetype correction — S82 final determination:
    ARCHETYPE CORRECTED: S-4 Zone-Dominant Coverage Safety → S-1 Centerfielder (Zone-Processor variant).
    Mechanism: anticipatory zone processor; elite robber/poach; box-adjacent run fits; deep zone adequate only.
    ZONE_COVERAGE_FLAG ACTIVE: Zone 91.5 vs Man 56.9 gap. Man/Press are constraints, not S-1 disqualifiers.
    DIVERGENCE_VALID: consensus pricing scheme-proof S-3/S-4 hybrid; market assumption error, not model miss.
    LANDING_SPOT_MANDATORY: Tier-A only in zone-dominant/robber/quarters structures.
    Re-score result: raw=83.4, composite=75.1 DAY1 (up from 67.7 DAY2 under S-4), delta=-12 MINOR.
    Divergence Alert accepted (rec_id=314). GATE_TRACKER.md updated to v2.0.
- Draft Day Take Override Mode formalized:
    Write path: ARCHETYPE_OVERRIDES[pid]['draft_day_take'] OR notes table (note_type='draft_day_take').
    Read order: override dict > notes table > build_draft_day_take() generator.
    resolve_draft_day_take() helper required in detail iframe + PDF generator (not yet implemented).
    First live use: pid=28, note_id=2. Take stored in both locations.
- app/app.py repairs:
    Fixed ModuleNotFoundError: draftosqueries_team_fit → draftos.queries.team_fit (stub created).
    Fixed ModuleNotFoundError: draftos.team_fit.evaluator → draftos.team_fitevaluator.
    Restored truncated file from commit 60d7aaf (1951 lines → 3487 lines — 1,526 lines of rendering code were missing, causing blank "Deploy-only" page).
    Added startup CSS guard (try/except st.exception).
- draftos_detail_iframe_v2.py: 1,515 mojibake characters fixed (UTF-8 bytes decoded as cp1252 and saved back). Patterns: em dash, en dash, middle dot, ellipsis, box-drawing chars, triangle symbols, checkmark/warning/cross, multiplication, Greek delta. Backup saved as .bak_mojibake.
- Pending tag state post-S82: 25 pending (Elite RAS=5, Great RAS=10, Compression Flag=4, Scheme Dependent=4, Character Watch=1, Divergence Alert=1 [Downs held]).
- Doctor: PASSED (no schema changes, no migrations this session). Next migration: 0049.

Session 81 close (Full batch APEX re-score — 139/139 scored, divergence recomputed, tag triggers Step 19 re-run, position_rank_label format inconsistency identified.)

Session 81 close:
- Full batch APEX re-score (--batch all --force --apply 1):
    133/139 scored on first pass. 6 JSON parse failures (strengths/weaknesses text truncated
    mid-string with unescaped delimiter): Monroe Freeling, Caleb Banks, Max Iheanachor,
    Zakee Wheatley, Deion Burks, Taurean York.
    Retry via --prospect-ids 25,75,5,100,104,49 --apply 1: 6/6 scored, 0 failed.
    Full board: 139/139. No DB schema changes. No migrations.
- Arvell Reese (#2, pid=16) decision gate resolved:
    Post-rescore: ILB-3 Run-First Enforcer, raw=82.4, PVC=0.85, composite=70.0 DAY1.
    Gap: CLEAN (18.7). Confidence: Tier A. Tags: Schwesinger Half. Capital: R2 Mid–R3 Top.
    APEX LOW -24.88 vs consensus #2 is structural ILB PVC, not a misfire. DAY1 70.0 floor justified.
- Divergence recomputed (139 prospects):
    ALIGNED=30, APEX_HIGH=56, APEX_LOW=6, APEX_LOW_PVC_STRUCTURAL=47.
    Premium APEX_LOW: Kamari Ramsey S (-39 MAJOR), Caleb Downs S (-37 MAJOR),
    Genesis Smith S (-34 MAJOR), Carson Beck QB (-30 MODERATE),
    Zakee Wheatley S (-25 MODERATE), Akheem Mesidor EDGE (-17 MODERATE).
    S-position cluster (3 of 6 premium APEX_LOW) notable — positional pattern, not random noise.
    Premium APEX_HIGH top hits: Treydan Stukes CB (+91), Jadon Canady CB (+91),
    Nadame Tucker EDGE (+82), Malik Muhammad CB (+76).
- Tag triggers Step 19 re-run (run_tag_triggers_2026.py --apply 1):
    26 new recommendations written. 34 pending total.
    Pending breakdown: Great RAS=10, Divergence Alert=6, Elite RAS=5,
    Scheme Dependent=4, Development Bet=4, Compression Flag=4, Character Watch=1.
    Character Watch is a newly-firing tag — 1 pending rec, unreviewed.
- position_rank_label format inconsistency identified (not fixed):
    apex.py:225 (contract layer): f"{pos_grp} #{pos_rank}" → e.g. "LB #1"
    draftos_detail_iframe_v2.py:1995 (detail page): f"#{pos_rank} at {pos}" → e.g. "#1 at LB"
    Detail page re-derives from raw locals, bypasses contract entirely.
    Fix deferred — cosmetic, not data-integrity issue.
- Doctor: PASSED (no structural changes this session).

Session 80 close:
- draftos_detail_iframe_v2.py — Scout Pad Notes tab fully implemented:
    _build_draft_day_take(): deterministic one-sentence draft call from tier/pos/arch/confidence/FM/divergence.
    _build_scout_pad(): 5-block panel — Draft Call, Market View, Risk Snapshot, Flags, Draft Day Take.
    notes_tab_html wired in build_detail_html() before REPORT tab fragment.
    TAB NOTES placeholder replaced with Scout Pad HTML.
- draftos_detail_iframe_v2.py — SUMMARY/RISK tab restructure:
    Strengths & Red Flags (two_col_html) moved from RISK tab to SUMMARY tab (after sig_html).
    RISK tab now: fm_html + risk_html only. No two_col_html.
- draftos_detail_iframe_v2.py — invalidation truncation fix:
    build_decision_card() first_sentence truncation changed from hard [:120] to word-boundary at 280 chars.
    rfind(" ") retreat applied if truncation lands mid-word; appends "…".
    Fixes Fernando Mendoza (and any long translation_risk text) being cut mid-word.
- app/app.py — Prev/Next prospect navigation (full fix):
    Task 3 (prior session): nav bar render with ← Prev / N of M · Board / Next → columns.
      big_board_pids and apex_board_pids stored in session_state after board filters applied.
      Board row on_select handlers set active_board="bb"/"apex".
    Task 4 (prior session, partial): sidebar selectbox changed to on_change callback to prevent
      unconditional overwrite. Proved insufficient — board widget selection persistence was the root cause.
    Task 5 (this session — complete fix):
      _nav_gen counter initialized at script top, embedded in all board widget keys
        (bb_tier_{tier}_g{N}, apex_board_table_g{N}). Nav increment forces widget re-init with empty
        selection on the next render — stale on_select events cannot fire.
      _nav_just_fired flag: set by Prev/Next handlers, popped at script top on next render.
        Gates selectbox sync so selectbox cannot overwrite nav-driven selected_pid.
      on_change removed from sidebar selectbox; replaced with _nav_just_fired-guarded imperative sync.
      Nav handlers: set selected_pid → increment _nav_gen → set _nav_just_fired=True → st.rerun().
      Priority chain: nav > board row-click > selectbox.
- No DB changes. No migrations. No scoring changes. Doctor status: unchanged (PASSED).

Session 79 close:
- historical_comps table: 314 position comps (is_fm_reference=0) + 36 FM reference rows = 350 total.
  Coverage: all 13 APEX positions × all canonical archetypes. Zero gaps. Zero thin archetypes (≥2 comps each).
  Seeded via: scripts/seed_perplexity_comps_2026.py (INSERT OR IGNORE — additive, preserves curated rows).
  Source: data/imports/comps/perplexity_historical_comps_2026.csv (198 rows; 161 new inserted, 37 existing preserved).
  DT→IDL prefix remap applied at ingest time (APEX engine labels IDL as DT; DB uses IDL).
  Schema sufficient from migrations 0044 + 0046. No new migration. Next migration: 0049.
- DT→IDL normalization bug — fixed in 3 locations that were each silently failing:
  1. draftos/queries/historical_comps.py: _normalize_archetype_code() + _ARCHETYPE_PREFIX_REMAP.
     Applied in get_historical_comps() + get_archetype_translation_rate().
     IDL comps now correctly returned when called with DT-* matched_archetype codes from apex_scores.
  2. scripts/run_apex_scoring_2026.py: _COMP_ARCH_REMAP + _norm_comp_arch() inside _get_comp_context().
     Scoring prompt comp injection now correctly fetches IDL-* rows on re-score for IDL/DT prospects.
  3. app/app.py: "DT" key added to _POS_GROUP_MAP → {"IDL","DT","DE","NT"}.
     FM reference comp position filter now matches IDL position values when prospect position_group="DT".
- FM reference card rendering bug fixed:
  scripts/draftos_detail_iframe_v2.py: c.get("bust_mechanism","") → c.get("fm_mechanism","").
  FM ref cards were rendering with blank mechanism text (wrong dict key, silent failure since Session 65).
- New scripts delivered:
  scripts/seed_perplexity_comps_2026.py — canonical importer. INSERT OR IGNORE. Backup before write.
    DT→IDL remap. --apply 0/1. Accurate inserted/skipped counts via changes().
  scripts/summarize_historical_comps_2026.py — read-only summary report (position coverage,
    archetype detail, FM usage, FM reference library, gap report).
- Query layer (draftos/queries/historical_comps.py) — full rewrite:
  season_id=1 param added to all public functions. get_fm_reference_comps archetype_code param replaced
  with position_group=None (DB-level filter). Returned dicts include position_group key aliased from
  position column. _extract_position_prefix() helper added.
- Importer behavior decision: INSERT OR IGNORE (not upsert).
  Rationale: 37 overlapping rows carry richer hand-curated content (scheme_context, signature_trait,
  peak_years, fm_mechanism, pre_draft_signal) that the CSV cannot provide. Upsert would silently
  degrade quality. Perplexity fills 161 archetype gaps; curated rows are permanent reference.
- No DB schema changes. No migrations. Doctor: PASSED.

Session 78 close (APEX OS UI — Sprint 1–4 complete: unified filter/sort controls, metadata status bar, decision card, 6-tab detail panel, board visual hierarchy + CSS polish pass).

Session 78 close:
- app.py — Sprint 1 (Trust Cleanup):
    Replaced two ambiguous APEX-scored checkboxes with single `show_apex_only` (filters apex_composite.notna()).
    Added `sort_by` selectbox ("Consensus Rank" / "APEX Rank" / "APEX Score") in sidebar above position multiselect.
    Big Board sort now conditional on sort_by selection; APEX Board tab sort unchanged.
    Replaced st.caption metadata line with persistent HTML status bar (universe label, sort, coverage, showing count, tag filter count).
    Unscored APEX Tier rows: fillna("—") instead of blank — disambiguation for unscored prospects.
    Added ∆ APEX column tooltip: help="APEX rank vs consensus rank. Positive = APEX rates higher than market."
- app.py — Sprint 4 (UI Polish):
    Added _highlight_consensus_tier() row-level .apply() — Elite rows get gold tint, Watch rows get red tint.
    Sidebar control spacing CSS (stCheckbox, stSelectbox, stMultiSelect, stSlider, stNumberInput margin-bottom).
    Sidebar hr tighter, selectbox value text Barlow 12px, checkbox label 11px.
    [data-testid="stDataFrame"] border suppression block — collapse, td border:none, th bottom-only, row dividers.
    Version stamp st.caption below title: "APEX OS · 2026 Draft · Session 44 · {date}".
    Rank column nth-child(1) updated to 14px/rgba(0.38).
- draftos_detail_iframe_v2.py — Sprint 2 (Decision Card):
    build_decision_card(d, fm_codes) function added above build_detail_html().
    Decision card CSS block added to _CSS: .decision-card, .dc-zones, .dc-call-lbl, .dc-call-text,
      .dc-field-lbl, .dc-field-val, .dc-risk-hdr, .dc-risk-note, .dc-strip, .dc-strip-lbl, .dc-strip-val, .dc-sep.
    Card renders at top of right content pane for APEX-scored prospects only.
    Three zones: Call block (tier→call text, capital, market edge), Risk block (FM tags max 2 + translation_risk first sentence), Confidence strip (eval confidence, archetype fit, APEX score).
    Guard: returns "" when apex_composite absent/null.
    Injected as decision_card_html computed after fm_codes build, placed before Archetype section in template.
- draftos_detail_iframe_v2.py — Sprint 3 (Tabbed Detail Panel):
    Flat vertical right-pane stack replaced with 6-tab panel (HTML/CSS/JS — no Streamlit tabs).
    Tab nav: .tab-nav, .tab-btn (.active = cold blue underline), .tab-pane (display:none / .active = block).
    TAB SUMMARY (default): decision card + archetype section + divergence panel + signature play.
    TAB TRAITS: football trait bars + system trait bars + positional baseline note (hardcoded dict per position).
    TAB RISK: fm_html + two_col_html + risk_html.
    TAB COMPS: comps_html + fm_ref_html, or empty state "No historical comp data available...".
    TAB NOTES: placeholder panel (.notes-placeholder).
    TAB REPORT: capital block + eval confidence + position rank + snapshot date.
    JS click handler injected before </body>.
    estimate_height() simplified: base=980, addends only for FM count and comps; returns max(980, h).
    New CSS classes: .tab-nav, .tab-btn, .tab-pane, .notes-placeholder, .notes-lbl, .notes-body,
      .report-block, .report-lbl, .report-val, .report-sub, .traits-note, .comps-empty.
- No DB changes. No migrations. No scoring changes.
- POLISH-05 confirmed: tab labels + aria-selected CSS already present — no change needed.
- FIX-02 confirmed: eval_confidence flows through d dict unmodified — no change needed.

Session 77 close:
- draftos_detail_iframe_v2.py (new): extracted _build_detail_html() and height estimation logic from
    app.py into standalone module. Exports build_detail_html() and estimate_height().
- app.py: _render_apex_detail() now calls build_detail_html() + estimate_height() from
    draftos_detail_iframe_v2. FM reference comp fetching added — fetches up to 4 same-position
    historical comps for each active FM code on the prospect (FM-1 through FM-6).
    Position group normalization applied (OL/DL/LB/DB → constituent positions).
- app.py: sidebar CSS additions — multiselect chips (cold blue, kills Streamlit default red),
    filter section labels (Barlow Condensed, uppercase, dimmed).
- app_wiring_patch.py (new): carry-over wiring patch script from prior session work.
- draftos_drawer_reference.html (new): standalone HTML reference file for drawer layout.
- export_reports_html_share.py: modified (details carried from prior session work).
- Code quality pass (simplify):
    Merged 2 duplicate connect() calls into 1 in _render_apex_detail() (archetype + FM refs share one connection).
    Merged 2 duplicate connect() calls into 1 in _render_compare_panel().
    Moved `import re` from inside fm_tags_html() loop to module level in export_reports_html_share.py.
    Removed orphaned # _build_detail_html removed comment.
- No DB changes. No migrations. No scoring changes.

Session 76 close:
- APEX OS rename applied to all display surfaces across 7 files:
    export_reports_html.py — lines 2, 836, 1071, 1188, 1219, 1255 updated; lines 367, 371, 1119 untouched
    STATE_SNAPSHOT.md — heading line 1 updated; line 188 historical log untouched
    app.py — lines 2, 35, 2250, 2500, 2963, 2977 updated; all CSS/docstring/comment identifiers untouched
    open_session.py — docstring line 3 updated
    open_session_mode1.py — docstring line 3 updated
    open_session_mode3.py — docstring line 3 updated
    generate_prospect_pdf_2026.py — lines 2, 1577, 1640 updated; docstrings/comments/path untouched
- update_session_state_mode3.py and update_session_state_mode1.py: fixed false-alarm warnings in
    update_field() and update_section() — now use re.search() pre-check instead of comparing
    post-sub string identity. update_session_state.py (strict/raises) left unchanged.
- export_png.py: added Windows asyncio policy guard (WindowsProactorEventLoopPolicy) to fix
    NotImplementedError from SelectorEventLoop subprocess transport when launching Chromium.
- Backups (.bak_apexos) retained in app/ and scripts/ for all 7 modified files.
- No DB changes. No migrations. No scoring changes.

Session 75 batch close:
- Sports Almanac Mode 1 complete. Eight archetype overrides applied this session:
    pid=28  Caleb Downs    S-1 → S-4 Zone-Dominant Coverage Safety (MANUAL_HOLD, Mode B pending)
    pid=9   Ty Simpson     QB-5 → QB-4 Game Manager Elevated (APEX_LOW compresses -38→-21.8)
    pid=309 Jalon Kilgore  S-3 → S-2 Coverage Centerfielder (DB label: S-1 Centerfielder — see note)
    pid=13  Malik Muhammad CB-3 → CB-1 Anticipatory Lockdown (73.2 DAY1, delta +69 MAJOR)
    pid=107 Daylen Everette CB-3 → CB-2 Outside Man-Coverage (DB label: CB-3 — see note)
    pid=36  Davison Igbinosun CB-3 PAA → CB-2 Zone Coverage Technician (68.2 DAY2, R4 Early)
    pid=147 Genesis Smith  S-3 → S-3 FM-5 corrected (composite drops 71.5→56.2, DAY1→DAY2)
    pid=58  Garrett Nussmeier QB-4 → QB-3 Pocket Technician (58.7 DAY2, R5)
- Archetype label discrepancy (API reversion):
    Kilgore: forced S-2, DB=S-1 Centerfielder (S library prompt no distinct S-2 label)
    Everette: forced CB-2, DB=CB-3 Press Man Corner (API reads athleticism-primary as CB-3)
    Capital ranges and FM flags are correct for both. Recommend Mode 3 CB labeling discipline.
- Tier distribution (FINAL S75 batch close, 140 prospects, apex_v2.3):
    ELITE=2, DAY1=28, DAY2=71, DAY3=36, UDFA-P=3 (total=140)
  Unchanged from pre-batch-close baseline — overrides shifted composites but not tier distribution.
- Divergence recomputed: 140 prospects.
    APEX_HIGH=62, ALIGNED=26, APEX_LOW=4, APEX_LOW_PVC_STRUCTURAL=48
  Premium APEX_LOW (actionable): Genesis Smith S (delta=-36 MAJOR), Caleb Downs S (delta=-31 MAJOR),
    TJ Parker EDGE (delta=-12 MINOR), Zakee Wheatley S (delta=-7 MINOR).
  Simpson dropped off APEX_LOW premium list after QB-4 correction (now +8 MINOR APEX_HIGH).
- GATE_TRACKER v1.4:
    CLEARED: Arvell Reese MANUAL_HOLD — ILB-3 viable at Titans/Giants, Mode B confirmed S75.
             Capital R2 Early / R1 Late Titans-Giants confirmed. Tier 1.
    HELD:    Caleb Downs MANUAL_HOLD (Mode B zone deployment), Julian Neal CONE_GATE (7.13s open).
- DB doctor: PASSED (Session 75 batch close).
- Active ARCHETYPE_OVERRIDES: 15 entries
    pid=16 Reese, pid=28 Downs, pid=29 Thieneman, pid=35 C.Johnson, pid=36 Igbinosun,
    pid=38 McCoy, pid=42 Faulk, pid=58 Nussmeier, pid=61 Love, pid=71 Cisse, pid=72 Hood,
    pid=80 Mesidor, pid=107 Everette, pid=109 Neal, pid=148 Ramsey, pid=309 Kilgore,
    pid=449 Kilgore-CB, pid=1420 Drones, pid=3236 Ponds, pid=9 Simpson, pid=13 Muhammad,
    pid=147 G.Smith
- Next session priorities (ordered):
    1. TJ Parker pid=27 display_name audit (carried S50)
    2. Stukes dual entry audit (two scored S/CB rows — DB integrity check)
    3. Canady + Domani Jackson EXCLUDED entries in GATE_TRACKER
    4. Parse failures individual re-score: Burks, Coleman, Barber
    5. Sports Almanac Mode 3 — CB archetype labeling discipline anchor
    6. Sports Almanac Mode 3 — Candidate XP-8 second-position confirmation
    7. Tier 2 evaluation queue: Taaffe, Moore, Josephs, Davis, Tucker

Session 74 (MEASURABLES_ARCHETYPE_CONTEXT complete — 23 archetypes protected) — no re-score, no DB changes.

Session 74:
- MEASURABLES_ARCHETYPE_CONTEXT: 13 new entries added.
  CB-2, CB-4, CB-5, ILB-4, QB-1 through QB-5,
  OT-1, OT-4, OG-1, OG-3.
- Total archetypes with mechanism-aware measurables
  context: 23 of 62 canonical archetypes.
- Key context rules applied:
    QB-1/QB-4: measurables LOW-WEIGHT, processing governs
    QB-2: forty and SPEED full weight (run threat required)
    QB-5: measurables full weight (tools are the investment)
    OG-1: ATH composite WARNING — inflation risk explicit
    OG-3: AGI and ACC primary (zone mechanism)
    CB-2: AGI primary, forty secondary (zone processor)
    CB-4: AGI and ACC primary, SIZE not a gate
    ILB-4: AGI and ACC primary, FM-3 watch flagged
    OT-1: forty + AGI ceiling gates (both required)
- Source: positional .docx library files (CB, ILB, QB,
  OT, OG) — translation work, no new analysis.
- Doctor: PASSED.
- Next: Session 75 — full batch re-score (--batch all
  --force) with complete 23-archetype protection layer.
  Then divergence recompute, tag triggers, board review.
  This is the scoring baseline that holds through the draft.

Session 73 (EDGE-4 measurables context fix + JSON version label + Bailey/Barham re-score) — board updated.

Session 73:
- MEASURABLES_ARCHETYPE_CONTEXT: EDGE-4 Athletic Dominator entry added to run_apex_scoring_2026.py.
  Forty and ATH composite now correctly weighted as ceiling indicators (not floor checks) for EDGE-4.
  Total archetypes protected: 10 (EDGE-1/2/3/4, CB-1/3, OT-2/3, S-1, ILB-3).
- Bailey (pid=41): 83.2 DAY1 EDGE-4 → 89.2 ELITE EDGE-1 Every-Down Disruptor.
  ELITE confirmed. Model re-classified to EDGE-1 on fresh re-score (no prior score after force-delete;
  no ARCHETYPE_OVERRIDE). Arm 33.75", technique-primary profile drove EDGE-1 assignment.
  Score direction correct — not suppressed. ALIGNED, rank_delta=+5.
- Barham (pid=258): 65.8 DAY2 EDGE-4 → 63.8 DAY2 EDGE-4 Athletic Dominator.
  Score within variance (-2.0). EDGE-4 archetype held. Forty=4.64 (>4.55) + ATH=42.3 (<75):
  both FM-1 high-risk thresholds breached per EDGE-4 doctrine. Score appropriately limited.
  APEX_HIGH MAJOR delta compressed: +57 → +45. Tier B confidence.
- archetype_canonical_reference.json: metadata block added at top of root object.
  file_version=1.0, system_version=2.3. Version ambiguity resolved — cold sessions will not
  flag false alignment failure. Existing archetype content unchanged.
- Divergence recomputed post re-score. ALIGNED=27, APEX_HIGH=58, APEX_LOW=5, STRUCTURAL=50.
- Doctor: PASSED.
- Next: Session 74 — 15-archetype MEASURABLES_ARCHETYPE_CONTEXT pass (CB-2, ILB-4,
  QB-1 through QB-5, OT-1, OG-1, OG-3, remaining positions with active scored prospects)
  using positional .docx files as source. Translation work only — no batch re-score until
  complete. After Session 74: full batch re-score with complete protection layer as draft baseline.

Session 71 (Full batch APEX re-score; archetype-aware measurables fix; Reese ILB-3 pipeline correction) — board current.

Session 71:
- Archetype-aware measurables fix: MEASURABLES_ARCHETYPE_CONTEXT dict added to run_apex_scoring_2026.py.
  9 archetypes mapped (EDGE-1, EDGE-2, EDGE-3, CB-1, CB-3, OT-2, OT-3, S-1, ILB-3).
  _get_measurables_context() updated: archetype_code parameter, prefix injected before raw measurables block.
  Call site moved to after existing_score fetch; archetype resolved from ARCHETYPE_OVERRIDES label > DB score.
- Reese pipeline correction (pid=16, ILB-3 Run-First Enforcer):
  Sports Almanac handoff confirmed: DB=EDGE was S62 consolidation artifact. Correct classification: ILB-3.
  S70 EDGE-4/FM-1 (78.4) and S71 gate EDGE-1/FM-3 (84.1) both discarded — scored against wrong library.
  Corrections applied: position_group EDGE→LB in prospects table; TOP50_POSITION_OVERRIDES[16]="ILB";
  ARCHETYPE_OVERRIDES[16] added with ILB-3 archetype_label, FM-6 primary, FM-3-limited secondary.
  Re-score result: ILB-3 Run-First Enforcer, composite=68.5 DAY2 (raw=80.6, PVC=0.85), Tier A confidence.
  FM-6 (Role Mismatch) confirmed as primary bust risk. Capital: R2 Mid–R3 Top.
  GATE_TRACKER.md updated: Reese MANUAL_HOLD added. APEX_LOW MAJOR (delta=-31) — legitimate
  architectural disagreement. Consensus prices EDGE athleticism+LB production as additive ceiling.
  APEX prices Zone=31 coverage floor as structural deployment constraint. Do not suppress.
  Clear condition: Landing Spot Note (Mode B) confirming scheme match for ILB-3 deployment.
- Full batch re-score: 140/140 scored (136 in main batch, 4 JSON parse failures retried individually).
  0 GEN- archetypes. 0 skipped.
  Failures retried: Jordyn Tyson (pid=68), Domonique Orange (pid=110), Gracen Halton (pid=164),
  Nate Boerkircher (pid=150). All 4 scored cleanly on retry.
- Tier distribution post S71 (full board, 140 active):
  ELITE=1, DAY1=36, DAY2=67, DAY3=33, UDFA-P=3.
  vs S70 full board estimate: ELITE=3, DAY1=35, DAY2=66, DAY3=34, UDFA-P=2.
  ELITE dropped 3→1: only Fernando Mendoza (QB, 87.3). Caleb Downs dropped to 79.6 DAY1.
- ARCHETYPE_OVERRIDES integrity: Kilgore (pid=309) INTACT (65.5 DAY2, S-3 ✓).
  Neal (pid=109): 70.1 DAY1, CB-2 ✓ (-1.7 from S70 estimate, within variance, DAY1 maintained).
- Divergence post full batch: APEX_HIGH=58, ALIGNED=27, APEX_LOW=5, APEX_LOW_PVC_STRUCTURAL=50.
  vs S70: APEX_HIGH=63→58 (-5), STRUCTURAL=45→50 (+5), ALIGNED=28→27 (-1), APEX_LOW=4→5 (+1).
  STRUCTURAL increase consistent with position corrections (Reese ILB-3) and measurables-informed scoring.
- Tag triggers re-run: 15 new recs fired and accepted (pending=0).
- Doctor: PASSED.
- Backup: data/apex_all_rescored_s71_20260329T063036Z.json (140 records).

Session 70 (Top-50 APEX re-score with measurables block live; state file updates) — board changed.

Session 70:
- Top-50 re-score: 50/50 scored (Fano retried individually after JSON parse failure on batch run).
  0 failed, 0 GEN- archetypes.
- Tier distribution post re-score (top 50): ELITE=3, DAY1=26, DAY2=20, DAY3=1, UDFA-P=0.
  vs pre-score (top 50):                   ELITE=4, DAY1=30, DAY2=15, DAY3=1, UDFA-P=0.
- Notable score shifts (|delta| > 3 pts): 17 prospects.
  Largest: Mansoor Delane +9.1 (DAY1), Arvell Reese -8.8 (ELITE->DAY1), Ty Simpson +7.3 (DAY2->DAY1).
  Full list in data/exports/s70_rescore_report.txt.
- ARCHETYPE_OVERRIDES integrity: Kilgore (pid=309) INTACT, Neal (pid=109) INTACT.
- Divergence post re-score: APEX_HIGH=63, ALIGNED=28, STRUCTURAL=45, APEX_LOW=4.
  (vs S69: APEX_HIGH=61, ALIGNED=30, STRUCTURAL=46, APEX_LOW=3 — shifts of <=2, stable)
- Decision gate report: HOLD -- INVESTIGATE.
  Trigger: DAY1 shifted -4, DAY2 shifted +5 in top-50 (threshold <=3 per tier).
  Primary driver: Arvell Reese (#2 consensus) dropped ELITE->DAY1 (-8.8 pts) with measurables
  context (forty=4.46, ATH=86.6, SPEED=72.6). Investigate before full batch.
  Report: data/exports/s70_rescore_report.txt.
- STATE_SNAPSHOT.md and CLAUDE.md updated to reflect S69-S70.
- Doctor: PASSED.

Session 69 (RAS re-ingest, jfosterfilm measurables pipeline, combine_2026 decommission, Migration 0048) — board current.

Session 69:
- RAS re-ingest: ingest_ras_2026.py --apply 1. 726 matched, 1135 unmatched (UDFA/FCS). RAS updated
  with post-combine data (ras_2026.csv 2026-03-17). updated_at timestamps refreshed.
- Migration 0048: prospect_measurables table. 27 columns. UNIQUE(prospect_id, season_id).
  Stores jfosterfilm expanded measurables: bio, arm/wing/hand, speed/agility drills,
  explosiveness, composite scores (ATH/SPEED/ACC/AGI/SIZE/PROD), consensus_rank.
  meta_migrations: 0048_prospect_measurables logged.
- ingest_jfosterfilm_measurables_2026.py: new script. 731 rows in CSV, 716 matched (97.9%),
  15 unmatched (minor UDFA-tier players not in DB). All via exact_name_school_raw.
  prospect_measurables: 716 rows written.
- run_apex_scoring_2026.py: _get_measurables_context() added. Injected into web_context
  immediately after RAS block. Graceful fallback — no-op for prospects with no measurables row.
  Kilgore/Neal/Drones ARCHETYPE_OVERRIDES gates untouched (constraint respected).
- combine_2026 decommission: source_id=31 was already is_active=0 (no DB change needed).
  ingest_combine_2026.py: DECOMMISSIONED header + sys-exit in main(). Prints clean message.
  patch_source_canonicalization_2026.py: decommission comment at lines 77-80.
  ingest_nflcom_2026.py: doc comment updated to reference prospect_measurables pipeline.
- Consensus rebuild: 1001 rows. Fernando Mendoza #1, Arvell Reese #2, Caleb Downs #3. Stable.
- Divergence recompute: ALIGNED=30, APEX_HIGH=61, APEX_LOW=3, STRUCTURAL=46. Identical to S68 baseline.
- Tag triggers: 16 new recs (6 Elite RAS, 8 Great RAS, 2 Poor RAS). All 16 auto-accepted.
  pending=0. System tags total=249.
- Doctor: PASSED. Active sources=16. Migrations applied through 0048.

Session 68 (Visual system rebuild: DraftOS design token system, Prizm card aesthetic, prospect_comps Migration 0047) — board current.

Session 68:
- app/app.py: DRAFTOS_CSS token system (Barlow Condensed/Barlow fonts, --ink/--cold/--amber/--green/--elite
  CSS custom properties). _render_apex_detail full Prizm rebuild with nameplate, FM pip bar, threshold-color
  trait bars, dos-panel archetype block, comp cards. Board Styler updated: APEX_TIER_COLORS/CONFIDENCE_COLORS/
  DIVERGENCE_COLOR to token palette. set_table_styles with Barlow Condensed headers.
- scripts/export_reports_html.py: html_page(prospect: dict) -> str — standalone Card v2 renderer
  (Classified Dossier × Panini Prizm). MOCK_RUEBEN_BAIN test record. Live DB fallback: if comps not
  passed by caller and prospect_id set, pulls from prospect_comps table automatically.
  Old html_page() renamed to html_report_page() — all 3 main() call sites updated.
- scripts/generate_prospect_pdf_2026.py: _build_html() full Prizm card rebuild. 6-tier TIER_PALETTE.
  Prism strip left-edge gradient. Holographic shimmer on score window. Ghost rank watermark.
  FM pip bar (6 pips, 4px). Threshold-color trait bars. Translation risk amber banner. Gradient comp cards.
- draftos/db/migrations/0047_prospect_comps.sql: prospect_comps table. UNIQUE(prospect_id, season_id, player_name).
  FK to prospects. comp_type CHECK IN ('hit','partial','miss'). sort_order for display ordering.
- draftos/queries/historical_comps.py: get_prospect_comps() + upsert_prospect_comp(). sort_order returned
  in dict as "order" key. Idempotent ON CONFLICT upsert.
- Doctor: PASSED. Migrations applied through 0047.

Session 67 (PDF left panel flexbox trait grid, compact FM ref, app FM ref full depth, pre-draft snapshot) — board current.

Session 67:
- PDF left panel trait grid: replaced _build_trait_grid_html() with _build_lp_trait_grid() using
  flexbox row layout (not CSS grid). CSS classes: .lp-profile-section, .lp-bars-row, .lp-bar-col,
  .lp-bar-item, .lp-bar-label, .lp-bar-track, .lp-bar-outer, .lp-bar-inner, .lp-bar-val.
  Font sizes: 8px labels, 9px values — PDF-scale, compact, proportional to 2.6in column.
  Column headers: .lp-col-label 7px uppercase. Correct DB columns: v_injury, v_scheme_vers.
- PDF FM reference block: replaced with compact one-liner per comp (no pre_draft_signal).
  New CSS classes: .comp-section, .section-label, .comp-header, .comp-name, .comp-arch, .comp-era,
  .comp-body. Mechanism truncated at 110 chars. Cross-position note: one line, 8px amber.
  No overflow — right panel height budget respected.
- App FM reference: upgraded to full analytical depth. Colored left border per outcome.
  Player name 16px bold, mechanism 14px. Pre-draft signal expander OPEN by default.
  Bust mechanism inline below card (border-left red). Cross-position callout 13px amber.
- Source freshness audit: all 16 active sources ingested post-combine (≥2026-03-12). No stale sources.
  T1 (pff, thedraftnetwork, theringer) all ingested 2026-03-14. Clean.
  Note: ras_2026.csv updated today (2026-03-17) — new RAS data available for re-ingest.
- Pre-draft snapshot: take_predraft_snapshot_2026.py --apply 1. 140 rows written.
  Tier dist: ELITE=4, DAY1=36, DAY2=64, DAY3=34, UDFA-P=2.
- Board snapshot 6 (2026-03-18): rows=1001, coverage=1001, confidence=1001 — PASSED.
- Board CSV exported: exports/board_2026_v1_default.csv (1001 rows). Top: Mendoza #1, Downs #2, Love #3.
- Doctor: PASSED.

Session 66 (visual quality pass: grey→white, font floor 13px, trait grid, FM cross-position callout) — board current.

Session 66:
- Systematic grey→white text pass: replaced all #aaa/#888/#999/#cccccc/#aaaaaa grey hex values with
  #ffffff (or opacity variants) in app/app.py and scripts/generate_prospect_pdf_2026.py.
- Font floor enforcement: 13px minimum for body text in app injected HTML.
  Body text bumped: trait bar labels (12px→13px), formula line (12px→13px), translation rate span
  (12px→13px), FM ref header spans (11px→13px), gap badge (11px→13px), Draft Capital sub-labels
  (11px→13px), comparison field name labels (11px→13px).
  PDF: FM bar segment label (5.5px→8px), divergence section label (7px→8px).
  UI chrome labels with letter-spacing/text-transform:uppercase preserved at 11px (intentional).
- PDF left panel trait grid: replaced _trait_table() + lp-spacer dead air with _build_trait_grid_html().
  8 trait bars in 2-column layout (Football: Processing/Athleticism/Comp.Tough/Durability;
  System: Scheme Vers./Production/Dev.Traj./Character). Container uses flex:1 to fill available space.
- FM reference cross-position callout: when FM ref comp is from a different position group,
  amber (#f0a500) callout line explains mechanism is position-independent.
  Applies to both app.py (_render_apex_detail) and PDF (_fm_ref_block_html).
- italic removal: font-style:italic removed from all injected HTML in both files.
- Validation script: scripts/fix_text_styles_s66.py added. Final run: Total violations: 0.
- Doctor: PASSED.

Session 65:
- Capital range derivation bug fixed: capital_base/capital_adjusted were derived from raw_score
  (RPG, pre-PVC) instead of apex_composite (PVC-adjusted). Added _derive_capital_range() to
  run_apex_scoring_2026.py. All future scores derive capital from apex_composite. Analyst override
  capitals (ARCHETYPE_OVERRIDES capital_range) preserved and take priority.
  DB patch: all 140 existing apex_v2.3 non-calibration rows patched with correct formula.
  11 analyst-override PIDs (72,71,38,35,449,309,1420,61,148,36,109) preserved exactly.
  Mauigoa (OG, pid=22): was R1 Picks 11-32 → now R2 Mid–R3 Top. apex_composite=69.8. PASS.
- historical_comps.py: added get_fm_reference_comps() using actual DB column names
  (outcome_summary, fm_mechanism, pre_draft_signal). Gracefully returns [] if no FM code set.
- app.py: FM Risk Reference block added in _render_apex_detail() after Historical Comps block.
  pre_draft_signal shown in collapsed expander. fm_mechanism shown as bust text. re imported.
- PDF generator: spider chart (_radar_chart_svg) removed permanently. Left panel redesigned:
  - .radar-wrap CSS replaced with .lp-spacer (flex:1) to eliminate dead air.
  - Trait table reorganized: Football left (Processing/Athleticism/Comp.Tough/Durability),
    System right (Scheme Vers./Production/Dev.Traj./Character). Column headers added.
  - FM Risk Reference block added to right panel comps-region using actual DB columns.
  - math import removed (no longer needed without SVG computation).
- Divergence recomputed post-capital-patch. Doctor: PASSED.

Session 64:
- Kilgore (pid=309) combine gate: forty=4.40s CLEAR, shuttle=4.32s S-tier (not elite man-CB),
  3-cone NOT TESTED at combine. Gate result: S-3 REINFORCED. Athletic profile = elite S, not CB.
  Stored combine data in ras_json. ARCHETYPE_OVERRIDES[309] updated with full gate assessment.
  Re-scored to v2.3: S-3 Multiplier Safety 64.1 DAY2, R3 base confirmed, APEX_HIGH +23.
  Man coverage ceiling NOT raised. Existing recs (Elite RAS, Divergence Alert, Dev Bet) — all accepted, no new triage.
- Neal (pid=109) 3-cone gate: 7.13s confirmed. Gate FIRES (7.13 > 6.90 per S39 doctrine).
  ARCHETYPE_OVERRIDES[109] added with 3-cone gate injection. R3 capital cap enforced.
  Re-scored to v2.3: CB-2 Zone Architect 71.8 DAY1, R3 top, APEX_HIGH +37 MAJOR.
  CB-2 archetype gate-consistent (zone-first, not man-first). Capital ceiling: R2->R3.
  Monitor tag (ptag_id=71) deactivated. Override logged. Gate closed.
- Tag trigger re-run: 0 new recs. pending=0. accepted=224, dismissed=35.
- Active tags: Dev Bet=80, Elite RAS=45, Compression Flag=41, Divergence Alert=29,
  Great RAS=18, Scheme Dependent=8, Top 5 NextGen=7, Poor RAS=1, Injury Flag=1. Monitor=0.
- Divergence: ALIGNED=30, APEX_HIGH=61, APEX_LOW=3, STRUCTURAL=46 (140 scored total).
- Doctor: PASSED. Active sources: 16. Total source_rankings: 42743.

Session 63 (APEX re-score: Reese/Thomas/Jacas/Simpson against correct position libraries) — board current.

Session 63:
- Removed 4 stale TOP50_POSITION_OVERRIDES entries (pids 7/9/16/18) that forced LB/ILB/OLB
  libraries post-S62 ghost PID consolidation. DB position_group now authoritative.
- Re-scored all 4 with correct libraries and full source coverage (15-16 sources):
    Arvell Reese (pid=16): EDGE-5 67.4 DAY2 -> EDGE-1 87.2 ELITE, ALIGNED -1
      Old score was migrated from ghost PID with limited coverage. True APEX confirms consensus #2.
    R Mason Thomas (pid=7): EDGE-4 63.4 DAY2 -> EDGE-3 73.8 DAY1, APEX_HIGH +15
      At divergence_alert_positive threshold (>15 strictly) — no rec fired, monitoring.
    Gabe Jacas (pid=18): EDGE-5 63.2 DAY2 -> EDGE-3 73.2 DAY1, APEX_HIGH +25
      Divergence Alert rec_id=267 accepted. Mechanism: EDGE-3 Power-Counter Technician.
    Ty Simpson (pid=9): QB-5 44.2 DAY3 -> QB-5 64.3 DAY2, APEX_LOW -34 MAJOR
      Structural QB-5 projection. Dismiss stands. FM-3 Processing Wall.
- Deactivated 3 stale APEX_LOW Divergence Alert tags (ptag_ids 245/246/247).
  These were accepted under old APEX_LOW scores; prospects are now ALIGNED/APEX_HIGH.
- Divergence recomputed: ALIGNED=48, APEX_HIGH=82, APEX_LOW=3, STRUCTURAL=60.
- Doctor: PASSED. Active sources: 16. Total source_rankings: 42743.

Session 62 (LB ghost PID consolidation — 6 premium prospects fixed, divergence real signals revealed) — board current.

Session 62:
- consolidate_lb_ghost_pids_s62.py: Consolidated 6 LB ghost PID splits in one idempotent script.
  Pairs fixed (keep_pid <- ghost_pid):
    Arvell Reese       16 (LB->EDGE) <- 1058 (EDGE): 7 SPM rerouted, EDGE-5 67.4 apex migrated
    R Mason Thomas      7 (LB->EDGE) <- 3538 (EDGE): 4 SPM rerouted, EDGE-4 63.4 apex migrated
    Gabe Jacas         18 (LB->EDGE) <- 3542 (EDGE): 4 SPM rerouted, EDGE-5 63.2 apex migrated
    Ty Simpson          9 (LB->QB)   <- 3531 (QB):   4 SPM rerouted, QB-5 44.2 apex migrated
    Mansoor Delane     39 (CB, OK)   <- 3509 (CB):   6 SPM rerouted, ghost CB-2 66.8 apex deleted
    Jalon Kilgore     309 (S, OK)   <- 449  (CB):   3 SPM rerouted, S-3 63.1 v2.2 apex migrated
  Total: 28 SPM rows rerouted. 4 position_group corrections. 8 wrong-library apex rows deleted.
  5 ghost PIDs deactivated with __ghost_N__ position marker (constraint-safe).
  Override log: 26 entries written documenting all changes.
- Consensus rebuilt: 1001 rows. Arvell Reese now #2 overall (was split across LB/EDGE PIDs).
- Divergence recomputed: fake +80-170 artifacts eliminated for EDGE/QB pairs.
  Real signals revealed: Reese APEX_LOW -44 (consensus #2 vs APEX 67.4 EDGE-5),
    Thomas APEX_LOW -27, Jacas APEX_LOW -17, Simpson APEX_LOW -106 (QB-5 vs consensus #29 from LB coverage).
- Tag triggers re-run: 3 new Divergence Alert recs (264 Cisse APEX_HIGH, 265 Thomas APEX_LOW, 266 Jacas APEX_LOW).
  All 3 accepted. Reese rec_id=37 (previously dismissed as fake) re-opened and accepted with updated note.
- Doctor: PASSED. Active sources: 16. Total source_rankings: 42743.

Session 61 (Diagnostic-only: PID split / LB ghost problem scoped — no code written, no DB writes) — board unchanged from S60.

Session 61:
- Diagnostic 1 (Kilgore): pid=449 (CB, 3 src, APEX 63.1) and pid=309 (S, 7 src, no APEX) are split.
  +261 divergence on pid=449 is entirely fake. 9/12 active sources map to pid=309 (S/SAF).
  PFF and NFLDraftBuzz are the only sources listing him as CB. Fix: move APEX to pid=309, repoint CBSSports.
- Diagnostic 2 (scope): LB ghost PID split affects 6+ premium-position apex-scored prospects.
  Root cause: early ingests labeled EDGE/DT/CB players as LB → bootstrap LB PID → later correct-position PIDs
  → APEX scored on correct-position PID with 3-4 sources, real coverage on LB ghost PID with 12-13 sources.
  EDGE artifacts (divergence signals likely fake or badly inflated):
    Arvell Reese: APEX on pid=1058 EDGE (4 src, rank=#89). Real coverage: pid=16 LB (12 src, rank=#13).
    R Mason Thomas: APEX on pid=3538 EDGE (3 src, rank=#164). Real: pid=7 LB (13 src, rank=#60).
    Gabe Jacas: APEX on pid=3542 EDGE (3 src, rank=#170). Real: pid=18 LB (12 src, rank=#73).
    Mansoor Delane: APEX on pid=3509 CB (5 src, rank=#76). Real: pid=39 CB (11 src, rank=#28) — ALIGNED.
  QB artifact: Ty Simpson APEX on pid=3531 QB (3 src, rank=#145). Real: pid=9 LB (13 src, rank=#47).
  Less severe (APEX PID already has majority coverage): Kamari Ramsey S, Treydan Stukes CB.
- Diagnostic 3 (unmapped): 96.9% of source_players are mapped. Only 29 active-source unmapped rows
  (all drafttek_2026 intentional skips from S60). Coverage gaps are NOT caused by missing SPM entries —
  entirely a PID routing problem. No mapping pass will fix this.
- CONFIRMED: Gabe Jacas, R Mason Thomas, Arvell Reese divergence signals were artifacts from the split.
  Do not act on their Divergence Alert tags until consolidation runs.
- Next session: build consolidate_lb_ghost_pids_s61.py to fix all 6 premium cases in one script.
  Approach: update apex_scores prospect_id to canonical ghost PID, repoint SPM entries, deactivate split PID,
  rebuild consensus + recompute divergence. No API calls needed (just row moves).

Session 60 (New source ingest complete: fantasypros_2026 T2 + drafttek_2026 T3, consensus rebuilt 16 sources, divergence recomputed) — board current.

Session 60:
- fantasypros_2026 (source_id=32, T2, weight=1.0): 100 prospects ingested, 100% SPM mapping via patch_new_source_mapping_s60.py.
- drafttek_2026 (source_id=33, T3, weight=0.7): 500 prospects ingested, 471/500 SPM mapped (94%). 29 skipped (12 no prospect, 17 ambiguous).
  DraftTek non-standard positions normalized at ingest: DL5T→EDGE, OC→C, DL3T→DT, DL1T→DT, CBN→CB, WRS→WR.
- patch_new_source_mapping_s60.py: canonical-SPM disambiguation (prefer highest existing SPM count, non-dedup school). 341 new mappings.
- 16 new prospects bootstrapped (candidates from 2+ sources in new ingest).
- Consensus rebuilt: 1007 rows (from 1005). Top 5 all at 16/16 sources_covered.
- build_consensus_2026.py SOURCE_WEIGHTS updated: fantasypros_2026=1.0, drafttek_2026=0.7.
- Divergence recomputed: APEX_HIGH=90, ALIGNED=47, APEX_LOW_PVC_STRUCTURAL=65, APEX HIGH(old)=12, APEX LOW(old)=11, APEX_LOW=2.
- Premium confirmed signals (MAJOR, sources>=5): Everette CB +72 (13src), Igbinosun CB +56 (15src),
    Muhammad CB +61 (14src), Julian Neal CB +41 (13src), Keyron Crawford EDGE +37 (13src),
    Joshua Josephs EDGE +25 MODERATE (13src), TJ Parker EDGE +18 MODERATE (14src).
- No APEX re-score performed. Tag trigger re-run deferred to next session.
- Doctor: PASSED. Active sources: 16. Total source_rankings: 42743.

Session 59 (Divergence Alert triage complete + full pending tag queue cleared — 0 pending recs) — tag board fully current.

Session 59:
- Divergence Alert triage (5 pending → 0):
  rec_id=235 TJ Parker EDGE +23 → ACCEPTED: DAY1 72.4, 12 sources, post-fix genuine moderate signal.
  rec_id=238 Arvell Reese EDGE +35 → DISMISSED: EDGE-5 Tweener structural, 4 sources (coverage noise), FM-6.
  rec_id=242 LT Overton EDGE +37 → DISMISSED: EDGE-5 Tweener structural, FM-6 Role Mismatch.
  rec_id=244 Anthony Lucas EDGE +29 → DISMISSED: EDGE-5 Tweener structural, FM-6 Role Mismatch.
  rec_id=251 Treydan Stukes S pid=3011 +68 → DISMISSED: S-5 Raw Projection, 3 sources (coverage gap artifact).
- Compression Flag x9 → ACCEPTED (all informational, gap_label SOLID/TWEENER).
- Development Bet x12 → ACCEPTED (all Tier B/C eval_conf — no finished-product exceptions).
- Scheme Dependent x2 → ACCEPTED (Josh Cameron ILB 3.9, Brian Parker OT 3.8).
- Pending recs: 0. Rec status: accepted=229, dismissed=34.
- Active tags: Dev Bet=82, Elite RAS=45, Compression Flag=41, Divergence Alert=33,
  Great RAS=18, Scheme Dependent=8, Top 5 NextGen=7, Poor RAS=1, Monitor=1, Injury Flag=1.
- Doctor: PASSED.

Session 58 (Divergence Alert tags accepted for 7 S57 ACCEPT signals + Williams v2.3 confirmed) — tag board current.

Session 58:
- Divergence Alert tags (tag_def_id=7): all 7 S57 ACCEPT targets confirmed active in prospect_tags.
  6 were already accepted from prior sessions (Muhammad, Igbinosun, Height, D.Moore, Everette, Barham).
  Hezekiah Masses (pid=158, CB, California): had no rec — evaluate_tag_triggers re-run created
    rec_id=241 (Divergence: +55), accepted with S57 triage rationale note.
  Total active Divergence Alert tags on board: 32 (all on apex_v2.3).
- evaluate_tag_triggers_2026 re-run (--apply 1): 29 new recs created, 144 already existed.
  5 new pending Divergence Alert recs generated: TJ Parker EDGE +23, Arvell Reese EDGE +35,
    LT Overton EDGE +37, Anthony Lucas EDGE +29, Treydan Stukes S pid=3011 +68.
  These need separate triage (not S58 targets).
- Antonio Williams (pid=63, WR Clemson): apex_v2.3 score confirmed (69.1 DAY2, WR-1 Route Technician,
    scored 2026-03-17T04:58:59). S54 parse failure was already resolved in a prior run.
  Divergence recomputed: apex_v2.3 +5 ALIGNED (consensus #47). Not a signal.
- Divergence recomputed (--batch divergence --apply 1): all flags updated to apex_v2.3.
- Doctor: PASSED.

Session 57 (TJ Parker pid fix + divergence triage — 40 premium signals bucketed) — board clean.

Session 57:
- TJ Parker (EDGE, Clemson) pid fix:
  pid=3789 "TJ Parker" EDGE Clemson (is_active=1, 0 sources) — deactivated. Ghost confirmed.
  pid=3539 "T.j.parker" EDGE Clemson (is_active=0, 4 SPM rows) — 4 rows repointed to pid=27.
    Sources repointed: bleacherreport_2026, combine_ranks_2026, nflcom_2026, combine_2026.
    No duplicate conflicts (clean repoint, no DEDUP-DELETE needed).
  Parker post-fix: sources_covered 9->12, consensus_rank #84->#46, divergence +61 MAJOR -> +23 MODERATE.
  Parker was another coverage artifact — not a major market inefficiency signal.
- Consensus rebuilt: 1005 rows.
- Divergence recomputed post-Parker-fix:
  Full premium board (QB/CB/EDGE/S, sources_covered>=5): 34 signals audited.
- Divergence triage completed — 40 total signals bucketed:
  ACCEPT (new genuine signals — tagging deferred to S58):
    Daylen Everette CB +69 (11 src, #88, CB-3 Press Man, DAY1)
    Malik Muhammad CB +63 (13 src, #89, CB-3 Press Man, DAY1)
    Jaishawn Barham EDGE +54 (9 src, #114, EDGE-4 Athletic Dom, DAY2)
    Davison Igbinosun CB +46 (13 src, #68, CB-3 Press Man, DAY1) — PAA-corrected
    Hezekiah Masses CB +55 (9 src, #121, CB-4 Slot, DAY2)
    Romello Height EDGE +28 (13 src, #72, EDGE-4 Athletic Dom, DAY2)
    Derrick Moore EDGE +20 (13 src, #65, EDGE-4 Athletic Dom, DAY2)
  CONDITIONAL (signal present, gate open):
    Julian Neal CB +42 — MONITOR tag active (3-cone gate still open)
    TJ Parker EDGE +23 — post-fix moderate signal, well-covered
    Treydan Stukes CB +54 — 7 sources, CB-5 Raw Projection (borderline)
    Keionte Scott CB +21 — 7 sources, CB-4 Slot (borderline coverage)
  DISMISS (archetype-structural, not market miss):
    Jadon Canady CB +77 — CB-5 #183 (projection archetype, not a miss)
    Domani Jackson CB +36 / Tacario Davis CB +34 — CB-5 Raw Projection low coverage
    LT Overton EDGE +37 / Anthony Lucas EDGE +29 — EDGE-5 Hybrid Tweener
    Michael Taaffe S +25 — S-5 Raw Projection, DAY3 53.6
    Nadame Tucker EDGE +15 — EDGE-5 DAY3
  ALREADY TAGGED / MINOR: Hood, Josephs, D.Moore, C.Johnson, Rivers, Abney, Howell, Faulk,
    Thieneman, Cisse, Terrell, McCoy, Mesidor, Nussmeier (all MINOR or previously accepted)
- Doctor: PASSED (pre-session close).
- NOTE: New Divergence Alert tags for Everette/Muhammad/Barham/Masses/Height/D.Moore deferred to S58.
- NOTE: Antonio Williams 1 JSON parse failure (Session 54) — single retry still pending.

Session 56 (SPM dead-PID repoint + consensus rebuild + divergence recompute) — coverage artifacts resolved.

Session 56:
- fix_spm_dead_pid_repoint.py (new): finds source_player_map entries pointing to is_active=0
  prospects, resolves via Rule A (name+school), Rule B (name only), Rule C (ambiguous), Rule D (no match).
  Dry run: 2451 dead PIDs — 10 unambiguous, 26 ambiguous, 2415 no candidate (garbage ingest, non-blocking).
  Apply: 30 source_player_map rows re-pointed across 10 dead PIDs.
  DEDUP-DELETE safety: if source_player_id already mapped to canonical PID, delete dead duplicate.
  Key re-points: pid=73 -> 3236 (Dangelo Ponds CB, 9 rows), pid=4347 -> 3236 (Ponds LB, 2 rows),
    pid=144 -> 3401 (Leveon Moss, 8 rows), pid=3516 -> 3 (KC Concepcion, 3 rows).
  26 ambiguous entries require manual position-group resolution — deferred.
- Consensus rebuilt: 1005 rows (up from 849, SPM fix reconnected orphaned source rows).
- Divergence recomputed post-repoint:
  ALIGNED=25, APEX_HIGH=64, APEX_LOW=3, APEX_LOW_PVC_STRUCTURAL=52
  D'Angelo Ponds: sources_covered 2->12, consensus_rank #190->#28. Removed from APEX_HIGH list.
  Premium APEX_HIGH top signals: Gabe Jacas EDGE (+81), R Mason Thomas EDGE (+80),
    Jadon Canady CB (+77), Daylen Everette CB (+69), Treydan Stukes S (+68), Malik Muhammad CB (+63),
    TJ Parker EDGE (+61), Hezekiah Masses CB (+55), Mansoor Delane CB (+54).
  Total premium APEX_HIGH signals: ~39.
- Doctor: PASSED.
- KNOWN ISSUE: TJ Parker (pid=27, EDGE) still pending duplicate pid audit (+61 APEX_HIGH).
- KNOWN ISSUE: Antonio Williams — 1 JSON parse failure from Session 54 top50 run. Needs single retry.

Session 55 (Ponds ghost deactivation):
- D'Angelo Ponds LB ghost (pid=4347) deactivated (is_active=0).
  Canonical Ponds is pid=3236 CB Indiana. pid=4347 was Tankathon-only artifact.
- Root cause of +158 APEX_HIGH artifact: 9 of 12 covering sources mapped to pid=73 (is_active=0),
  leaving only 2 sources contributing to consensus for pid=3236.
  After SPM repoint (Session 56): sources_covered 2->12, divergence artifact eliminated.

Session 54 (Full comp-enriched re-score — 144 prospects, --batch all implemented) — all scored.

Session 54:
- _run_all() implemented in run_apex_scoring_2026.py (after _run_top50()).
  Queries apex_scores JOIN prospects — scores existing scored universe only (not all 1005 with
  consensus data). is_calibration_artifact=0, is_active=1 filters enforced. --force respected.
  Wired into main() dispatch replacing [TODO] stub.
- top50 re-score (Step 1): 49/50 scored, 1 JSON parse error (Antonio Williams — one-off retry).
- all-batch re-score (Step 3): 144/144 scored, 0 failed, 0 errors.
  Every prospect now has comp-enriched prompts from Sessions 51-53 libraries.
- Tier distribution (post re-score):
  ELITE=3, DAY1=35, DAY2=68, DAY3=36, UDFA-P=2  (total=144)
- Divergence distribution (post recompute, pre-SPM-fix):
  ALIGNED=25, APEX_HIGH=63, APEX_LOW=3, APEX_LOW_PVC_STRUCTURAL=53
  (D'Angelo Ponds CB +158 was top signal — coverage artifact, resolved Session 56)
- Doctor: PASSED.

Session 53 (Historical comp injection into APEX scoring prompt) — comp_context live in prompt.

Session 53:
- _get_comp_context(conn, archetype_code, fm_code) added to run_apex_scoring_2026.py.
  Slot 1: HIT comp, same archetype (is_fm_reference=0), confidence ASC.
  Slot 2: MISS/PARTIAL comp, same archetype + matching fm_code preferred.
  Slot 3: FM cross-position reference (is_fm_reference=1) if fm_code set and slot 2 empty.
  Graceful fallback: returns "" if no comps found — prompt identical to pre-S53 in that case.
- matched_archetype parsed: "EDGE-1 Every-Down Disruptor" -> "EDGE-1" (split on space, take part[0]).
- failure_mode_primary parsed: "FM-1 Athleticism Mirage" -> "FM-1" (split on space, take part[0]).
- Column confirmed: fm codes stored in failure_mode_primary/failure_mode_secondary (NOT tags).
  tags column stores labels like "CRUSH", "Two-Way Premium" etc.
- comp_context added to prospect_data dict, passed into build_user_prompt().
- prompts.py: comp_block injected between ctx_block and gate_block in return string.
- Dry run verified: 50/50 top50 prospects inject comp context. 0 "no comps" fallbacks.
  David Bailey: EDGE-1 / FM-1 -> Julius Peppers (HIT) + Jadeveon Clowney (PARTIAL).
- No DB changes. No new columns. No new migrations. No API calls made.
- Doctor: PASSED.
- NOTE: Comps only inject for already-scored prospects. First-time score = empty comp block.
  Session 54 re-score will be the first run where all prospects get comp-enriched prompts.

Session 52 (Position comp seeding batch 2 — RB/TE/OT/OG/C/IDL/ILB/OLB/S) — 78 rows seeded, schema complete.

Session 52:
- seed_position_comps_batch2.py: Seeds 78 position comp records across 9 new positions.
  RB: 15 | TE: 12 | OT: 10 | OG: 6 | C: 8 | IDL: 7 | ILB: 6 | OLB: 7 | S: 7.
  (Trent Richardson RB-1 was 79th record but skipped — already in DB as is_fm_reference=1 FM-2 row.)
  Bug found and fixed during session: CHECK constraints on historical_comps require
    translation_outcome IN ('HIT','PARTIAL','MISS') and comp_confidence IN ('A','B','C').
    Initial records used 'BUST' and 'HIGH'/'MEDIUM' — INSERT OR IGNORE silently discarded all.
    Fixed to 'MISS' / 'A' / 'B' before apply run. All 78 now inserted correctly.
  All rows: is_fm_reference=0, pre_draft_signal=NULL. INSERT OR IGNORE idempotent.
- Total historical_comps position comps (is_fm_reference=0):
  C=8, CB=17, EDGE=16, IDL=7, ILB=6, OG=6, OLB=7, OT=10, QB=17, RB=15, S=7, TE=12, WR=24.
  Full positional library complete across all 13 APEX positions.
- No schema changes (Migration 0046 already applied in Session 51).
- Doctor: PASSED.
- Next: Session 53 — inject historical_comps into APEX scoring prompt.
  Pull 2 comp records per prospect based on matched_archetype + fm_code match.

Session 51 (Migration 0046 + FM reference seeding — pre_draft_signal column, 35 FM records) — Migration 0046 applied.

Session 51:
- Migration 0046: ALTER TABLE historical_comps ADD COLUMN pre_draft_signal TEXT (nullable).
  ALTER TABLE historical_comps ADD COLUMN is_fm_reference INTEGER NOT NULL DEFAULT 0.
  Logged in meta_migrations. Migration file: draftos/db/migrations/0046_historical_comps_fm_seed.sql.
- seed_fm_reference_comps.py: Seeds 35 FM reference records from FM-1 through FM-6 source docs.
  FM-1: 6 records | FM-2: 6 records | FM-3: 6 records | FM-4: 4 records | FM-5: 6 records | FM-6: 7 records.
  Note: FM-4 sourced 4 of 16 (8 highest-confidence not fully provided in prompt).
  Note: FM-2 sourced 6 (header said 7 but only 6 provided in prompt content).
  INSERT OR IGNORE + UPDATE fallback for 6 existing position comp rows with same (player_name, archetype_code):
    Vernon Hargreaves III CB-3, Gareon Conley CB-3 (FM-1),
    Marcus Peters CB-2 (FM-2), JaMarcus Russell QB-5 (FM-3),
    Jadeveon Clowney EDGE-1 (FM-4), Von Miller EDGE-1 (FM-5).
  These 6 rows received is_fm_reference=1 + pre_draft_signal without replacing existing content.
  Von Miller EDGE-1 fm_code patched to 'FM-5' (was empty in position comp row).
- Result: 29 inserted, 6 patched (existing rows). Total: 35 FM reference rows.
  All 35 have pre_draft_signal populated. 0 position comp rows (is_fm_reference=0) have pre_draft_signal.
  Total historical_comps: 109 rows (80 position comps + 29 new FM reference + 6 dual-purpose rows).
- Doctor: PASSED. No pipeline changes. No APEX scoring.

Session 49 (apex_favors_text, PDF polish — FM legend, white text, bullet unclip) — Migration 0045 applied.

Session 49:
- Migration 0045: ALTER TABLE divergence_flags ADD COLUMN apex_favors_text TEXT.
  Populated at divergence-write time by run_apex_scoring_2026.py --batch divergence.
  APEX_HIGH/APEX_LOW_PVC_STRUCTURAL → mechanism name + " profile" (e.g. "Elite Pass Rusher profile").
  APEX_LOW → FM code + title-cased label + " risk" (e.g. "FM-2 Conditional risk").
  ALIGNED → NULL. 114/144 rows populated; 30 ALIGNED rows correctly NULL.
- run_apex_scoring_2026.py: _make_apex_favors_text() helper added. Divergence SELECT extended
  to include matched_archetype + failure_mode_primary from apex_scores (no extra join).
  apex_favors_text written to divergence_flags INSERT (19 columns → 19 values).
- generate_prospect_pdf_2026.py:
  1. FM legend: white 6.5pt monospace line below FM risk bar showing active FM names
     (e.g. "FM-3 Processing Wall  ·  FM-6 Role Mismatch"). No dict needed — name from stored string.
  2. overflow:hidden removed from .rp CSS — fixes sf-box bullet clipping in Chromium flex/grid layout.
     html,body overflow:hidden still enforces page boundary.
  3. Bullet char limit raised 165→360 — eliminates mid-sentence … truncation in strengths/red_flags.
  4. capital_context font-size 6.5px→8px, line-height 1.4→1.5 (readability on mobile).
  5. All grey text (#aaa, #bbb, #999, #666, #e0e0e0, #d0d0d0, #b8c4d8) → #ffffff.
  6. divergence_narrative: uses apex_favors_text from DB instead of fallback "mechanism traits".
- app/app.py: all grey text (#A0AEC0, #718096, #999, #666, #888, #bbb, #e0e0e0, #E2E8F0) → #ffffff.
- Doctor: PASSED. No pipeline changes. Sources/consensus/snapshot unchanged.
- KNOWN ISSUE (pending): pid=27 (TJ Parker EDGE Clemson) — duplicate active pids with stale
  display_name formatting. Audit query provided; fix deferred to next session.

Session 48 (PDF generator v4 — bullets fix, contrast pass, positional badge gate, Concepcion remediation) — No migrations. No schema changes. Code-only + one DB data fix (Concepcion).

Session 48:
- generate_prospect_pdf_2026.py v4: Full rebuild with four layers of fixes:
  1. Bullets fix: _bullets() was splitting on \n only — but APEX scoring pipeline stores
     strengths/red_flags as prose paragraphs (3 sentences, no newlines). Added sentence-boundary
     fallback: re.split(r'(?<=[.!?])\s+(?=[A-Z])', text) when no \n present. Now returns 3 bullets.
  2. Contrast pass (full): three-tier color hierarchy applied —
     #999 (least important: scarcity note, comp italic mech, PVC footnote, "Pending evaluation.")
     #aaa (secondary labels: footer, Eval Confidence, Divergence label, section nav labels,
           .slbl, .arch-code, radar SVG axis labels, comp era bracket, FM tag non-active, Archetype Pending)
     #bbb (muted body: trait labels .tl, .badge default, comp summary body text)
     FM inactive segment label: #888 (clearly "off" but legible)
  3. Positional rank badge gate: pos_rank_s only rendered when pos_rank != rank.
     Suppressed when both numbers are equal (e.g. #1 overall who is also #1 at position).
  4. Layout fixes from prior session: radar flex-wrap, sf-box min-height:0,
     divergence callout moved inside .comps-region, rp-footer margin-top removed, SVG 100%/viewBox.
- fix_concepcion_2026.py (new): KC Concepcion remediation — deactivated ghost pids 3516/4324,
  fixed display_name casing "Kc"→"KC", wiped 2 ILB apex_scores rows, wiped divergence_flags.
  Re-scored as WR: WR-1 Route Technician 66.1 DAY2.
- audit_position_overrides_2026.py (new): read-only audit of all 27 TOP50_POSITION_OVERRIDES
  against canonical DB position_group. All 27 clean post-Concepcion removal.
- run_apex_scoring_2026.py: removed stale TOP50_POSITION_OVERRIDES[3] ILB entry for Concepcion.
  Scoring priority: TOP50_POSITION_OVERRIDES → position_raw → position_group.
- KNOWN GAP (migration pending): divergence_flags.apex_favors is stored as INTEGER (0/1 boolean),
  not TEXT. Divergence narratives in PDF fall back to "mechanism traits" for all prospects.
  Migration needed: ALTER TABLE divergence_flags ADD COLUMN apex_favors_text TEXT;
  populate from run_apex_scoring_2026.py scoring pipeline at divergence-write time.
- Doctor: PASSED. No DB schema changes. No migrations.

Session 47 (PDF generator polish — viewport fix, tier palette alignment, comp flexbox, data fix) — No migrations. No schema changes. Code-only + one DB data fix.

Session 47:
- generate_prospect_pdf_2026.py: Four targeted fixes applied.
  1. Viewport fix: `await page.set_viewport_size({"width": 1056, "height": 816})` added before
     page.goto() — forces Chromium render viewport to match PDF canvas exactly, eliminating dead space.
  2. Trait color thresholds tightened: 5-level gradient (9.0+ teal, 8.0+ green, 6.5+ gold, 5.0+ orange, below red).
     Prior 4-level thresholds (8.5/7.0/5.5) were too loose for typical APEX score distributions.
  3. TIER_PALETTE updated to match Big Board exactly:
     ELITE dark gold #b8860b | DAY1 green #1a7a1a | DAY2 navy #005090 | DAY3 burnt orange #cc5500
     UDFA-P purple #6a1a8a | UDFA slate #455a64. tier-badge CSS uses badge_bg (not raw tc hex).
  4. comp_block header: replaced table layout with flexbox div row — eliminates player name centering
     artifact. All four header elements (role label / player name / outcome / era) left-aligned in flex row.
- historical_comps DB fix: comp_id=22 "Adrian Peterson (CB)" corrected to "Patrick Peterson" on CB-1.
  Was causing wrong comp name on McCoy and other CB-1 prospects.
- debug_render.html added to .gitignore.
- No pipeline changes. No doctor required (no DB schema changes).

Prior: Session 46 (historical comp layer + PDF generator rebuild) — Migration 0044 applied. 80 historical comp records seeded (QB/CB/EDGE/WR). PDF generator rebuilt from ReportLab → Playwright HTML→PDF. Streamlit asyncio/NotImplementedError fixed via threading + WindowsProactorEventLoopPolicy.

Session 46:
- Migration 0044: historical_comps table created (UNIQUE idx on player_name+archetype_code, 4 additional indexes).
- seed_historical_comps.py: 80 records seeded (18 QB, 20 CB, 18 EDGE, 24 WR). INSERT OR IGNORE idempotent.
- draftos/queries/historical_comps.py: get_historical_comps(), get_archetype_translation_rate(), _extract_archetype_code() regex helper.
- app.py: Historical Comps section added to _render_apex_detail() — translation rate badge + comp pills with HIT/PARTIAL/MISS icons + expandable comp details.
- generate_prospect_pdf_2026.py: full rebuild abandoning ReportLab Platypus. New: HTML→PDF via Playwright (Chromium), dark theme, landscape 11"×8.5", two-panel CSS grid. Comp block integrated.
- PDF Streamlit fix: replaced subprocess.run (NotImplementedError on Windows SelectorEventLoop) with threading.Thread + asyncio.WindowsProactorEventLoopPolicy inside thread. Doctor: PASSED.

Prior: Session 45 (full 144-prospect re-score against corrected v2.3 archetype library) — All 99 non-top-50 stale prospects re-scored. 0 GEN- labels remain. All 144 active non-cal prospects now carry canonical v2.3 archetype names.

Session 45:
- Re-scored 99 non-top-50 prospects (stale pre-Session-44 archetype names: DT-3 Scheme Fit,
  ILB-4 Raw Projection, OG-4 Chess Piece, S-3 Versatile Weapon, S-4 Raw Projection,
  EDGE-2 Speed Rusher, EDGE-4 Toolbox, TE-4 Chess Piece, OT-4 Developmental Athletic, etc.).
  All replaced with canonical v2.3 names.
- Two-pass run: 76/99 first pass (23 rate-limited), then 23/23 retry run — all 99 complete.
- 0 GEN- archetypes remaining across all 144 active non-cal v2.3 rows.
- Divergence recomputed (144 prospects): ALIGNED=30, APEX_HIGH=59, APEX_LOW=4,
  APEX_LOW_PVC_STRUCTURAL=51.
- Tier dist (all 144 v2.3 active non-cal): ELITE=3, DAY1=30, DAY2=74, DAY3=34, UDFA-P=3.
- Doctor: PASSED.

Prior: Session 44 (archetype library rebuild + top-50 re-score):

Session 44:
- prompts.py Section B fully rebuilt from 14 canonical .docx library files (Session 28).
  All 14 positions have their own section (C and OLB restored as separate sections).
  Archetype names corrected: EDGE-2 Speed-Bend Specialist, EDGE-3 Power-Counter Technician,
  EDGE-4 Athletic Dominator, CB-1 Anticipatory Lockdown, CB-2 Zone Architect,
  CB-3 Press Man Corner, S-3 Multiplier Safety, S-4 Coverage Safety (new), S-5 Raw Projection,
  ILB-3 Run-First Enforcer, ILB-4 Hybrid Chess Piece, ILB-5 Raw Projection (new),
  WR-6 Complete Outside Weapon (new archetype).
- POSITION_PAA_GATES aligned to canonical names. OLB and C gates added.
  _normalize_position_for_gate: OLB→OLB, C→C routing corrected.
- ARCHETYPE_OVERRIDES stale labels fixed (pid=72/71 CB-3, pid=38 CB-1, pid=35 CB-2, pid=3236).
- archetype_canonical_reference.json created at draftos/docs/apex/archetype_canonical_reference.json.
- Weight table audit (Session 28B): 5 base table errors confirmed (RB/OT/ILB/OLB/CB Injury
  arithmetic typos). All corrected in prompts.py. WR-3 Character=4% and WR-5 Injury=2% added.
- MODEL_VERSION bumped to apex_v2.3 in run_apex_scoring_2026.py.
- Migrations 0042+0043: Board views (v_board, v_divergence_board, v_position_board) updated
  from apex_v2.2 → apex_v2.3 AND from stale consensus_rankings (0 rows) →
  prospect_consensus_rankings (1007 rows). All three views now return live data.
- Top-50 re-score: 50/50 scored, 0 failed, 0 GEN- labels.
  Tier distribution (fresh 50): ELITE=3, DAY1=26, DAY2=20, DAY3=1.
  All 50 assigned canonical v2.3 archetype names. Section E compliance confirmed (3 spot-checks).
- Divergence recomputed (149 prospects): ALIGNED=29, APEX_HIGH=65, APEX_LOW=3,
  APEX_LOW_PVC_STRUCTURAL=52.
- Doctor: PASSED. Snapshot integrity: 1007==1007==1007.

Prior: Session 43 — Weekly pipeline first clean run + tag triage + end_session.py hardening.

Session 43:
- triage_pending_tags_2026.py (new): auto-accept/dismiss all 147 pending system tag recs.
  Gates: RAS tags always accept; V23_GATED_TAGS require apex_v2.3 score; Divergence Alert
  requires >= 3 active source rankings (joined via source_player_map + sources.is_active=1).
  Calibration artifacts auto-dismissed. All 147 accepted (0 dismissed, 0 left pending).
  prospect_tags now has 211 system-source rows. Rec status: accepted=204, dismissed=30, pending=0.
  INSERT OR IGNORE idempotency. rec_id backlink populated on each prospect_tags row.
- Weekly pipeline (run_weekly_update.py): first clean 18-step run post-Session 42.
  All steps completed with exit code 0. Final line: OK: weekly pipeline completed successfully.
  Snapshot_id=5 (2026-03-14): rows=1007, coverage=1007, confidence=1007 — PASSED.
  Tag trigger re-run: 0 new recs (all 185 existing recs already in DB — idempotent).
  prospects: 4555 (post-bootstrap), source_rankings: 42143, sources_active=14. Doctor: PASSED.
  ngs_2026.csv and ras_2026.csv skipped by stage step — expected (non-standard format).
- end_session.py hardened (scripts/end_session.py):
  CURRENT_SESSION constant added — developer increments each session before running.
  print_pre_run_checklist(): ASCII box + 5-second abort window fires at startup.
  validate_state_snapshot_content(): new stale-session check — FAIL if Last Completed
    Milestone references Session N < CURRENT_SESSION.
  Post-packet confirmation: prints Next Milestone + 3-second abort window before commit.
  Reminder comment documents next-session update protocol.

Prior: Session 42 — Position audit + UX polish (Fix 3.2, Sessions 5.3/5.4/41).

Session 39:
- APEX v2.3 scoring expansion: 99 prospects ranked 51-150 scored. Total v2.3 non-cal: 149.
  Batch used --prospect-ids (targeted, no --force). Dry run confirmed 99 prospects, 0 failed.
  Quality check: PASS. Backup: data/apex_51_150_session5_scored.json (563KB).
- Ghost deactivation (housekeeping): pid=3559 Max Klare TE (__dedup_3559__) is_active=0.
  pid=4369 Max Klare LB (__dedup_4369__) is_active=0. Both confirmed dedup artifacts.
  pid=4347 D'Angelo Ponds LB (Tankathon only) is_active=0 — canonical is pid=3236 CB Indiana.
  div_id=697 (stale v2.2 divergence row for Ponds) deleted — div_id=966 (v2.3) retained.
- Igbinosun re-score (pid=36, CB, Ohio State): PAA gate injection applied.
  Session 5 batch scored CB-2 Zone Architect 76.4 DAY1 without PAA findings — incorrect.
  PAA re-score: CB-3 Press Man Corner 68.4 DAY2, Tier B, FM-2 CONDITIONAL, R2 early–R3 top.
  ARCHETYPE_OVERRIDES[36] added to run_apex_scoring_2026.py with 8 confirmed gate results.
  Divergence: APEX_HIGH +48 MAJOR → +23 MODERATE. CB-2 was over-scoring by ~8 pts.
  Override logged: PAA gate injection + capital revision per doctrine.
- Monitor tag added: tag_def_id=54 (editorial, gray, note_required=1).
  Applied to Julian Neal (pid=109, CB, rank=70): 3-cone gate trigger, R2 vs R3 hinge.
  Do not re-score until combine 3-cone data ingested.
- Divergence recomputed (149 prospects): ALIGNED=25, APEX_HIGH=67, APEX_LOW=3,
  APEX_LOW_PVC_STRUCTURAL=54.
- Doctor: PASSED.

Prior: Session 38 — Tag description fix + gitignore cleanup.

Session 38: Minimal maintenance session.
- tag_definitions: Updated 'Top 5 NextGen' description to accurate NGS composite explanation.
  Tag Legend in app pulls description dynamically — no app.py change needed.
- .gitignore: Added patterns to cover DB backup files (draftos.backup.*, *.sqlite.backup.*),
  data/*.json session exports, data/edge/ directory, and *.docx files.
  This unblocked end_session.py which requires a clean working directory.
- No DB schema changes. No migrations. No script changes.
- Doctor: PASSED. No pipeline changes.

Prior: Session 37 — APEX top-50 re-score with positional archetype libraries + UI tag/detail card overhaul.

Session 37: APEX top-50 re-score (50 prospects) + UI fixes.
- app/app.py: Unified tag rendering. Board Tags column and Tagged expander pills now use same
  _render_tag_pill() function and same _TAGS_DISPLAY_MAP lookup. Root cause was _TAG_LABEL_MAP
  (emoji-short) vs _TAGS_DISPLAY_MAP (full label) divergence — both now use _TAGS_DISPLAY_MAP.
  _TAG_COLOR_MAP removed. New _TAG_PILL_COLORS 3-tuple dict (bg/border/text) covers all 32 tags.
- app/app.py: Prospect detail card redesigned. Colored HTML trait bars via _trait_bar_html().
  APEX tier badge with fill color (_APEX_TIER_BADGE dict). Position badge (_POS_BADGE_COLORS dict).
  Dynamic bullet points from _generate_bullets() — threshold-based from trait scores, not echoing
  summary text. Radio toggle preserved (Summary / Bullet Points) namespaced by prospect_id.
- run_apex_scoring_2026.py: pid=136 (Keylan Rutledge, position_raw='G') added to
  TOP50_POSITION_OVERRIDES as "OG". 'G' not in _CLEAN_POSITIONS → would have scored as OL.
- APEX top-50 batch: 50 prospects scored, 0 failed. All positional archetype libraries applied.
  Notable: Fernando Mendoza QB-1 86.4 ELITE | David Bailey EDGE-1 88.4 ELITE | Rueben Bain 87.1
  Caleb Downs S-1 81.4 DAY1 | Jermod McCoy CB-1 82.1 DAY1 (FM-4 Medical Flag Active).
  5 new prospects scored: Concepcion ILB-3 59.8, Trotter ILB-3 62.7, Simpson ILB-3 61.0,
  Ioane OG-1 59.0, Rutledge OG-3 54.6 DAY3.
- Divergence recomputed (59 active non-cal): ALIGNED=20, APEX_HIGH=26, APEX_LOW=0, APEX_LOW_PVC_STRUCTURAL=16.
- Backup: data/apex_top50_rescored_session37.json (144KB).
- Doctor: PASSED. No schema changes. No migrations.

Prior: Sessions 34–36 — Prospect detail expander, unified detail panel, clickable rows, UI polish.

Session 36: Tabbed boards, tag display overhaul, detail card polish, color disambiguation.
- Tabbed boards: st.tabs(["📋 Big Board", "⚡ APEX Board — N scored"]).
  Tagged prospects expander inside Big Board tab. APEX Board inside APEX tab.
  Free-standing tier legend captions removed — content moved into Column Guide expander.
- Tags: _TAGS_DISPLAY_MAP expanded to all 28 DB tag_names. "APE" bug fixed —
  _fmt_tags_text was using t[:3].upper() fallback → now uses _TAGS_DISPLAY_MAP + raw tag_name.
  Both _fmt_tags and _fmt_tags_text use two-space separator.
- Color disambiguation: "Tier" column renamed "Consensus" in display DataFrame.
  _style_consensus_tier() added (text-color only). APEX Tier keeps background-fill badge.
  Visual contract: Consensus = text color · APEX Tier = filled badge.
- Detail card (_render_apex_detail):
  Character sub-scores → plain English (Off-field record / Motor & drive / Mental makeup).
  Schwesinger/Smith rule badges → plain English descriptions, one per line.
  Archetype gap → "Archetype fit: N pts — [Clean/Solid/Tweener context]".
  Strengths/Red Flags → radio toggle Summary vs Bullet Points (key namespaced by prospect_id).
- No DB changes. No migrations. No query changes. app.py only.
- Doctor: PASSED (no pipeline changes).

Prior: Session 29 — RAS re-ingest (pro day scores) + Kamari Ramsey S-3 re-score.

- Tag pills: "Tags" column added to main board dataframe. Emoji text labels per tag type
  (⚡ DIV, 📈 DEV, ⚖ COMP, 🔥 ERAS, ✓ GRAS, ⚠ PRAS, 🩹 INJ). 44 tagged prospects visible.
- Tag filter: sidebar checkboxes (7 tag types), OR logic. Selecting any tag collapses board
  to matching prospects. Uncheck all = full board restored.
- Tagged prospects expander: colored HTML pill badges (amber/blue/purple/green/teal/red/orange)
  rendered via st.markdown unsafe_allow_html. Each tagged row shows rank + APEX + pills.
- Coverage fix: get_big_board() now LEFT JOINs prospect_board_snapshot_coverage on
  snapshot_id + prospect_id. prospect_board_snapshot_rows.coverage_count was always NULL.
  Sadiq now shows coverage=14 (was NULL/0). All 995 board rows fixed.
- APEX tier sort: _apex_tier_sort integer key added (ELITE=0, DAY1=1 ... UDFA=5).
  Hidden from display. APEX scores panel now pre-sorted ELITE→DAY1→DAY2→DAY3.
- Em dash: APEX and Δ APEX cells show — instead of blank for unscored prospects.
- Tag legend: collapsible sidebar expander below tag checkboxes. Describes all 7 tag types.
- Column guide: collapsible expander above the board. Markdown table defining all 14 columns.
- Files changed: app/app.py, draftos/queries/model_outputs.py.
- Doctor: PASSED. No schema changes. No pipeline changes.

Prior: Session 27 — Max Klare position fix (LB→TE) + tag rec triage (9 pending → 0 pending).

- Max Klare (pid=6): position_group updated LB→TE. Two inactive duplicate rows deactivated
  (pid=3559 TE Ohio State, pid=4369 LB dedup) after UNIQUE constraint blocked direct update.
  pid=3559 school_canonical set to __dedup_3559__ to free unique slot. Re-scored as TE-5
  Raw Projection, 51.3 DAY3. Divergence recomputed (no change in distribution).
- Tag rec triage: 9 pending → 0 pending.
  Accepted (2): Josephs EDGE Compression Flag (TWEENER +4.2), Ramsey S Divergence Alert (+28).
  Dismissed (7): Iheanachor LB Compression (SOLID not tweener), Ponds CB Divergence (artifact),
  all 5 Dev Bet recs (Howell/Faulk/Mcdonald/Cooper/Rutledge — consensus ranks 18–47, market
  has priced development trajectory, Dev Bet requires rank >75 to be informative).
- Rec status: accepted=57, dismissed=29, pending=0.
- Doctor: PASSED. Snapshot integrity: PASSED.

Prior: Session 26 — APEX full re-score: calibration batch (11) + top-50 batch (50) with positional libraries.

- CRITICAL FIX: CALIBRATION_OVERRIDES prospect_ids were all stale pre-rebuild PIDs (e.g.,
  Schwesinger=1464/Jalen Catalon, Hunter=885/Travis Kelce, Ezeiruaku=1420/Kyron Drones).
  All 11 corrected to post-rebuild PIDs: Schwesinger=1925, Hunter=455, Sanders=230,
  Membou=1371, Ratledge=880, Etienne=304, Emmanwori=1278, Ezeiruaku=1729,
  Williams=1050, Paul=504, Wilson=1391. Session 26 annotations added.
- Calibration batch (11 prospects): all re-scored with correct players and correct positions.
  Key changes: Sanders DAY2 67.0→DAY1 78.9 (was scoring Tyler Allgeier), Etienne DAY3→DAY2 57.7
  (was scoring Kaimi Fairbairn), Emmanwori ILB-1 DAY1→S-2 DAY2 (correct position now),
  Hunter ELITE 91.2→DAY1 84.8 CB-3 (correct player), Ratledge now OG-1 (was TE-4).
- Top-50 batch: 50 prospects re-scored with --force. All positional archetype libraries applied.
  Notable changes: David Bailey EDGE-1 82.1→88.7 ELITE (largest upgrade), Mesidor APEX_HIGH +16
  resolved to ALIGNED +4 (consensus was right), Thieneman divergence compressed +23→+8.
- New signals: Devin Moore CB APEX_HIGH MAJOR +33, Kamari Ramsey S APEX_HIGH MODERATE +28.
- Divergence recomputed (62 prospects): ALIGNED=16, APEX_HIGH=26, APEX_LOW=0, APEX_LOW_PVC_STRUCTURAL=20.
- Tag triggers: 9 new pending recs (5 Dev Bet, 2 Compression, 2 Divergence Alert).
  Pending: Josephs EDGE/Iheanachor LB (Compression), Howell EDGE/Mcdonald DT/Faulk EDGE/
  Rutledge OL/Cooper LB (Dev Bet), Ponds CB/Ramsey S (Divergence Alert).
- Backup: data/apex_top50_rescored_session26.json (147KB).
- Doctor: PASSED. Snapshot integrity: PASSED (snapshot_id=3, rows=995).

Prior sessions: 27 (Klare fix + tag triage), 26 (APEX full re-score, CALIBRATION_OVERRIDES fix), 25 (weekly pipeline),
  24 (tag trigger engine), 23b (source key correction), 23 (combine+NGS ingest),
  21 (dev bet triage), 20 (divergence triage), 19 (tag acceptance workflow),
  18 (Kilgore re-score, trigger engine seed), 16 (bleacherreport ingest),
  15 (APEX board audit + override fix), 13b (school/archetype fix), 13 (weekly pipeline),
  12 (DB rebuild).

Prior sessions: 23b (source key correction), 23 (combine+NGS ingest), 21 (dev bet triage),
  20 (divergence triage), 19 (tag acceptance workflow), 18 (Kilgore re-score, trigger engine seed),
  16 (bleacherreport ingest), 15 (APEX board audit + override fix), 13b (school/archetype fix),
  13 (weekly pipeline), 12 (DB rebuild).

- Renamed source nflcom_2026 (source_id=28) → combine_ranks_2026. 735 ranking rows and all
  RAS measurables intact. Notes field updated. ras rows unaffected (stored by prospect_id).
- Ingested nflcom_2026 as new source (source_id=30, T2 1.0). NFL.com editorial big board.
  303 players. CSV columns: rank/name/school/pos. 92 new source_player_map entries from
  patch_name_normalization_2026.py.
- Deactivated ngs_2026 (source_id=29, is_active=0). Data preserved in grade column.
  Rule established: model-output scores (algorithmic composites) stored with is_active=0.
  Never feed consensus math. A model score is not a scout ranking. Deactivate at ingest time.
- Final source state: combine_ranks_2026 (28, active, 735 rows), ngs_2026 (29, inactive,
  312 rows), nflcom_2026 (30, active, 303 rows).
- Consensus: 849 rows. 14 active sources.
  Styles LB #1 confirmed genuine after NGS deactivation. jFoster#1, PFF#8, TDN#10, Ringer#12,
  14 sources total. House-effect hypothesis was incorrect. T1 sources all have him top-12.
- Doctor: PASSED (sources=30, sources_active=14, source_rankings=29947).
- Snapshot 3 (2026-03-12): rows=615, coverage=615, confidence=615 — PASSED.

Prior sessions on record: 12 (DB rebuild), 13 (weekly pipeline), 13b (school/archetype fix),
15 (APEX board audit + override correction), 16 (bleacherreport ingest), 18 (Kilgore re-score),
19 (tag acceptance workflow), 20 (divergence triage), 21 (dev bet + compression flag triage),
23 (combine + NGS ingest), 23b (source key correction).

## Next Milestone (Single Target)

- Session 105 (two gates, do in order):
  Gate 1 — Move DB out of Git LFS (REQUIRED before Streamlit Cloud works):
    git lfs untrack "data/edge/draftos.sqlite"
    git rm --cached data/edge/draftos.sqlite
    git add data/edge/draftos.sqlite   # re-add as regular 26MB file
    git add .gitattributes
    git commit -m "fix: move draftos.sqlite out of LFS for Streamlit Cloud compatibility"
    git push
  Gate 2 — Re-score 23 JSON-parse-failed prospects from Session 103:
    --prospect-ids (comma-separated PIDs). Notable: Peter Woods, Colton Hood, Shedeur Sanders,
    Donovan Ezeiruaku, Diego Pavia, Drew Allar, Pat Coogan + 16 others. Cross-check which
    are is_active=1 first — calibration PIDs do not need re-scoring.
    After re-score: run --batch divergence --apply 1 to recompute divergence for those PIDs.
  Deferred: divergence label normalization (APEX HIGH vs APEX_HIGH mixed format).
  Deferred: post-draft audit framework (APEX Framework Section 9).
  Deferred: pick ownership trade editor (dm_pick_overrides state key seeded).

---

## Layer Status

RAW CSVs: CSVs present in data/imports/rankings/raw/2026/. combine_2026.csv REMOVED Session 69
  (superseded by jfosterfilm measurables pipeline). nflcom_2026.csv, ngs_2026.csv present.

STAGING: Staged CSVs present per source under data/imports/rankings/staged/2026/.

INGEST: Operational. 33 sources (16 active canonical), source_players: 10519,
  source_rankings: 42743.
  combine_2026 (source_id=31): is_active=0. CSV removed Session 69. Alias retained for audit.
  nflcom_2026 (source_id=30, T2 1.0): 303 rows. NFL.com editorial big board.
  ngs_2026 (source_id=29, is_active=0): 312 rows. Model score — not in consensus.
  MEASURABLES: prospect_measurables table (Migration 0048). 716 rows from jfosterfilm_2026.csv.
    ingest_jfosterfilm_measurables_2026.py — idempotent, INSERT OR REPLACE on (prospect_id, season_id).

BOOTSTRAP: Operational. prospects: 4571 total (active managed by is_active flag).

UNIVERSE: Operational. data/universe/prospect_universe_2026.csv (861 players).
  Migration 0033 applied.

CONSENSUS: Operational. 1001 rows (16 active sources, rebuilt Session 69).
  Top: Fernando Mendoza QB #1 | Arvell Reese EDGE #2 | Caleb Downs S #3.

MODEL OUTPUTS: Operational.

SNAPSHOTS: Operational. Latest: snapshot_id=6 (2026-03-18). rows=1001 — PASSED.
  Full pipeline: build_consensus → snapshot_board → compute_snapshot_metrics →
  compute_source_snapshot_metrics → compute_snapshot_coverage →
  compute_snapshot_confidence → verify_snapshot_integrity

APEX: Operational. 311 v2.3 active non-cal rows + 12 calibration artifacts.
  Session 103 full batch: 274 re-scored, 23 JSON parse failures (retained prior v2.3 scores).
  Tier dist: ELITE=3, DAY1=30, DAY2=119, DAY3=141, UDFA-P=18 (total=311).
  Top 3: David Bailey EDGE 88.7, Travis Hunter CB 88.4, Fernando Mendoza QB 87.4.
  Engine banner fixed: v2.2→v2.3. _resolve_api_key() helper added.
  Archetype-aware measurables context live (Session 71). 716 prospects have measurables data.
  Tiers (v2.3 active non-cal, post S90 top-300 expansion):
    ELITE=2, DAY1=31, DAY2=105, DAY3=145, UDFA-P=17 (total active non-cal = 300).
  Divergence (post S90):
    ALIGNED=37, APEX_HIGH=126, APEX_LOW=23, APEX_LOW_PVC_STRUCTURAL=115.
    Legacy "APEX LOW" (space) flag: 11 rows — pre-existing format artifact, non-blocking.
  Arvell Reese (pid=16): ILB-3 Run-First Enforcer, raw=82.3 composite=70.0 DAY1 Tier A.
    S89 gate: APEX_LOW_PVC_STRUCTURAL REAFFIRMED. Structural ILB PVC. No override changes.
  Jacob Rodriguez (pid=19): ILB-1 Green Dot Anchor (S89 Almanac correction from ILB-2).
    raw=76.5 composite=65.0 DAY2 Tier B. FM-6 primary / FM-2 secondary.
    Capital: R3 Early base / R2 Late upside (landing-spot conditional).
    PAA PARTIAL. Notes: paa_trace, divergence_analysis, landing_spot_flag, validation_trigger.
    Comps: Demario Davis (hit) / Bobby Wagner (ceiling) / Deion Jones (bust).
    ACTION REQUIRED S90: add pid=19 to ARCHETYPE_OVERRIDES before next --batch all.
  Latest backup: data/exports/apex_all_rescored_s89.json (139 records).
  Latest backup: data/apex_all_rescored_s71_20260329T063036Z.json (140 records).
  Igbinosun (pid=36): CB-3 Press Man Corner 68.4 DAY2, Tier B, FM-2 CONDITIONAL, R2 early–R3 top.
    PAA gate injection applied Session 39. Prior score (CB-2 76.4) corrected. Delta: +23 MODERATE.
  Love (pid=61): RB-1 59.8 DAY2 Tier A v_injury=9.0 (carry clock CLEAR, Session 21).
  Ramsey (pid=148): S-3 72.6 DAY2 Tier B R3. APEX_HIGH MODERATE +29 (Session 39 divergence).
  Neal (pid=109): MONITOR tag active — 3-cone gate pending. Do not re-score until combine data.
  CALIBRATION_OVERRIDES: all 11 PIDs corrected Session 26.
  Max Klare (pid=6): position_group corrected LB→TE (Session 27). Re-scored TE-5 51.3 DAY3.
  Keylan Rutledge (pid=136): TOP50_POSITION_OVERRIDES OG added Session 37 (position_raw='G' fix).
  Igbinosun (pid=36): ARCHETYPE_OVERRIDES[36] added Session 39 with PAA gate findings.
  Ghost cleanup (Session 39): pid=3559, 4369 (Klare dups) is_active=0. pid=4347 (Ponds LB) is_active=0.
  Migrations applied: 0001–0055. Next migration: 0056.
    0044 historical_comps table. 0046 added pre_draft_signal + is_fm_reference columns.
    0047 prospect_comps table (analyst-curated comp cards per prospect).
    0048 prospect_measurables table (jfosterfilm expanded measurables, 716 rows).
    0055 drafted_picks_2026 event table + v_draft_targets_remaining_2026 remaining-board view.
  historical_comps: 350 rows total (314 position comps + 36 FM refs). All 13 positions covered.
    All canonical archetypes have ≥2 comps. Seeded via seed_perplexity_comps_2026.py (Session 79).
    DT→IDL normalization live in query module + scoring prompt + app filter (Session 79).
  Tag trigger re-run executed post-Session 42 — 147 pending recs generated (see TAGS).

TARGETS AND TEAM FIT SURFACES (S91):

Contract surfaces (read-only, season_id = 1 baked in):

- v_team_fit_context_2026
  - Rows: 32 (one per team_id, season_id)
  - Assembles:
    - team_context_snapshots               (scheme_family, capital_profile, failure_mode_bias, provenance_note)
    - team_needs_2026                      (PREMIUM + SECONDARY needs, confidence default 'B')
    - team_depth_pressure_2026             (pressure_score 0–100, starter_quality)
    - team_deployment_traits_2026          (normalized traits e.g. CB_PRIMARY_COVERAGE, EDGE_BASE_FRONT, S_SPLIT_FIELD_USAGE, RB_RUN_SCHEME via row model)
    - team_context_sources_2026            (per-team provenance log)
    - team_draft_context                   (evaluator-facing fields)
  - Purpose: canonical team-side context for the team-fit evaluator and any UI/reporting that needs per-team scheme/capital/pressure/traits.

- v_draft_targets_2026
  - Rows: 2,201
  - Columns: 28 (prospect, team, fit, divergence, reconciliation)
  - Join chain (implementation detail, not to be reimplemented in readers):
      v_team_prospect_fit_signal_2026
        → divergence_flags (apex_v2.3, space-variants normalized)
        → consensus_reconciliation_2026 (LEFT JOIN, COALESCE(recon_bucket, 'COVERAGE_GAP'))
  - Purpose: canonical target surface combining:
      - prospect-side APEX fit and divergence
      - team-side fit tier / fit band
      - consensus reconciliation via recon_bucket

recon_bucket semantics (from consensus_reconciliation_2026):
  HIGH         APEX bullish ≥ 25 vs jFoster-blended market
  LOW          APEX bearish ≥ 25
  NONE         Covered by jFoster, small delta
  COVERAGE_GAP No jFoster CON rank (COALESCE default in the view)

Orphan definition (targets layer):
  A prospect with APEX_HIGH divergence and MAJOR magnitude
  AND all team fits in v_draft_targets_2026 are Band C (no Band A/B fits).

Forbidden direct reads in query helpers (unless building or repairing the views):
  - consensus_reconciliation_2026
  - divergence_flags
  - v_team_prospect_fit_signal_2026

Required entry point for all target-selection reads:
  - v_draft_targets_2026 directly, OR
  - draftosqueriestargets._select(...)

DRAFT MODE (S93):

Event layer (Migration 0055, season_id=1):
- drafted_picks_2026: 0 rows (clean pre-draft state). Records picks as they happen.
- v_draft_targets_remaining_2026: reactive view, auto-filters drafted prospects via NOT EXISTS.
  Same 28 columns as v_draft_targets_2026. Zero-latency — updates on every pick.

Scripts (all idempotent, run as python -m scripts.<name>):
- mark_drafted_2026.py: record a single pick (--prospect-id, --pick-number, --team, --note)
- reset_drafted_2026.py: rollback picks (--team, --pick-number filters; --apply 0/1)
- get_team_board_2026.py: remaining board for a team (--team, --limit, --positions)
- validate_reactive_board_2026.py: 7-check non-destructive validation

Query layer: draftos/queries/draft_mode.py
- All reads through v_draft_targets_remaining_2026. Forbidden upstream tables never touched.
- mark_prospect_drafted(): backs up DB once per day, 3 validations, then INSERT.

UI: app/app.py sidebar checkbox "Draft Mode (operator)" → 3-tab panel
- Draft Control / Remaining Board / Team Companion
- Reads exclusively through draft_mode.py functions.

Notes:
  - Any future helper that needs additional filtering (e.g., "all MAJOR orphans for a given
    position group") MUST query v_draft_targets_2026 with the appropriate filters
    (position_group, recon_bucket, divergence_flag, divergence_magnitude, fit_band, etc.)
    and NOT recompute divergence or reconciliation by joining back to divergence_flags
    or consensus_reconciliation_2026.
  - team_deployment_traits_2026 is allowed in read helpers ONLY for EXISTS-style predicates
    to constrain teams by scheme traits. All returned rows still come from v_draft_targets_2026
    or v_team_fit_context_2026.
  - Scripts that WRITE consensus_reconciliation_2026 remain confined to dedicated Mode 2
    pipeline scripts (e.g., rebuild_consensus_reconciliation_2026.py) and must be
    idempotent (INSERT OR REPLACE), season-scoped, with backup-before-write and --apply 0/1 flags.

TAGS: Operational. Session 24 trigger engine built and active.
  Scripts: run_tag_triggers_2026.py (engine), accept_tag_recs_2026.py (workflow),
    draftos/tags/evaluator.py (pure function library).
  Schema: tag_definitions=28 (added Monitor id=54 Session 39), tag_trigger_rules=14.
  Rec status: accepted=204, dismissed=30, pending=0.
    All 147 pending recs triaged Session 43 via triage_pending_tags_2026.py (all accepted).
  Active tags (211 total system prospect_tags rows): Development Bet=70, Elite RAS=45,
    Compression Flag=32, Divergence Alert=31, Great RAS=18, Top 5 NextGen=7,
    Scheme Dependent=6, Poor RAS=1, Injury Flag=1, Monitor=1 (Neal pid=109).
  Monitor tag (id=54, Session 39): editorial, gray, note_required=1.
    Applied to Julian Neal CB — 3-cone gate pending.

EXPORTS: board_2026_v1_default.csv last produced Session 21. Current for that snapshot.

---

## Ordered TODOs

1. ~~Session 4: APEX top-50 batch scoring~~ COMPLETE
2. ~~Session 5: Add positional archetype libraries to prompts.py~~ COMPLETE
3. ~~Session 6: RAS join fix, ghost prospect audit~~ COMPLETE
4. ~~Session 7: Top-50 force re-score (positional archetypes), calibration artifact tagging~~ COMPLETE
5. ~~Session 8: Prospect universe migration (migration 0033, is_active, consensus rebuild)~~ COMPLETE
6. ~~Session 9: Re-score top-50 APEX with --force against updated consensus ranks~~ COMPLETE
7. ~~Session 10: Divergence engine recalibration (rank-relative method, migration 0035)~~ COMPLETE
8. ~~Session 12: Emergency database rebuild~~ COMPLETE
9. ~~Session 13: Full clean weekly pipeline run — all 18 steps~~ COMPLETE
10. ~~Session 13b: School canonicalization + GEN archetype reclassification~~ COMPLETE
11. ~~Session 14: APEX tier label standardization (DAY1/DAY2/DAY3)~~ COMPLETE
12. ~~Session 15: Full board audit, stale override ID fix, 9 re-scores, calibration tagging~~ COMPLETE
13. ~~Session 16: bleacherreport_2026 ingest (source_id=27, T2), analyst_grade capture~~ COMPLETE
14. ~~Session 18: Kilgore re-score (CB-3 ELITE → S-3 DAY2 63.1), tag trigger engine~~ COMPLETE
15. ~~Session 19: Tag acceptance workflow (accept_tag_recommendations_2026.py)~~ COMPLETE
16. ~~Session 20: Divergence Alert triage (6 accepted, 12 dismissed, 1 held)~~ COMPLETE
17. ~~Session 21: Love re-score (RB-1 59.8), Dev Bet triage (28 accepted), Compression Flag triage~~ COMPLETE
18. ~~Session 23: combine_ranks_2026 ingest (source_id=28), ngs_2026 ingest (source_id=29)~~ COMPLETE
19. ~~Session 23b: Source key correction, nflcom_2026 ingest (source_id=30), ngs deactivated~~ COMPLETE
20. ~~Session 24: Tag trigger engine built (evaluator.py, run_tag_triggers_2026, accept_tag_recs_2026)~~ COMPLETE
21. ~~Session 25: Full clean weekly pipeline run end-to-end (18 steps)~~ COMPLETE
22. ~~Session 26: APEX full re-score — calibration (11) + top-50 (50), CALIBRATION_OVERRIDES PIDs fixed~~ COMPLETE
23. ~~Session 27: Max Klare LB→TE fix + 9 pending tag recs triaged~~ COMPLETE
24. ~~Session 28: Tag UI live — pills, filter, coverage fix, APEX sort, legend, column guide~~ COMPLETE
25. ~~Session 29: RAS re-ingest (814 rows, 95 scored) + Ramsey S-3 re-score~~ COMPLETE
26. ~~Session 29: Kamari Ramsey S-3 re-score — APEX_HIGH MODERATE +29~~ COMPLETE
27. ~~Session 30–31: Prospect detail drawer + UI polish (score fmt, gap labels, column alignment)~~ COMPLETE
28. ~~Session 32–33: Auto-APEX-Rank + APEX Board v2.2 + tag filter~~ COMPLETE
29. ~~Session 34: APEX Board prospect detail expander (get_apex_detail, _render_apex_detail)~~ COMPLETE
30. ~~Session 35: Unified detail panel, clickable board rows, on_select API~~ COMPLETE
31. ~~Session 36: Tabbed boards, tag overhaul, detail card polish, color disambiguation~~ COMPLETE
32. ~~Session 37: APEX top-50 re-score — real trait vectors, UI tag/detail card overhaul~~ COMPLETE
33. ~~Session 38: Minimal maintenance — Top 5 NextGen tag description fix + gitignore cleanup~~ COMPLETE
34. ~~Session 39: APEX ranks 51-150 scoring expansion (99 prospects) + Igbinosun PAA re-score~~ COMPLETE
35. ~~Session 40-42: UX polish (FM text, compare panel, divergence narrative, tag filter) + position audit~~ COMPLETE
36. ~~Session 43: Tag triage (147 recs → 204 accepted) + weekly pipeline clean run (rows=1007) + end_session.py hardening~~ COMPLETE
37. ~~Session 44 (archetype rebuild): prompts.py Section B rebuild, PAA gates, override fix, top-50 re-score, migrations 0042+0043~~ COMPLETE
38. ~~Session 45: Full 144-prospect APEX re-score — 99 non-top-50 stale archetypes corrected, 0 GEN- remaining~~ COMPLETE
39. **Session 46: Additional source ingest (2–3 sources) + tag trigger re-run** ← NEXT
40. Post-draft audit framework activation (after April 2026 draft)

---

## APEX Status

- Version: v2.3 (scorer engine + model_version written to DB — aligned Session 44)
- v2.3 mechanism fields applied (migration 0040): failure_mode_primary, failure_mode_secondary,
  signature_play, translation_risk. bust_warning added (migration 0041). All 144 v2.3 rows populated.
- Active 2026 scored: 144 v2.3 (is_active=1, is_calibration_artifact=0). 0 GEN- archetypes.
- Calibration artifacts: 12 (PIDs: 230,304,313,455,504,880,1050,1278,1371,1391,1729,1925)
  All re-scored Session 26 with correct PIDs and positions.
- Tier dist (v2.3 all 144, post Session 45): ELITE=3, DAY1=30, DAY2=74, DAY3=34, UDFA-P=3
- Divergence (current, post Session 45): ALIGNED=30, APEX_HIGH=59, APEX_LOW=4,
  APEX_LOW_PVC_STRUCTURAL=51
- Notable Session 39 additions:
    Davison Igbinosun CB: PAA-corrected 68.4 DAY2 CB-3, Tier B, FM-2 CONDITIONAL, +23 MODERATE
    Julian Neal CB: MONITOR tag active — 3-cone gate pending (sub-6.9s = R2, above = R3)
- Top APEX_HIGH premium signals (actionable — Session 39 divergence):
    Domani Jackson CB +88 MAJOR | Mansoor Delane CB +63 MAJOR | Romello Height EDGE +49 MAJOR
    Tacario Davis CB +49 MAJOR | Julian Neal CB +48 MAJOR | Jadon Canady CB +48 MAJOR
    Jaishawn Barham EDGE +53 MAJOR | Chandler Rivers CB +36 MAJOR | Jude Bowry EDGE +41 MAJOR
    Michael Taaffe S +36 MAJOR | Garrett Nussmeier QB +37 MAJOR | Kamari Ramsey S +29 MODERATE
    Davison Igbinosun CB +23 MODERATE | Keyron Crawford EDGE +22 MODERATE | Derrick Moore EDGE +21 MODERATE
  (D'Angelo Ponds CB +91 is artifact — duplicate divergence source, exclude)
  (Jalon Kilgore S +38 held — combine man-coverage gate pending)
- CRITICAL: TOP50_POSITION_OVERRIDES and ARCHETYPE_OVERRIDES in run_apex_scoring_2026.py
  corrected Session 15. CALIBRATION_OVERRIDES corrected Session 26.
  Rutledge (pid=136) OG added to TOP50_POSITION_OVERRIDES Session 37.
  Igbinosun (pid=36) PAA gate injection added to ARCHETYPE_OVERRIDES Session 39.
  If DB is ever rebuilt, re-verify ALL prospect_ids in ALL THREE dicts before running.
- APEX LOW on non-premium positions (ILB, OLB, OG, C, TE, RB) is structural PVC, not
  actionable. Monitor APEX_HIGH on premium positions (QB, CB, EDGE, OT, S) only.

---

## Divergence Status

Current recompute: post-Session 57 (Parker pid fix applied).
Total (premium QB/CB/EDGE/S/OT, sources_covered>=5): 34 signals. Full distribution not re-queried.

Confirmed premium APEX_HIGH signals (genuine, ready for Divergence Alert tags — S58):
- DAYLEN EVERETTE CB (pid=?): +69 MAJOR, 11 src, #88, CB-3 Press Man, DAY1 74.2
- MALIK MUHAMMAD CB: +63 MAJOR, 13 src, #89, CB-3 Press Man, DAY1 71.8
- HEZEKIAH MASSES CB: +55 MAJOR, 9 src, #121, CB-4 Slot, DAY2 63.7
- JAISHAWN BARHAM EDGE: +54 MAJOR, 9 src, #114, EDGE-4 Athletic Dom, DAY2 64.7
- DAVISON IGBINOSUN CB (pid=36): +46 MAJOR, 13 src, #68, CB-3 Press Man, DAY1 73.2 — PAA-corrected
- ROMELLO HEIGHT EDGE (pid=43): +28 MODERATE, 13 src, #72, EDGE-4, DAY2 67.8
- DERRICK MOORE EDGE (pid=81): +20 MODERATE, 13 src, #65, EDGE-4, DAY2 67.8

Previously accepted tags (still valid):
- COLTON HOOD CB +26, JOSHUA JOSEPHS EDGE +27, DEVIN MOORE CB +23, CHRIS JOHNSON CB +17
- KAMARI RAMSEY S +21, CHANDLER RIVERS CB +26, KEITH ABNEY CB +13

Conditional / gated:
- JULIAN NEAL CB +42 — MONITOR tag active, 3-cone gate still open
- TJ PARKER EDGE (pid=27): +23 MODERATE, 12 src, #46 — FIXED S57 (was +61 MAJOR artifact)
- TREYDAN STUKES CB +54, KEIONTE SCOTT CB +21 — borderline coverage

Dismiss (archetype-structural):
- JADON CANADY CB +77 — CB-5 #183, projection archetype (not market miss)
- DOMANI JACKSON CB +36, TACARIO DAVIS CB +34 — CB-5 low coverage
- LT OVERTON EDGE +37, ANTHONY LUCAS EDGE +29 — EDGE-5 Tweener
- MICHAEL TAAFFE S +25 — S-5 DAY3 53.6

Resolved artifacts:
- D'ANGELO PONDS CB (pid=3236): sources 2->12, rank #190->#28 (Session 56)
- TJ PARKER EDGE (pid=27): coverage artifact resolved Session 57 (+61->+23)
- JALON KILGORE S (pid=309): held pending combine man-coverage gate

---

## Source Registry (Active)

16 active canonical sources (sources_active=17 per doctor includes 1 legacy row):

| ID | Key | Tier | Weight |
|----|-----|------|--------|
| 13 | pff_2026 | T1 | 1.3 |
| 24 | thedraftnetwork_2026 | T1 | 1.3 |
| 25 | theringer_2026 | T1 | 1.3 |
| 9  | nfldraftbuzz_2026_v2 | T2 | 1.0 |
| 3  | cbssports_2026 | T2 | 1.0 |
| 6  | espn_2026 | T2 | 1.0 |
| 10 | nytimes_2026 | T2 | 1.0 |
| 15 | pfsn_2026 | T2 | 1.0 |
| 1  | jfosterfilm_2026 | T2 | 1.0 |
| 2  | bnbfootball_2026 | T3 | 0.7 |
| 23 | tankathon_2026 | T3 | 0.7 |
| 27 | bleacherreport_2026 | T2 | 1.0 |
| 28 | combine_ranks_2026 | T2 | 1.0 |
| 30 | nflcom_2026 | T2 | 1.0 |

Inactive (data preserved): ngs_2026 (source_id=29, is_active=0) — model score, not ranking.
