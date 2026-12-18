"""Tests for scripts/apex_v24_repeatability_2026.py (read-only repeatability test)."""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import apex_v24_repeatability_2026 as R

DB = Path(__file__).resolve().parents[1] / "data" / "edge" / "draftos.sqlite"


@pytest.fixture()
def conn(tmp_path):
    if not DB.exists():
        pytest.skip("repo DB not present")
    db = tmp_path / "draftos.sqlite"
    shutil.copy2(DB, db)
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    if c.execute("SELECT count(*) FROM apex_scores WHERE model_version='apex_v2.4'").fetchone()[0] < 20:
        pytest.skip("DB has no full v2.4 board")
    yield c
    c.close()


def _args(**kw):
    a = R._args(R.V.DEFAULT_MODEL, R.V.DEFAULT_EFFORT, 1)
    a.n, a.seed, a.apply, a.collect = 20, 2026, 1, None
    for k, v in kw.items():
        setattr(a, k, v)
    return a


class EchoBatchClient:
    """Answers each request with the stored v2.4 response (or a mutated one)."""

    def __init__(self, conn, mutate=None):
        self.conn, self.mutate, self.submitted = conn, mutate, None
        self.messages = SimpleNamespace(batches=SimpleNamespace(
            create=self._create, retrieve=self._retrieve, results=self._results))

    def _create(self, requests):
        assert all("fallbacks" not in r["params"] for r in requests)
        self.submitted = requests
        return SimpleNamespace(id="msgbatch_rep", processing_status="in_progress")

    def _retrieve(self, batch_id):
        return SimpleNamespace(id=batch_id, processing_status="ended", request_counts=None)

    def _results(self, batch_id):
        out = []
        for r in self.submitted:
            pid = int(r["custom_id"].split("-")[0][1:])
            text = self.conn.execute(
                """SELECT c.response_text FROM apex_scores a JOIN apex_llm_calls c ON c.call_id=a.llm_call_id
                   WHERE a.prospect_id=? AND a.model_version='apex_v2.4'""", (pid,)).fetchone()[0]
            if self.mutate:
                text = json.dumps(self.mutate(pid, json.loads(text)))
            msg = SimpleNamespace(
                content=[SimpleNamespace(type="text", text=text)], stop_reason="end_turn",
                model=R.V.DEFAULT_MODEL, stop_details=None,
                usage=SimpleNamespace(input_tokens=1, output_tokens=1, iterations=None))
            out.append(SimpleNamespace(custom_id=r["custom_id"],
                                       result=SimpleNamespace(type="succeeded", message=msg)))
        return out


def _snapshot(conn):
    return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("apex_scores", "apex_llm_calls", "apex_prompt_texts", "override_log")}


def test_sample_is_deterministic_and_spans_positions():
    rows = [{"inp": SimpleNamespace(prospect_id=i, position=p)}
            for i, p in enumerate(["CB", "CB", "CB", "WR", "WR", "QB", "EDGE"] * 3)]
    a = [r["inp"].prospect_id for r in R.sample(rows, 6, 7)]
    b = [r["inp"].prospect_id for r in R.sample(rows, 6, 7)]
    assert a == b and len(a) == 6
    assert {r["inp"].position for r in R.sample(rows, 4, 7)} == {"CB", "WR", "QB", "EDGE"}


def test_custom_id_round_trip():
    sha = "ab" * 32
    cid = R._custom_id(123, sha)
    assert len(cid) <= 64 and R._parse_custom_id(cid) == (123, sha[:56])


def test_eligible_rebuilds_identical_requests_and_skips_forced(conn):
    rows = R.eligible(conn, _args())
    assert len(rows) >= 20
    assert all(r["inp"].forced_code is None for r in rows)
    assert all(r["sha"] == r["stored"]["request_sha256"] for r in rows)


def test_identical_responses_report_full_agreement_and_write_nothing(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "OUT_DIR", tmp_path / "out")
    before = _snapshot(conn)
    client = EchoBatchClient(conn)
    R.submit(conn, client, _args())
    assert len(client.submitted) == 20
    R.collect(conn, client, _args(collect="msgbatch_rep"))
    rep = json.loads((tmp_path / "out" / "msgbatch_rep.json").read_text())
    assert rep["n"] == 20 and rep["failures"] == []
    assert rep["same_archetype"] == 1.0 and rep["same_tier"] == 1.0 and rep["raw_diff_max_abs"] == 0
    assert _snapshot(conn) == before
    assert conn.total_changes == 0


def test_changed_archetype_is_counted(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "OUT_DIR", tmp_path / "out")
    client = EchoBatchClient(conn)
    R.submit(conn, client, _args(n=4))
    first = int(client.submitted[0]["custom_id"].split("-")[0][1:])

    def mutate(pid, data):
        if pid == first:
            code = R._code(data["archetype"])
            fam, num = code.split("-")
            data["archetype"] = f"{fam}-{1 if num != '1' else 2} Changed"
            data["raw_score"] = float(data["raw_score"]) + 3
        return data

    client.mutate = mutate
    R.collect(conn, client, _args(collect="msgbatch_rep"))
    rep = json.loads((tmp_path / "out" / "msgbatch_rep.json").read_text())
    assert rep["n"] == 4 and rep["same_archetype"] == 0.75 and rep["raw_diff_max_abs"] == 3


def test_report_files_are_written_as_utf8(conn, tmp_path, monkeypatch):
    # Windows defaults to cp1252, which cannot encode the arrow in the report:
    # every text write must name its encoding.
    real = Path.write_text

    def strict(self, data, encoding=None, *a, **kw):
        assert encoding == "utf-8", f"{self.name} written without encoding='utf-8'"
        return real(self, data, encoding, *a, **kw)

    monkeypatch.setattr(Path, "write_text", strict)
    monkeypatch.setattr(R, "OUT_DIR", tmp_path / "out")
    client = EchoBatchClient(conn)
    R.submit(conn, client, _args(n=2))
    client.mutate = lambda pid, d: {**d, "raw_score": float(d["raw_score"]) + 1}
    R.collect(conn, client, _args(collect="msgbatch_rep"))
    assert "\u2192" in (tmp_path / "out" / "msgbatch_rep.md").read_text(encoding="utf-8")
