-- Migration 0062: Immutable consensus benchmarks
-- Freezes a named copy of prospect_consensus_rankings (e.g. the 2026 pre-draft board)
-- so the post-draft audit grades APEX against what consensus said at the time, even
-- after the live consensus table is rebuilt (build_consensus is full DELETE + INSERT).
-- Rows are written once by scripts/freeze_consensus_benchmark_2026.py; triggers below
-- block UPDATE and DELETE on both tables.

CREATE TABLE IF NOT EXISTS consensus_benchmark_meta (
  benchmark_key       TEXT    NOT NULL,
  season_id           INTEGER NOT NULL,
  label               TEXT    NOT NULL,
  description         TEXT,
  source_table        TEXT    NOT NULL,      -- table the rows were copied from
  source_built_at     TEXT    NOT NULL,      -- updated_at of the copied consensus build
  row_count           INTEGER NOT NULL,
  active_row_count    INTEGER NOT NULL,      -- rows whose prospect was is_active=1 at freeze
  frozen_at           TEXT    NOT NULL,
  frozen_by           TEXT    NOT NULL,
  PRIMARY KEY (benchmark_key, season_id)
);

CREATE TABLE IF NOT EXISTS prospect_consensus_benchmarks (
  benchmark_row_id              INTEGER PRIMARY KEY,
  benchmark_key                 TEXT    NOT NULL,
  season_id                     INTEGER NOT NULL,
  prospect_id                   INTEGER NOT NULL,
  consensus_rank                INTEGER NOT NULL,   -- rank exactly as stored at freeze (all rows)
  active_rank                   INTEGER,            -- 1..N among prospects active at freeze; NULL if inactive
  score                         REAL    NOT NULL,
  weighted_base_score           REAL,
  tier                          TEXT,
  sources_covered               INTEGER NOT NULL,
  avg_rank                      REAL,
  median_rank                   REAL,
  min_rank                      INTEGER,
  max_rank                      INTEGER,
  rank_std_dev                  REAL,
  dispersion_penalty            REAL,
  explain_json                  TEXT,
  reason_chips_json             TEXT,
  prospect_is_active_at_freeze  INTEGER NOT NULL,
  source_consensus_id           INTEGER,
  source_updated_at             TEXT    NOT NULL,
  frozen_at                     TEXT    NOT NULL,
  UNIQUE (benchmark_key, season_id, prospect_id),
  FOREIGN KEY (benchmark_key, season_id) REFERENCES consensus_benchmark_meta (benchmark_key, season_id)
);

CREATE INDEX IF NOT EXISTS idx_consensus_benchmarks_rank
  ON prospect_consensus_benchmarks (benchmark_key, season_id, active_rank);

CREATE TRIGGER IF NOT EXISTS trg_consensus_benchmarks_no_update
BEFORE UPDATE ON prospect_consensus_benchmarks
BEGIN SELECT RAISE(ABORT, 'prospect_consensus_benchmarks is immutable'); END;

CREATE TRIGGER IF NOT EXISTS trg_consensus_benchmarks_no_delete
BEFORE DELETE ON prospect_consensus_benchmarks
BEGIN SELECT RAISE(ABORT, 'prospect_consensus_benchmarks is immutable'); END;

CREATE TRIGGER IF NOT EXISTS trg_consensus_benchmark_meta_no_update
BEFORE UPDATE ON consensus_benchmark_meta
BEGIN SELECT RAISE(ABORT, 'consensus_benchmark_meta is immutable'); END;

CREATE TRIGGER IF NOT EXISTS trg_consensus_benchmark_meta_no_delete
BEFORE DELETE ON consensus_benchmark_meta
BEGIN SELECT RAISE(ABORT, 'consensus_benchmark_meta is immutable'); END;
