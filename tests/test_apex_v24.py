"""
tests/test_apex_v24.py - MS-3 APEX v2.4 scorer (scripts/run_apex_scoring_v24_2026).

Runs against a temp copy of the repo DB with migration 0063 applied and a mocked
Anthropic client (no network). Covers: measurables guard, record-and-replay
(second run makes 0 API calls), replay after a lost row, invalid responses never
stored, fallback-served responses held, write-once tables, frozen position PVC,
composite <= 100, and v2.3 rows untouched.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from draftos.apex import measurables as M
from draftos.apex.engine import UnknownPVCPosition, get_versioned_pvc
from scripts import run_apex_scoring_v24_2026 as V

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "edge" / "draftos.sqlite"
MIGRATION = ROOT / "draftos" / "db" / "migrations" / "0063_apex_v24_reproducibility.sql"


# ---------------------------------------------------------------------------
# Measurables guard (no DB)
# ---------------------------------------------------------------------------

def test_scout_height_conversion():
    assert M.scout_height_to_inches(6011) == 73.125
    assert M.scout_height_to_inches(5098) is None      # 9/8 is not a valid fraction
    assert M.scout_height_to_inches(73.5) == 73.5      # already inches


def test_merge_prefers_jfosterfilm_and_never_uses_bigboard_timed_fields():
    rows = [
        {"source": "jfosterfilm_2026", "height_in": 73.0, "weight_lbs": 211, "arm_length": None,
         "wingspan": 76.5, "hand_size": 9.38, "forty_yard_dash": 34.5, "vertical_jump": 34.5},
        {"source": "bigboard_2026", "height_in": 6011.0, "weight_lbs": 215, "arm_length": 31.25,
         "wingspan": 5.27, "hand_size": 9.5, "forty_yard_dash": 4.6, "ten_yard_split": 1.6},
    ]
    values, sources, rejected = M.merge_measurables(rows)
    assert values["height_in"] == 73.0 and sources["height_in"] == "jfosterfilm_2026"
    assert values["arm_length"] == 31.25 and sources["arm_length"] == "bigboard_2026"
    assert values["forty_yard_dash"] is None                 # 34.5 refused, bigboard never used
    assert values["ten_yard_split"] is None                  # bigboard timed field ignored
    assert "jfosterfilm_2026.forty_yard_dash=34.5" in rejected
    block = M.render_measurables_block(values, sources)
    assert "40yd=unknown" in block and "34.5s" not in block


# ---------------------------------------------------------------------------
# DB-backed scorer tests
# ---------------------------------------------------------------------------

@pytest.fixture()
def conn(tmp_path, monkeypatch):
    if not DB.exists():
        pytest.skip("repo DB not present")
    db = tmp_path / "draftos.sqlite"
    shutil.copy2(DB, db)
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='apex_llm_calls'").fetchone() is None:
        c.executescript(MIGRATION.read_text())
    monkeypatch.setattr(V, "backup_once", lambda done: True)
    monkeypatch.setattr(V, "API_SLEEP_SEC", 0)
    yield c
    c.close()


def _args(**kw):
    base = dict(batch="pilot", prospect_ids=None, apply=1, force=False, max_calls=None,
                model=V.DEFAULT_MODEL, effort="high", fallbacks=1, accept_fallback=0,
                season_id=1)
    base.update(kw)
    return argparse.Namespace(**base)


def _valid_response(position: str, forced_code: str | None, raw: float = 72.0) -> dict:
    prefix = {"IDL": "DT", "OL": "OT", "LB": "ILB"}.get(position, position)
    data = {f: 6.0 for f in V._TRAIT_FIELDS}
    data.update({f: 0 for f in V._FLAG_FIELDS})
    data.update({
        "prospect_name": "x", "position": position,
        "archetype": f"{forced_code or prefix + '-1'} Test Archetype",
        "archetype_gap": 3.5, "gap_label": "SOLID", "eval_confidence": "Tier B",
        "raw_score": raw, "tags": "", "strengths": "a; b; c", "red_flags": "d; e; f",
        "failure_mode_primary": "FM-3 Processing Wall", "failure_mode_secondary": "NONE",
        "signature_play": "Recurring pattern.", "translation_risk": "Scenario.",
        "capital_base": "R1", "capital_adjusted": "R1",
    })
    return data


class FakeClient:
    """Answers by prospect name found in the user prompt."""

    def __init__(self, responses: dict[str, dict], served: str | None = None):
        self.responses = responses
        self.served = served
        self.calls = 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls += 1
        assert "temperature" not in kw
        assert kw["output_config"]["format"]["type"] == "json_schema"
        prompt = kw["messages"][0]["content"]
        name = next(n for n in self.responses if f"Name:     {n}" in prompt)
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text=json.dumps(self.responses[name]))],
            stop_reason="end_turn",
            model=self.served or kw["model"],
            usage=SimpleNamespace(input_tokens=12000, output_tokens=1500, iterations=None),
            stop_details=None,
        )


def _pilot_client(conn, raw=72.0, served=None) -> FakeClient:
    responses = {}
    for p in V.select_prospects(conn, "pilot", None, 1):
        inp = V.build_inputs(conn, p, 1)
        responses[inp.display_name] = _valid_response(inp.position, inp.forced_code, raw)
    return FakeClient(responses, served)


def _v24_rows(conn):
    return [dict(r) for r in conn.execute(
        "SELECT prospect_id, raw_score, pvc, apex_composite, apex_tier, capital_adjusted, "
        "matched_archetype, llm_call_id, weights_version, scorer_version FROM apex_scores "
        "WHERE model_version='apex_v2.4' ORDER BY prospect_id")]


def _v23_fingerprint(conn):
    return conn.execute(
        "SELECT COUNT(*), ROUND(SUM(apex_composite), 3), MAX(scored_at) FROM apex_scores "
        "WHERE model_version='apex_v2.3'").fetchone()[:]


def test_pilot_then_rerun_makes_zero_api_calls(conn):
    before_v23 = _v23_fingerprint(conn)
    client = _pilot_client(conn)
    t1 = V.run(conn, client, _args())
    assert (t1.api_calls, t1.written, t1.failed) == (5, 5, 0)
    rows1 = _v24_rows(conn)
    assert len(rows1) == 5
    assert all(r["apex_composite"] <= 100 for r in rows1)
    assert all(r["llm_call_id"] and r["weights_version"] == "pvc_pos_v2.4" for r in rows1)

    t2 = V.run(conn, client, _args())
    assert client.calls == 5                       # nothing new
    assert (t2.api_calls, t2.up_to_date, t2.written) == (0, 5, 0)
    assert _v24_rows(conn) == rows1
    assert V.verify(conn) == []
    assert _v23_fingerprint(conn) == before_v23


def test_lost_row_is_rebuilt_from_replay_without_api_call(conn):
    client = _pilot_client(conn)
    V.run(conn, client, _args())
    rows1 = _v24_rows(conn)
    conn.execute("DELETE FROM apex_scores WHERE model_version='apex_v2.4' AND prospect_id=41")
    conn.commit()
    t = V.run(conn, client, _args())
    assert (t.api_calls, t.replayed, t.written) == (0, 1, 1)
    assert _v24_rows(conn) == rows1


def test_composite_uses_frozen_position_pvc_only(conn):
    client = _pilot_client(conn, raw=100.0)
    V.run(conn, client, _args())
    by_pid = {r["prospect_id"]: r for r in _v24_rows(conn)}
    assert by_pid[16]["apex_composite"] == 85.0     # Reese ILB 100 x 0.85, no archetype weight
    assert by_pid[41]["apex_composite"] == 100.0    # Bailey EDGE 100 x 1.00, never > 100
    assert get_versioned_pvc(conn, "pvc_pos_v2.4", "rb") == 0.70
    with pytest.raises(UnknownPVCPosition):
        get_versioned_pvc(conn, "pvc_pos_v2.4", "K")


def test_invalid_response_is_neither_stored_nor_scored(conn):
    client = _pilot_client(conn, raw=140.0)
    t = V.run(conn, client, _args())
    assert (t.api_calls, t.failed, t.written) == (5, 5, 0)
    assert conn.execute("SELECT COUNT(*) FROM apex_llm_calls").fetchone()[0] == 0
    assert _v24_rows(conn) == []


def test_fallback_served_response_is_held_then_replayed(conn):
    client = _pilot_client(conn, served="claude-opus-4-8")
    t1 = V.run(conn, client, _args())
    assert (t1.api_calls, t1.fallback_held, t1.written) == (5, 5, 0)
    assert conn.execute("SELECT COUNT(*) FROM apex_llm_calls").fetchone()[0] == 5
    t2 = V.run(conn, client, _args(accept_fallback=1))
    assert (t2.api_calls, t2.replayed, t2.written) == (0, 5, 5)


def test_dry_run_writes_and_calls_nothing(conn):
    client = _pilot_client(conn)
    t = V.run(conn, client, _args(apply=0))
    assert (client.calls, t.would_call, t.written) == (0, 5, 0)
    assert _v24_rows(conn) == []


def test_new_tables_are_write_once(conn):
    client = _pilot_client(conn)
    V.run(conn, client, _args())
    for sql in (
        "UPDATE pvc_position_versions SET pvc=0.5 WHERE position='RB'",
        "DELETE FROM pvc_position_versions",
        "UPDATE apex_llm_calls SET response_text='{}'",
        "DELETE FROM apex_llm_calls",
        "DELETE FROM apex_prompt_texts",
    ):
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute(sql)


def test_calibration_artifacts_and_non_2026_never_selected(conn):
    t = V.select_prospects(conn, "all", None, 1)
    pids = {p["prospect_id"] for p in t}
    assert not pids & V.EXCLUDED_PIDS
    assert 9 in pids and 41 in pids
