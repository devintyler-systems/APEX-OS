-- 0062_predraft_baseline_2026.sql
--
-- MS-1 (Session 125): frozen pre-draft baseline for the 2026 post-draft audit.
--
-- Why: draft_results.apex_score_at_draft does not hold the scores APEX had when
-- Round 1 started. 229 of 269 live v2.3 scores were written after R1 began, and
-- 62 of 63 at-draft values differ from the last pre-R1 v2.3 score. The pre-R1
-- state survives only as the DB blob at git commit 9d699b7
-- (blob f0e95823efe357bc602117ad3bb30ed3f60d89de). These tables copy it into
-- the live DB, once, and make the copy immutable.
--
-- Additive only: three new tables, write-blocking triggers, one view.
-- No existing table or row is changed. draft_results is NOT altered.
--
-- Populated by: python -m scripts.freeze_predraft_baseline_2026 --apply 1

CREATE TABLE IF NOT EXISTS predraft_baseline_meta_2026 (
  baseline_meta_id        INTEGER PRIMARY KEY,
  season_id               INTEGER NOT NULL,
  source_commit           TEXT    NOT NULL,   -- git commit the source DB came from
  source_blob_sha         TEXT    NOT NULL,   -- git blob sha1 of data/edge/draftos.sqlite at that commit
  source_sha256           TEXT    NOT NULL,   -- sha256 of the source file bytes
  source_last_migration   TEXT,               -- newest meta_migrations.name in the source DB
  r1_start_utc            TEXT    NOT NULL,   -- Round 1 start; every frozen row predates it
  newest_score_utc        TEXT,               -- max(apex_scores.scored_at) in source
  newest_divergence_utc   TEXT,               -- max(divergence_flags.computed_at) in source
  newest_consensus_utc    TEXT,               -- max(prospect_consensus_rankings.updated_at) in source
  predraft_snapshot_id    INTEGER,            -- newest board snapshot before R1 (source ids)
  apex_rows               INTEGER NOT NULL,
  consensus_rows          INTEGER NOT NULL,
  frozen_at               TEXT    NOT NULL,
  frozen_by               TEXT    NOT NULL,
  UNIQUE(season_id)
);

-- One row per pre-R1 apex_scores row (every model_version, calibration rows included
-- and flagged). src_* columns are the pre-R1 facts; canonical_prospect_id maps the
-- row onto today's active prospect so it can be joined to draft_results.
CREATE TABLE IF NOT EXISTS apex_predraft_2026 (
  baseline_id             INTEGER PRIMARY KEY,
  season_id               INTEGER NOT NULL,
  model_version           TEXT    NOT NULL,
  src_apex_id             INTEGER NOT NULL,
  src_prospect_id         INTEGER NOT NULL,
  canonical_prospect_id   INTEGER,            -- NULL when unresolved or calibration artifact
  map_method              TEXT    NOT NULL,   -- same_pid | name_unique | name_school | calibration_artifact | unresolved
  is_canonical_row        INTEGER NOT NULL DEFAULT 0,  -- 1 = the row the audit uses for canonical_prospect_id
  in_predraft_snapshot    INTEGER NOT NULL DEFAULT 0,  -- src pid present in the last pre-R1 board snapshot
  src_display_name        TEXT,
  src_position_group      TEXT,
  src_school              TEXT,
  src_is_active           INTEGER,
  is_calibration_artifact INTEGER NOT NULL DEFAULT 0,
  scored_at               TEXT    NOT NULL,
  matched_archetype       TEXT,
  archetype_gap           REAL,
  gap_label               TEXT,
  raw_score               REAL,
  pvc                     REAL,
  apex_composite          REAL,
  apex_tier               TEXT,
  apex_pos_rank           INTEGER,
  capital_base            TEXT,
  capital_adjusted        TEXT,
  eval_confidence         TEXT,
  failure_mode_primary    TEXT,
  failure_mode_secondary  TEXT,
  tags                    TEXT,
  consensus_rank          INTEGER,            -- src pid's pre-R1 consensus rank
  consensus_score         REAL,
  divergence_flag         TEXT,               -- src pid's pre-R1 divergence row for this model_version
  divergence_mag          TEXT,
  divergence_rank_delta   INTEGER,
  divergence_computed_at  TEXT,
  src_row_json            TEXT    NOT NULL,   -- the full source apex_scores row, lossless
  frozen_at               TEXT    NOT NULL,
  UNIQUE(season_id, src_prospect_id, model_version)
);

CREATE INDEX IF NOT EXISTS ix_apex_predraft_2026_canon
  ON apex_predraft_2026(season_id, canonical_prospect_id, model_version, is_canonical_row);

-- One row per pre-R1 prospect_consensus_rankings row.
CREATE TABLE IF NOT EXISTS consensus_predraft_2026 (
  baseline_id             INTEGER PRIMARY KEY,
  season_id               INTEGER NOT NULL,
  src_consensus_id        INTEGER NOT NULL,
  src_prospect_id         INTEGER NOT NULL,
  canonical_prospect_id   INTEGER,
  map_method              TEXT    NOT NULL,
  is_canonical_row        INTEGER NOT NULL DEFAULT 0,
  src_display_name        TEXT,
  src_position_group      TEXT,
  src_is_active           INTEGER,
  consensus_rank          INTEGER NOT NULL,
  score                   REAL,
  sources_covered         INTEGER,
  avg_rank                REAL,
  median_rank             REAL,
  min_rank                INTEGER,
  max_rank                INTEGER,
  tier                    TEXT,
  updated_at              TEXT,
  src_row_json            TEXT    NOT NULL,
  frozen_at               TEXT    NOT NULL,
  UNIQUE(season_id, src_prospect_id)
);

CREATE INDEX IF NOT EXISTS ix_consensus_predraft_2026_canon
  ON consensus_predraft_2026(season_id, canonical_prospect_id, is_canonical_row);

-- Immutability: frozen rows can be inserted once and never changed or removed.
CREATE TRIGGER IF NOT EXISTS trg_predraft_meta_2026_no_update
BEFORE UPDATE ON predraft_baseline_meta_2026
BEGIN SELECT RAISE(ABORT, 'predraft_baseline_meta_2026 is frozen'); END;

CREATE TRIGGER IF NOT EXISTS trg_predraft_meta_2026_no_delete
BEFORE DELETE ON predraft_baseline_meta_2026
BEGIN SELECT RAISE(ABORT, 'predraft_baseline_meta_2026 is frozen'); END;

CREATE TRIGGER IF NOT EXISTS trg_apex_predraft_2026_no_update
BEFORE UPDATE ON apex_predraft_2026
BEGIN SELECT RAISE(ABORT, 'apex_predraft_2026 is frozen'); END;

CREATE TRIGGER IF NOT EXISTS trg_apex_predraft_2026_no_delete
BEFORE DELETE ON apex_predraft_2026
BEGIN SELECT RAISE(ABORT, 'apex_predraft_2026 is frozen'); END;

CREATE TRIGGER IF NOT EXISTS trg_consensus_predraft_2026_no_update
BEFORE UPDATE ON consensus_predraft_2026
BEGIN SELECT RAISE(ABORT, 'consensus_predraft_2026 is frozen'); END;

CREATE TRIGGER IF NOT EXISTS trg_consensus_predraft_2026_no_delete
BEFORE DELETE ON consensus_predraft_2026
BEGIN SELECT RAISE(ABORT, 'consensus_predraft_2026 is frozen'); END;

-- Post-draft audit view: every draft_results pick next to its frozen pre-R1
-- v2.3 score and consensus rank. The original draft_results columns are kept
-- (recorded_*) so the gap stays visible.
CREATE VIEW IF NOT EXISTS v_draft_audit_2026 AS
SELECT
  d.result_id,
  d.season_id,
  d.pick_overall,
  d.pick_round,
  d.pick_in_round,
  d.team_abbrev,
  d.prospect_id,
  p.display_name,
  p.position_group,
  a.apex_composite          AS predraft_apex_composite,
  a.apex_tier               AS predraft_apex_tier,
  a.matched_archetype       AS predraft_archetype,
  a.raw_score               AS predraft_raw_score,
  a.pvc                     AS predraft_pvc,
  a.scored_at               AS predraft_scored_at,
  a.src_prospect_id         AS predraft_apex_src_pid,
  a.map_method              AS predraft_apex_map_method,
  a.divergence_flag         AS predraft_divergence_flag,
  a.divergence_rank_delta   AS predraft_divergence_rank_delta,
  c.consensus_rank          AS predraft_consensus_rank,
  c.src_prospect_id         AS predraft_consensus_src_pid,
  c.map_method              AS predraft_consensus_map_method,
  d.apex_score_at_draft     AS recorded_apex_score_at_draft,
  d.apex_tier_at_draft      AS recorded_apex_tier_at_draft,
  d.consensus_rank_at_draft AS recorded_consensus_rank_at_draft,
  d.divergence_at_draft     AS recorded_divergence_at_draft,
  d.career_outcome
FROM draft_results d
LEFT JOIN prospects p
  ON p.prospect_id = d.prospect_id
LEFT JOIN apex_predraft_2026 a
  ON a.season_id = d.season_id
 AND a.canonical_prospect_id = d.prospect_id
 AND a.model_version = 'apex_v2.3'
 AND a.is_canonical_row = 1
 AND a.is_calibration_artifact = 0
LEFT JOIN consensus_predraft_2026 c
  ON c.season_id = d.season_id
 AND c.canonical_prospect_id = d.prospect_id
 AND c.is_canonical_row = 1
WHERE d.season_id = 1;
