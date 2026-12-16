"""tests/test_pvc_ceiling.py — engine.PVC_CEILING and scripts/apply_pvc_ceiling_2026."""
from __future__ import annotations

import sqlite3

from draftos.apex import engine
from scripts import apply_pvc_ceiling_2026 as ap


def _weights(rows):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE pvc_archetype_weights (position_group TEXT, archetype_code TEXT, "
              "weight REAL, trusted INTEGER)")
    c.executemany("INSERT INTO pvc_archetype_weights VALUES (?,?,?,1)", rows)
    return c


def test_effective_pvc_never_exceeds_ceiling():
    c = _weights([("QB", "QB-1", 1.301), ("WR", "WR-1", 1.277), ("LB", "ILB-2", 1.298),
                  ("WR", "WR-2", 0.67), ("CB", "CB-1", 1.0)])
    assert engine.get_archetype_pvc(c, "QB", "QB-1") == 1.0
    assert engine.get_archetype_pvc(c, "WR", "WR-1") == 1.0
    assert engine.get_archetype_pvc(c, "ILB", "ILB-2") == 1.0
    assert engine.get_archetype_pvc(c, "WR", "WR-2") == round(0.9 * 0.67, 4)   # discounts unchanged
    assert engine.get_archetype_pvc(c, "CB", "CB-1") == 1.0
    assert engine.get_archetype_pvc(c, "RB", "RB-9") == 0.70                    # no row -> position pvc


def _scores():
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, display_name TEXT, position_group TEXT);
    CREATE TABLE apex_scores (apex_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
      model_version TEXT, matched_archetype TEXT, raw_score REAL, pvc REAL, apex_composite REAL,
      apex_tier TEXT, capital_base TEXT, capital_adjusted TEXT, is_calibration_artifact INTEGER);
    CREATE TABLE override_log (log_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
      model_version TEXT NOT NULL, override_type TEXT, field_changed TEXT, old_value TEXT,
      new_value TEXT, magnitude REAL, rationale TEXT, applied_at TEXT, applied_by TEXT);
    INSERT INTO prospects VALUES (1,'Qb','QB'),(2,'Saf','S'),(3,'Wr','WR'),(4,'Cal','CB');
    """)
    rows = [  # apex_id, pid, raw, pvc, capital
        (10, 1, 87.2, 1.301, engine.derive_capital_range(113.4)),
        (11, 2, 84.7, 1.1835, "R1 Picks 12-22 -- analyst text"),
        (12, 3, 60.0, 0.9, engine.derive_capital_range(54.0)),
    ]
    for aid, pid, raw, pvc, cap in rows:
        comp = round(raw * pvc, 1)
        c.execute("INSERT INTO apex_scores VALUES (?,?,1,'apex_v2.3','X-1 Arch',?,?,?,?,?,?,0)",
                  (aid, pid, raw, pvc, comp, engine.compute_apex_tier(comp), cap, cap))
    c.execute("INSERT INTO apex_scores VALUES (13,4,1,'apex_v2.3','CB-1 x',80,1.272,101.8,'ELITE','c','c',1)")
    return c


def test_apply_recomputes_only_rows_above_ceiling_and_logs():
    c = _scores()
    p = ap.plan(c)
    assert [r["apex_id"] for r in p] == [10, 11]          # calibration artifact and pvc<=1 untouched
    assert ap.apply_plan(c, p) == 2
    got = {r[0]: r[1:] for r in c.execute(
        "SELECT apex_id, pvc, apex_composite, apex_tier, capital_base FROM apex_scores")}
    assert got[10] == (1.0, 87.2, "ELITE", engine.derive_capital_range(87.2))
    assert got[11] == (1.0, 84.7, "DAY1", "R1 Picks 12-22 -- analyst text")   # analyst capital kept
    assert got[12][1] == 54.0 and got[13][1] == 101.8
    assert c.execute("SELECT COUNT(*) FROM override_log WHERE override_type='PVC_CEILING'").fetchone()[0] == 2
    assert ap.plan(c) == []                                 # idempotent
