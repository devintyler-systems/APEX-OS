# Draft-OS

## Identity
A sports scouting and prospect evaluation system. Aggregates multi-source player data into a unified evaluation database with confidence-banded scores. Built for solo analyst use; optimized for speed of iteration over production SaaS patterns.

## Stack
- Python, Streamlit, SQLite (local), Pandas
- Data sources: manual ingestion, scraping, third-party exports
- Deployment: local Streamlit server

## Key Files
- `app.py` — Streamlit UI; prospect browser, comparison views, board management
- `evaluator.py` — Scoring logic; positional grades, composite ratings
- `config.py` — Position weights, grade scales, evaluation parameters
- `db/draft_os.db` — Primary SQLite database
- `db/schema.sql` — Schema reference; check before adding tables or columns
- `data/raw/` — Ingested source files (do not modify)
- `data/processed/` — Cleaned player data ready for scoring
- `sources/` — Source-specific ingestion scripts; one file per source

## Data Model (Key Tables)
- `prospects` — canonical player records with position, school/team, class year
- `measurements` — combine/physical metrics per player
- `evaluations` — per-scout or per-model grades by skill category
- `scores` — composite Draft-OS scores with confidence bands
- `sources` — source registry; tracks which data came from where
- `boards` — user-defined ranking lists tied to specific draft class

## Conventions
- Source deduplication is mandatory: one canonical record per player in `prospects`; link all source records via `source_player_id` join table
- Confidence bands required on all composite scores: HIGH (3+ sources), MEDIUM (2 sources), LOW (1 source)
- Positional scarcity adjustments applied at board-generation time, not in base scores
- All grades on a 20-80 scale (standard scouting scale); composite scores normalized 0-100
- config.py owns all position weights and grade parameters

## Current State / Active Work
[Update this section at the start of every session]

## Known Issues / Debt
[Track open bugs, deduplication edge cases, missing source coverage here]

## Anti-Patterns to Avoid
- Do not create duplicate prospect records; always search before inserting
- Do not apply positional adjustments to raw evaluation scores
- Do not hardcode weights outside config.py
- Avoid pulling full table scans on evaluations without a prospect_id filter
