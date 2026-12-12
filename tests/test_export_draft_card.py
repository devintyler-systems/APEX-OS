"""
tests/test_export_draft_card.py — Draft Card exporter (scripts/export_draft_card_2026.py).

Builds a minimal on-disk SQLite fixture (the exporter opens the DB read-only by
path) and verifies score-row selection, the F1–F4 fallback rules, exclusion of
calibration artifacts, read-only behavior, and idempotent output.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from draftos.apex.engine import derive_capital_range
from scripts import export_draft_card_2026 as ex

_DDL = """
CREATE TABLE prospects (prospect_id INTEGER PRIMARY KEY, season_id INTEGER, display_name TEXT,
  position_group TEXT, school_canonical TEXT, is_active INTEGER);
CREATE TABLE apex_scores (apex_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  model_version TEXT, scored_at TEXT, v_processing REAL, v_athleticism REAL, v_scheme_vers REAL,
  v_comp_tough REAL, v_character REAL, v_dev_traj REAL, v_production REAL, v_injury REAL,
  matched_archetype TEXT, raw_score REAL, pvc REAL, apex_composite REAL, apex_tier TEXT,
  capital_base TEXT, capital_adjusted TEXT, eval_confidence TEXT, strengths TEXT, red_flags TEXT,
  is_calibration_artifact INTEGER, failure_mode_primary TEXT, failure_mode_secondary TEXT,
  signature_play TEXT, translation_risk TEXT);
CREATE TABLE draft_results (prospect_id INTEGER, season_id INTEGER, pick_overall INTEGER,
  pick_round INTEGER, pick_in_round INTEGER, team_name TEXT, apex_score_at_draft REAL,
  consensus_rank_at_draft INTEGER);
CREATE TABLE prospect_consensus_rankings (prospect_id INTEGER, season_id INTEGER, consensus_rank INTEGER);
CREATE TABLE divergence_flags (div_id INTEGER PRIMARY KEY, prospect_id INTEGER, season_id INTEGER,
  model_version TEXT, divergence_flag TEXT, divergence_rank_delta INTEGER);
CREATE TABLE ras (prospect_id INTEGER, season_id INTEGER, ras_total REAL);
CREATE TABLE tag_definitions (tag_def_id INTEGER PRIMARY KEY, tag_name TEXT, display_order INTEGER);
CREATE TABLE prospect_tags (prospect_id INTEGER, tag_def_id INTEGER, is_active INTEGER);
CREATE TABLE prospect_measurables (prospect_id INTEGER, season_id INTEGER, ten_yard_split REAL);
CREATE TABLE historical_comps (comp_id INTEGER PRIMARY KEY, player_name TEXT, archetype_code TEXT,
  translation_outcome TEXT, fm_code TEXT, outcome_summary TEXT, peak_years TEXT, comp_confidence TEXT);
CREATE TABLE team_draft_context (team_id TEXT, season_id INTEGER, team_name TEXT);
CREATE TABLE team_prospect_fit (prospect_id INTEGER, team_id TEXT, season_id INTEGER, fit_score REAL,
  fit_tier TEXT, deployment_fit INTEGER, pick_fit INTEGER, fm_risk_score INTEGER, verdict TEXT,
  why_for TEXT, why_against TEXT, fit_explanation TEXT);
"""

_V22 = dict(model_version="apex_v2.2", scored_at="2026-03-13T20:07:25+00:00",
            v_processing=8.5, v_athleticism=9.2, v_scheme_vers=8.8, v_comp_tough=9.0, v_character=8.7,
            v_dev_traj=8.2, v_production=9.3, v_injury=9.0, matched_archetype="EDGE-1 Every-Down Disruptor",
            raw_score=88.4, pvc=1.0, apex_composite=88.4, apex_tier="ELITE", capital_base="R1 Picks 11-32",
            capital_adjusted="R1 Picks 11-32", eval_confidence="Tier A",
            strengths="Wins early. Holds the edge.", red_flags="Light frame.",
            is_calibration_artifact=0, failure_mode_primary=None, failure_mode_secondary=None,
            signature_play=None, translation_risk=None)
_V23 = dict(_V22, model_version="apex_v2.3", scored_at="2026-04-24T22:00:14+00:00",
            matched_archetype="EDGE-2 Speed-Bend Specialist", raw_score=81.2, apex_composite=81.2,
            apex_tier="DAY1", failure_mode_primary="FM-1 Athleticism Mirage",
            failure_mode_secondary="FM-6 Role Mismatch", signature_play="Red River rep.",
            translation_risk="3-4 two-gap exposes frame.")


def _insert(conn, table, **kw):
    cols = ",".join(kw)
    conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' * len(kw))})", tuple(kw.values()))


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    path = tmp_path / "fixture.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(_DDL)
    _insert(conn, "prospects", prospect_id=41, season_id=1, display_name="David Bailey",
            position_group="EDGE", school_canonical="Texas Tech", is_active=1)
    _insert(conn, "prospects", prospect_id=14, season_id=1, display_name="Rueben Bain",
            position_group="EDGE", school_canonical="Miami", is_active=1)
    _insert(conn, "prospects", prospect_id=230, season_id=1, display_name="Calib Player",
            position_group="EDGE", school_canonical="X", is_active=0)
    _insert(conn, "apex_scores", apex_id=41, prospect_id=41, season_id=1, **_V22)
    _insert(conn, "apex_scores", apex_id=793, prospect_id=41, season_id=1, **_V23)
    _insert(conn, "apex_scores", apex_id=14, prospect_id=14, season_id=1,
            **dict(_V22, raw_score=87.1, apex_composite=87.1, matched_archetype="EDGE-3 Power-Counter Technician"))
    _insert(conn, "apex_scores", apex_id=230, prospect_id=230, season_id=1,
            **dict(_V22, raw_score=99.0, apex_composite=99.0, is_calibration_artifact=1))
    _insert(conn, "draft_results", prospect_id=41, season_id=1, pick_overall=2, pick_round=1, pick_in_round=2,
            team_name="New York Jets", apex_score_at_draft=88.4, consensus_rank_at_draft=7)
    _insert(conn, "prospect_consensus_rankings", prospect_id=41, season_id=1, consensus_rank=7)
    _insert(conn, "divergence_flags", div_id=1, prospect_id=41, season_id=1, model_version="apex_v2.2",
            divergence_flag="ALIGNED", divergence_rank_delta=4)
    _insert(conn, "ras", prospect_id=41, season_id=1, ras_total=9.66)
    _insert(conn, "tag_definitions", tag_def_id=1, tag_name="Elite RAS", display_order=1)
    _insert(conn, "tag_definitions", tag_def_id=53, tag_name="apex_rank_2026", display_order=2)
    _insert(conn, "prospect_tags", prospect_id=41, tag_def_id=1, is_active=1)
    _insert(conn, "prospect_tags", prospect_id=41, tag_def_id=53, is_active=1)
    _insert(conn, "prospect_measurables", prospect_id=41, season_id=1, ten_yard_split=1.62)
    for i, (n, a, o, f) in enumerate([("Khalil Mack", "EDGE-1", "HIT", None), ("Von Miller", "EDGE-1", "HIT", "FM-5"),
                                      ("Jadeveon Clowney", "EDGE-1", "PARTIAL", "FM-1, FM-4"),
                                      ("DeMarcus Ware", "EDGE-2", "HIT", None)], start=1):
        _insert(conn, "historical_comps", comp_id=i, player_name=n, archetype_code=a,
                translation_outcome=o, fm_code=f, outcome_summary=f"{n} summary.", comp_confidence="A")
    _insert(conn, "team_draft_context", team_id="NYJ", season_id=1, team_name="New York Jets")
    _insert(conn, "team_prospect_fit", prospect_id=41, team_id="NYJ", season_id=1, fit_score=70.8,
            fit_tier="STRONG", deployment_fit=73, pick_fit=85, fm_risk_score=52, verdict="Mixed fit",
            why_for='["EDGE is a premium need."]', why_against='["May activate FM-4."]',
            fit_explanation="EDGE-1 | 4-3_pressure_man | Mixed fit.")
    conn.commit()
    conn.close()
    return path


@pytest.fixture()
def charting(tmp_path: Path) -> Path:
    path = tmp_path / "rush.csv"
    path.write_text("RANK,PLAYER,WINS,OVERALL_POWER,OVERALL_SPEED,OVERALL_INSIDE,INSIDE_SPIN,SPEED_GHOST\n"
                    "21,David Bailey,95,21.10%,52.60%,26.30%,15.80%,26.30%\n", encoding="utf-8")
    return path


def _card(db: Path, charting: Path, pid: int = 41, mode: str = "at_draft"):
    conn = ex.ro_connect(db)
    return ex.build_card(conn, pid, mode, ex.as_of_composites(conn, mode), ex.load_pass_rush(charting))


def test_at_draft_selects_row_matching_draft_score(db, charting):
    card = _card(db, charting)
    assert card["row"]["apex_id"] == 41
    assert card["composite"] == 88.4
    assert "apex_score_at_draft" in card["row_reason"]


def test_latest_mode_selects_newest_row(db, charting):
    assert _card(db, charting, mode="latest")["row"]["apex_id"] == 793


def test_f1_capital_rederived_for_pre_patch_row(db, charting):
    card = _card(db, charting)
    assert card["capital"] == derive_capital_range(88.4) == "R1 Picks 1-10"
    assert any(f.startswith("F1") for f in card["fallbacks"])


def test_f1_keeps_stored_capital_on_v23_row(db, charting):
    card = _card(db, charting, mode="latest")
    assert card["capital"] == "R1 Picks 11-32"
    assert not any(f.startswith("F1") for f in card["fallbacks"])


def test_f2_borrows_missing_fields_with_provenance(db, charting):
    card = _card(db, charting)
    assert card["fm1"] == "FM-1 Athleticism Mirage"
    assert card["translation_risk"] == "3-4 two-gap exposes frame."
    assert any("borrowed from apex_v2.3 (apex_id 793)" in f for f in card["fallbacks"])


def test_f3_suppressed_signature_replaced_by_charting(db, charting):
    card = _card(db, charting, mode="latest")
    assert card["sig_label"] == "Signature Rep · charting"
    assert "Red River" not in (card["sig_text"] or "")
    assert any("suppressed" in f for f in card["fallbacks"])


def test_f4_override_applies_only_to_matching_archetype(db, charting):
    at_draft = _card(db, charting)
    assert at_draft["ceiling"]["player_name"] == "Von Miller"
    assert at_draft["fm_risk"]["player_name"] == "Jadeveon Clowney"
    latest = _card(db, charting, mode="latest")  # EDGE-2 card: override must not fire
    assert latest["ceiling"]["player_name"] == "DeMarcus Ware"


def test_position_rank_ignores_calibration_artifacts(db, charting):
    assert _card(db, charting)["pos_rank"] == 1


def test_inactive_prospect_skipped(db, charting):
    assert _card(db, charting, pid=230) is None


def test_internal_tags_hidden(db, charting):
    assert _card(db, charting)["tags"] == ["Elite RAS"]


def test_render_escapes_and_contains_core_fields(db, charting):
    out = ex.render(_card(db, charting))
    assert "<title>David Bailey Draft Card</title>" in out
    assert "R1 Picks 1-10" in out and "Every-Down Disruptor" in out and "Provenance" in out


def test_apply_is_idempotent_and_db_unchanged(db, charting, tmp_path, capsys):
    out_dir = tmp_path / "cards"
    before = db.read_bytes()
    argv = ["--pid", "41", "--apply", "1", "--db", str(db), "--out-dir", str(out_dir),
            "--pass-rush-csv", str(charting)]
    ex.main(argv)
    first = {p.name: p.read_bytes() for p in out_dir.iterdir()}
    ex.main(argv)
    assert "written=0 unchanged=1" in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in out_dir.iterdir()} == first
    assert db.read_bytes() == before
    manifest = json.loads((out_dir / ex.MANIFEST_NAME).read_text())
    assert manifest["41:at_draft"]["apex_id"] == 41


def test_dry_run_writes_nothing(db, charting, tmp_path):
    out_dir = tmp_path / "cards"
    ex.main(["--pid", "41", "--apply", "0", "--db", str(db), "--out-dir", str(out_dir),
             "--pass-rush-csv", str(charting)])
    assert not out_dir.exists()
