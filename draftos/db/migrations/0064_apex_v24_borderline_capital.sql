-- 0064_apex_v24_borderline_capital.sql
-- Session 127: two derived columns on apex_scores for the v2.4 track. Additive only.
--
-- tier_borderline  'DAY2/DAY3' style label when apex_composite is within BORDERLINE_BAND
--                  (engine.py, 2.0) of a tier cutoff, else NULL. The repeatability test
--                  (msgbatch_01BffFmE1qxLro4DnXBGcPFA) sent 20 identical v2.4 requests twice:
--                  archetype repeated 90%, tier only 75%, raw moved 1.8 on average; every
--                  tier change was a composite near a cutoff.
-- analyst_capital  the analyst's pre-draft capital_range from ARCHETYPE_OVERRIDES, kept as a
--                  note. v2.4 capital_base / capital_adjusted now come from the composite
--                  (derive_capital_range); 21 override ranges contradicted their own score.
--
-- NULL on every pre-v2.4 row. Written by run_apex_scoring_v24_2026.py.

ALTER TABLE apex_scores ADD COLUMN tier_borderline TEXT;
ALTER TABLE apex_scores ADD COLUMN analyst_capital TEXT;
