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
MIGRATION_0064 = ROOT / "draftos" / "db" / "migrations" / "0064_apex_v24_borderline_capital.sql"


# ---------------------------------------------------------------------------
# Measurables guard (no DB)
# ---------------------------------------------------------------------------

def test_scout_height_conversion():
    assert M.scout_height_to_inches(6011) == 73.125
    assert M.scout_height_to_inches(5098) is None      # 9/8 is not a valid fraction
    assert M.scout_height_to_inches(73.5) == 73.5      # already inches


def test_merge_prefers_jfosterfilm_and_refuses_shifted_bigboard_rows():
    rows = [
        {"source": "jfosterfilm_2026", "height_in": 73.0, "weight_lbs": 211, "arm_length": None,
         "wingspan": 76.5, "hand_size": 9.38, "forty_yard_dash": 34.5, "vertical_jump": 34.5},
        # shifted row: its forty column holds a jump, so none of its timed fields count
        {"source": "bigboard_2026", "height_in": 6011.0, "weight_lbs": 215, "arm_length": 31.25,
         "wingspan": 5.27, "hand_size": 9.5, "forty_yard_dash": 34.5, "ten_yard_split": 4.77},
    ]
    values, sources, rejected = M.merge_measurables(rows)
    assert values["height_in"] == 73.0 and sources["height_in"] == "jfosterfilm_2026"
    assert values["arm_length"] == 31.25 and sources["arm_length"] == "bigboard_2026"
    assert values["forty_yard_dash"] is None                 # 34.5 refused from both sources
    assert values["ten_yard_split"] is None                  # shifted bigboard row ignored
    assert "jfosterfilm_2026.forty_yard_dash=34.5" in rejected
    block = M.render_measurables_block(values, sources)
    assert "40yd=unknown" in block and "34.5s" not in block


def test_unshifted_bigboard_row_fills_forty_ten_vert_broad_but_never_agility():
    rows = [
        {"source": "bigboard_2026", "height_in": 6056.0, "weight_lbs": 262, "arm_length": 33.5,
         "forty_yard_dash": 4.75, "ten_yard_split": 1.66, "vertical_jump": 33.0,
         "broad_jump": 120.0, "shuttle": 4.4, "three_cone": 7.1},
    ]
    values, sources, _ = M.merge_measurables(rows)
    assert values["forty_yard_dash"] == 4.75 and sources["forty_yard_dash"] == "bigboard_2026"
    assert values["ten_yard_split"] == 1.66
    assert values["vertical_jump"] == 33.0 and values["broad_jump"] == 120.0
    assert values["shuttle"] is None and values["three_cone"] is None


def test_jfosterfilm_still_wins_over_unshifted_bigboard():
    rows = [
        {"source": "jfosterfilm_2026", "forty_yard_dash": 4.58},
        {"source": "bigboard_2026", "forty_yard_dash": 4.66, "vertical_jump": 36.0},
    ]
    values, sources, _ = M.merge_measurables(rows)
    assert values["forty_yard_dash"] == 4.58 and sources["forty_yard_dash"] == "jfosterfilm_2026"
    assert values["vertical_jump"] == 36.0 and sources["vertical_jump"] == "bigboard_2026"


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
    else:
        # The committed DB already holds real v2.4 calls (the S126 pilot). Start each test
        # from an empty v2.4 track: drop the write-once triggers on this temp copy only,
        # clear the rows, then re-run the migration to restore the triggers.
        for t in ("trg_apex_llm_calls_no_delete", "trg_apex_prompt_texts_no_delete"):
            c.execute(f"DROP TRIGGER IF EXISTS {t}")
        c.execute("DELETE FROM apex_scores WHERE model_version='apex_v2.4'")
        c.execute("DELETE FROM apex_llm_calls")
        c.execute("DELETE FROM apex_prompt_texts")
        c.commit()
        c.executescript("\n".join(
            ln for ln in MIGRATION.read_text().splitlines() if not ln.startswith("ALTER TABLE")
        ))
    if "tier_borderline" not in {r[1] for r in c.execute("PRAGMA table_info(apex_scores)")}:
        c.executescript(MIGRATION_0064.read_text())
    monkeypatch.setattr(V, "backup_once", lambda done: True)
    monkeypatch.setattr(V, "API_SLEEP_SEC", 0)
    yield c
    c.close()


def _args(**kw):
    base = dict(batch="pilot", prospect_ids=None, apply=1, force=False, max_calls=None,
                model=V.DEFAULT_MODEL, effort="high", fallbacks=1, accept_fallback=0,
                season_id=1, submit_batch=False, collect_batch=None)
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


# ---------------------------------------------------------------------------
# Message Batches path
# ---------------------------------------------------------------------------

class FakeBatchClient(FakeClient):
    """Adds messages.batches.{create,retrieve,results}; results reuse FakeClient's answers."""

    def __init__(self, responses, served=None, status="ended", fail_pids=()):
        super().__init__(responses, served)
        self.status = status
        self.fail_pids = set(fail_pids)
        self.submitted = None
        self.messages = SimpleNamespace(create=self._create, batches=SimpleNamespace(
            create=self._b_create, retrieve=self._b_retrieve, results=self._b_results))

    def _b_create(self, requests):
        for r in requests:
            assert "fallbacks" not in r["params"] and "betas" not in r["params"]
            assert len(r["custom_id"]) <= 64
        self.submitted = requests
        return SimpleNamespace(id="msgbatch_test", processing_status="in_progress")

    def _b_retrieve(self, batch_id):
        return SimpleNamespace(id=batch_id, processing_status=self.status, request_counts=None)

    def _b_results(self, batch_id):
        out = []
        for r in reversed(self.submitted):  # any order
            pid = int(r["custom_id"].split("-")[0][1:])
            if pid in self.fail_pids:
                out.append(SimpleNamespace(custom_id=r["custom_id"], result=SimpleNamespace(
                    type="errored", error=SimpleNamespace(type="overloaded_error"))))
            else:
                out.append(SimpleNamespace(custom_id=r["custom_id"], result=SimpleNamespace(
                    type="succeeded", message=self._create(**r["params"]))))
        return out


def _batch_client(conn, **kw) -> FakeBatchClient:
    base = _pilot_client(conn)
    return FakeBatchClient(base.responses, **kw)


def test_batch_requires_fallbacks_off(conn):
    with pytest.raises(SystemExit):
        V.submit_batch(conn, _batch_client(conn), _args(submit_batch=True, fallbacks=1))


def test_batch_submit_dry_run_submits_nothing(conn, monkeypatch, tmp_path):
    monkeypatch.setattr(V, "BATCH_LOG_DIR", tmp_path / "batches")
    client = _batch_client(conn)
    t = V.submit_batch(conn, client, _args(submit_batch=True, fallbacks=0, apply=0))
    assert client.submitted is None and t.would_call == 5 and _v24_rows(conn) == []


def test_batch_submit_collect_then_rerun_is_idempotent(conn, monkeypatch, tmp_path):
    monkeypatch.setattr(V, "BATCH_LOG_DIR", tmp_path / "batches")
    before_v23 = _v23_fingerprint(conn)
    client = _batch_client(conn, status="in_progress")
    V.submit_batch(conn, client, _args(submit_batch=True, fallbacks=0))
    assert len(client.submitted) == 5 and (tmp_path / "batches" / "msgbatch_test.json").exists()

    t0 = V.collect_batch(conn, client, _args(collect_batch="msgbatch_test", fallbacks=0))
    assert t0.written == 0 and _v24_rows(conn) == []          # not ended yet: nothing written

    client.status = "ended"
    t1 = V.collect_batch(conn, client, _args(collect_batch="msgbatch_test", fallbacks=0))
    assert (t1.written, t1.failed) == (5, 0)
    rows = _v24_rows(conn)
    assert len(rows) == 5 and all(r["apex_composite"] <= 100 for r in rows)
    calls = conn.execute("SELECT request_json FROM apex_llm_calls").fetchall()
    assert all(json.loads(c[0])["fallbacks"] is False for c in calls)
    assert V.verify(conn) == []

    t2 = V.collect_batch(conn, client, _args(collect_batch="msgbatch_test", fallbacks=0))
    assert (t2.written, t2.up_to_date) == (0, 5)               # collect is idempotent
    t3 = V.submit_batch(conn, client, _args(submit_batch=True, fallbacks=0, apply=0))
    assert t3.up_to_date == 5 and t3.would_call == 0           # nothing left to submit
    assert _v24_rows(conn) == rows
    assert _v23_fingerprint(conn) == before_v23


def test_batch_errored_results_are_reported_and_resubmittable(conn, monkeypatch, tmp_path):
    monkeypatch.setattr(V, "BATCH_LOG_DIR", tmp_path / "batches")
    client = _batch_client(conn, fail_pids={9, 72})
    V.submit_batch(conn, client, _args(submit_batch=True, fallbacks=0))
    t = V.collect_batch(conn, client, _args(collect_batch="msgbatch_test", fallbacks=0))
    assert (t.written, t.failed) == (3, 2)
    assert conn.execute("SELECT COUNT(*) FROM apex_llm_calls").fetchone()[0] == 3
    t2 = V.submit_batch(conn, client, _args(submit_batch=True, fallbacks=0, apply=0))
    assert (t2.up_to_date, t2.would_call) == (3, 2)            # only the two failures go again


def test_sync_and_batch_send_identical_params(conn):
    sys_prompt = V.build_system_prompt() + V.V24_SYSTEM_ADDENDUM
    p = V.select_prospects(conn, "ids", [41], 1)[0]
    inp = V.build_inputs(conn, p, 1)
    req = V.build_request(scorer_version=V.SCORER_VERSION, model=V.DEFAULT_MODEL, effort="high",
                          max_tokens=V.MAX_TOKENS, fallbacks=False, schema=V.output_schema(),
                          system_prompt=sys_prompt, user_prompt=inp.user_prompt)
    params = V.request_params(req, sys_prompt)
    assert params["model"] == V.DEFAULT_MODEL and params["output_config"]["effort"] == "high"
    assert params["system"] == sys_prompt and "fallbacks" not in params


def test_override_eval_confidence_values_are_canonical():
    # A non-canonical label in an override is echoed by the model and fails v2.4 validation.
    bad = {pid: o.get("eval_confidence") for pid, o in V.v23.ARCHETYPE_OVERRIDES.items()
           if o.get("eval_confidence") is not None and o.get("eval_confidence") not in V._CONFIDENCE}
    assert bad == {}


# ---------------------------------------------------------------------------
# S127: borderline tier flag + capital from the composite (migration 0064)
# ---------------------------------------------------------------------------

def test_tier_borderline_band():
    from draftos.apex.engine import tier_borderline
    assert tier_borderline(80.5) is None
    assert tier_borderline(70.9) == "DAY1/DAY2" and tier_borderline(69.0) == "DAY1/DAY2"
    assert tier_borderline(68.0) is None                     # exactly 2.0 away: outside the band
    assert tier_borderline(55.9) == "DAY2/DAY3" and tier_borderline(86.0) == "ELITE/DAY1"
    assert tier_borderline(None) is None and tier_borderline(5.0) is None


def test_capital_comes_from_composite_and_override_is_kept_as_note(conn):
    data = _valid_response("CB", "CB-1", raw=82.1)
    s = V.compute_score(conn, data, "CB", "R1 Picks 12-22")
    from draftos.apex.engine import derive_capital_range
    assert s["capital"] == derive_capital_range(s["apex_composite"])
    assert s["analyst_capital"] == "R1 Picks 12-22"
    assert s["tier_borderline"] is None


def test_rewrite_stored_updates_capital_once_and_logs_it(conn, monkeypatch):
    V.run(conn, _pilot_client(conn), _args())                  # write pilot rows under the new policy
    pid = conn.execute("SELECT prospect_id FROM apex_scores WHERE model_version='apex_v2.4' LIMIT 1").fetchone()[0]
    conn.execute("UPDATE apex_scores SET capital_adjusted='STALE', capital_base='STALE', tier_borderline=NULL "
                 "WHERE prospect_id=? AND model_version='apex_v2.4'", (pid,))
    conn.commit()
    assert V.verify(conn)                                      # drift is reported
    before = conn.execute("SELECT count(*) FROM override_log WHERE override_type='CAPITAL_POLICY_V24'").fetchone()[0]
    changes = V.rewrite_stored(conn, _args(apply=1))
    assert [c["pid"] for c in changes] == [pid]
    after = conn.execute("SELECT count(*) FROM override_log WHERE override_type='CAPITAL_POLICY_V24'").fetchone()[0]
    assert after == before + 1
    assert V.verify(conn) == []
    assert V.rewrite_stored(conn, _args(apply=1)) == []         # idempotent
