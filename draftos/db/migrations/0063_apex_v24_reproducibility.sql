-- 0063_apex_v24_reproducibility.sql
-- MS-3: APEX v2.4 reproducibility layer. Additive only.
--
-- 1. pvc_position_versions  - frozen, versioned position PVC. v2.4 composites are
--                              raw_score x this table, so a composite can never exceed 100
--                              and archetype weights no longer enter the composite.
-- 2. apex_prompt_texts      - de-duplicated prompt bodies (the system prompt is ~40 KB;
--                              stored once, referenced by sha256).
-- 3. apex_llm_calls         - one row per accepted model response. The request is
--                              keyed by sha256 of its canonical JSON; a re-run with the
--                              same inputs replays the stored response with no API call.
-- 4. apex_scores            - three provenance columns: llm_call_id, weights_version,
--                              scorer_version (NULL on every pre-v2.4 row).
--
-- All three new tables are write-once: UPDATE and DELETE abort.

CREATE TABLE IF NOT EXISTS pvc_position_versions (
    weights_version TEXT    NOT NULL,
    position        TEXT    NOT NULL,
    pvc             REAL    NOT NULL CHECK (pvc > 0 AND pvc <= 1.0),
    rationale       TEXT,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (weights_version, position)
);

INSERT OR IGNORE INTO pvc_position_versions (weights_version, position, pvc, rationale) VALUES
    ('pvc_pos_v2.4', 'QB',   1.00, 'PVC_TABLE as of S125; archetype weights dropped from composite'),
    ('pvc_pos_v2.4', 'CB',   1.00, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'EDGE', 1.00, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'WR',   0.90, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'OT',   0.90, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'S',    0.90, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'IDL',  0.90, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'DT',   0.90, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'ILB',  0.85, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'OLB',  0.85, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'LB',   0.85, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'OG',   0.80, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'TE',   0.80, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'C',    0.80, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'OL',   0.80, 'PVC_TABLE as of S125'),
    ('pvc_pos_v2.4', 'RB',   0.70, 'PVC_TABLE as of S125');

CREATE TRIGGER IF NOT EXISTS trg_pvc_position_versions_no_update
BEFORE UPDATE ON pvc_position_versions
BEGIN SELECT RAISE(ABORT, 'pvc_position_versions is write-once: add a new weights_version'); END;

CREATE TRIGGER IF NOT EXISTS trg_pvc_position_versions_no_delete
BEFORE DELETE ON pvc_position_versions
BEGIN SELECT RAISE(ABORT, 'pvc_position_versions is write-once'); END;

CREATE TABLE IF NOT EXISTS apex_prompt_texts (
    sha256     TEXT PRIMARY KEY,
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TRIGGER IF NOT EXISTS trg_apex_prompt_texts_no_update
BEFORE UPDATE ON apex_prompt_texts
BEGIN SELECT RAISE(ABORT, 'apex_prompt_texts is write-once'); END;

CREATE TRIGGER IF NOT EXISTS trg_apex_prompt_texts_no_delete
BEFORE DELETE ON apex_prompt_texts
BEGIN SELECT RAISE(ABORT, 'apex_prompt_texts is write-once'); END;

CREATE TABLE IF NOT EXISTS apex_llm_calls (
    call_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    request_sha256     TEXT    NOT NULL UNIQUE,
    season_id          INTEGER NOT NULL,
    prospect_id        INTEGER NOT NULL,
    model_version      TEXT    NOT NULL,
    scorer_version     TEXT    NOT NULL,
    model_requested    TEXT    NOT NULL,
    model_served       TEXT,
    fallback_used      INTEGER NOT NULL DEFAULT 0,
    effort             TEXT,
    system_sha256      TEXT    NOT NULL REFERENCES apex_prompt_texts(sha256),
    request_json       TEXT    NOT NULL,
    response_text      TEXT    NOT NULL,
    stop_reason        TEXT,
    input_tokens       INTEGER,
    output_tokens      INTEGER,
    created_at         TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_apex_llm_calls_pid
    ON apex_llm_calls (prospect_id, season_id, model_version);

CREATE TRIGGER IF NOT EXISTS trg_apex_llm_calls_no_update
BEFORE UPDATE ON apex_llm_calls
BEGIN SELECT RAISE(ABORT, 'apex_llm_calls is write-once'); END;

CREATE TRIGGER IF NOT EXISTS trg_apex_llm_calls_no_delete
BEFORE DELETE ON apex_llm_calls
BEGIN SELECT RAISE(ABORT, 'apex_llm_calls is write-once'); END;

ALTER TABLE apex_scores ADD COLUMN llm_call_id     INTEGER;
ALTER TABLE apex_scores ADD COLUMN weights_version TEXT;
ALTER TABLE apex_scores ADD COLUMN scorer_version  TEXT;
