"""
APEX v2.4 repeatability test (Session 127). Read-only on the database.

Question: when the same model gets the exact same v2.4 request a second time, how often does it
assign the same archetype, failure modes, confidence and tier? v2.4 vs v2.3 relabeled 54% of
archetypes and 67% of primary failure modes; this separates real disagreement from run-to-run noise.

Method
  1. Sample: active prospects whose stored v2.4 call was made with --fallbacks 0 AND whose request,
     rebuilt today, hashes to the same request_sha256 (so the second call sees byte-identical input).
     Forced-archetype prospects are excluded (their archetype cannot vary). Selection is
     deterministic: round-robin across positions, each position ordered by sha256(seed:pid).
  2. Submit the identical requests as one Message Batch (50% price). custom_id = r<pid>-<sha[:56]>.
  3. Collect: validate each response with the v2.4 validator and compare it with the stored v2.4 row.
     Nothing is written to the database: not apex_scores, not apex_llm_calls. The report and the raw
     responses go to data/exports/apex_repeatability/<batch_id>.{json,md}.

Usage
  python -m scripts.apex_v24_repeatability_2026 --submit --n 20 --apply 0     # sample + cost, no call
  python -m scripts.apex_v24_repeatability_2026 --submit --n 20 --apply 1     # submit the batch
  python -m scripts.apex_v24_repeatability_2026 --collect msgbatch_...        # report (no DB write)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics as st
from datetime import datetime, timezone
from pathlib import Path

from draftos.apex.llm_replay import build_request, request_params, request_sha256, result_from_message
from draftos.apex.prompts import build_system_prompt
from draftos.db.connect import connect
from scripts import run_apex_scoring_v24_2026 as V

OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "exports" / "apex_repeatability"
TRAITS = ("v_processing", "v_athleticism", "v_scheme_vers", "v_comp_tough", "v_character",
          "v_dev_traj", "v_production", "v_injury")


def _code(text) -> str | None:
    m = re.match(r"\s*([A-Z]+-\d+)", text or "")
    return m.group(1) if m else None


def _custom_id(pid: int, sha: str) -> str:
    return f"r{pid}-{sha[:56]}"


def _parse_custom_id(cid: str) -> tuple[int, str]:
    head, sha = cid.split("-", 1)
    return int(head[1:]), sha


def _args(model: str, effort: str, season_id: int) -> argparse.Namespace:
    return argparse.Namespace(model=model, effort=effort, fallbacks=0, season_id=season_id)


def eligible(conn, args) -> list[dict]:
    """Prospects whose stored v2.4 request rebuilds byte-identically with fallbacks off."""
    system_prompt = build_system_prompt() + V.V24_SYSTEM_ADDENDUM
    schema = V.output_schema()
    out = []
    for p in V.select_prospects(conn, "all", None, args.season_id):
        stored = conn.execute(
            """SELECT a.*, c.request_sha256 FROM apex_scores a
               JOIN apex_llm_calls c ON c.call_id = a.llm_call_id
               WHERE a.prospect_id = ? AND a.season_id = ? AND a.model_version = ?""",
            (p["prospect_id"], args.season_id, V.MODEL_VERSION),
        ).fetchone()
        if stored is None:
            continue
        inp = V.build_inputs(conn, p, args.season_id)
        if inp.forced_code:
            continue
        request = build_request(
            scorer_version=V.SCORER_VERSION, model=args.model, effort=args.effort,
            max_tokens=V.MAX_TOKENS, fallbacks=False, schema=schema,
            system_prompt=system_prompt, user_prompt=inp.user_prompt,
        )
        sha = request_sha256(request)
        if sha != stored["request_sha256"]:
            continue
        out.append({"prospect": p, "inp": inp, "request": request, "sha": sha, "stored": dict(stored)})
    return out


def sample(rows: list[dict], n: int, seed: int) -> list[dict]:
    by_pos: dict[str, list[dict]] = {}
    for r in rows:
        by_pos.setdefault(r["inp"].position, []).append(r)
    key = lambda r: hashlib.sha256(f"{seed}:{r['inp'].prospect_id}".encode()).hexdigest()
    queues = {pos: sorted(v, key=key) for pos, v in sorted(by_pos.items())}
    picked: list[dict] = []
    while len(picked) < n and any(queues.values()):
        for pos in list(queues):
            if queues[pos] and len(picked) < n:
                picked.append(queues[pos].pop(0))
    return picked


def submit(conn, client, args) -> int:
    rows = eligible(conn, args)
    picked = sample(rows, args.n, args.seed)
    print(f"Eligible (identical request, not forced): {len(rows)} | sampled: {len(picked)} (seed {args.seed})")
    for r in picked:
        print(f"  pid={r['inp'].prospect_id:<5} {r['inp'].display_name:<26} {r['inp'].position:<5} "
              f"stored: {r['stored']['matched_archetype']}")
    per = V._estimate_per_call(conn, args.model)
    if per:
        print(f"Estimate ~${per * len(picked) * 0.5:,.2f} at 50% batch pricing")
    if not args.apply:
        print("[DRY RUN] Nothing submitted. Re-run with --apply 1.")
        return 0
    system_prompt = build_system_prompt() + V.V24_SYSTEM_ADDENDUM
    reqs = [{"custom_id": _custom_id(r["inp"].prospect_id, r["sha"]),
             "params": request_params(r["request"], system_prompt)} for r in picked]
    batch = client.messages.batches.create(requests=reqs)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{batch.id}.submit.json").write_text(json.dumps({
        "batch_id": batch.id, "submitted_at": datetime.now(timezone.utc).isoformat(),
        "model": args.model, "effort": args.effort, "seed": args.seed,
        "pids": [r["inp"].prospect_id for r in picked],
    }, indent=2), encoding="utf-8")
    print(f"SUBMITTED {batch.id}: {len(reqs)} requests. Collect with:\n"
          f"  python -m scripts.apex_v24_repeatability_2026 --collect {batch.id}")
    return 0


def compare(conn, stored: dict, data: dict, inp) -> dict:
    s = V.compute_score(conn, data, inp.position, inp.override_capital)
    return {
        "pid": inp.prospect_id, "name": inp.display_name, "position": inp.position,
        "archetype": [_code(stored["matched_archetype"]), _code(data["archetype"])],
        "gap_label": [stored["gap_label"], data.get("gap_label")],
        "fm_primary": [_code(stored["failure_mode_primary"]), _code(data.get("failure_mode_primary"))],
        "fm_secondary": [_code(stored["failure_mode_secondary"]), _code(data.get("failure_mode_secondary"))],
        "eval_confidence": [stored["eval_confidence"], data.get("eval_confidence")],
        "tier": [stored["apex_tier"], s["apex_tier"]],
        "raw": [stored["raw_score"], s["raw_score"]],
        "composite": [stored["apex_composite"], s["apex_composite"]],
        "trait_abs_diff": {t: abs(float(data[t]) - float(stored[t])) for t in TRAITS
                           if stored.get(t) is not None and data.get(t) is not None},
    }


def collect(conn, client, args) -> int:
    batch = client.messages.batches.retrieve(args.collect)
    print(f"Batch {batch.id}: status={batch.processing_status} counts={getattr(batch, 'request_counts', None)}")
    if batch.processing_status != "ended":
        print("Not finished yet; run again later.")
        return 0
    elig = {r["inp"].prospect_id: r for r in eligible(conn, args)}
    rows, failures, raw = [], [], []
    for res in sorted(client.messages.batches.results(batch.id), key=lambda r: r.custom_id):
        pid, sha = _parse_custom_id(res.custom_id)
        r = elig.get(pid)
        if r is None or not r["sha"].startswith(sha):
            failures.append(f"pid={pid}: stored v2.4 row changed since submit; not comparable")
            continue
        if res.result.type != "succeeded":
            failures.append(f"pid={pid}: {res.result.type}")
            continue
        cr = result_from_message(res.result.message)
        raw.append({"pid": pid, "text": cr.text, "stop_reason": cr.stop_reason})
        data = V._parse(cr.text)
        errs = ["not a JSON object"] if data is None else V.validate_v24(data, r["inp"].position, r["inp"].forced_code)
        if errs:
            failures.append(f"pid={pid}: invalid response: {'; '.join(errs)}")
            continue
        rows.append(compare(conn, r["stored"], data, r["inp"]))

    report = summarize(rows)
    report.update({"batch_id": batch.id, "failures": failures, "rows": rows})
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{batch.id}.json").write_text(json.dumps({**report, "raw_responses": raw}, indent=2, default=str), encoding="utf-8")
    md = render_md(report)
    (OUT_DIR / f"{batch.id}.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"Report: {OUT_DIR / (batch.id + '.md')}  (no database writes)")
    return 0


def _rate(rows, key) -> float | None:
    return round(sum(r[key][0] == r[key][1] for r in rows) / len(rows), 3) if rows else None


def summarize(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    raw_d = [r["raw"][1] - r["raw"][0] for r in rows]
    trait = [v for r in rows for v in r["trait_abs_diff"].values()]
    return {
        "n": len(rows),
        "same_archetype": _rate(rows, "archetype"),
        "same_gap_label": _rate(rows, "gap_label"),
        "same_fm_primary": _rate(rows, "fm_primary"),
        "same_fm_secondary": _rate(rows, "fm_secondary"),
        "same_eval_confidence": _rate(rows, "eval_confidence"),
        "same_tier": _rate(rows, "tier"),
        "raw_diff_mean": round(st.mean(raw_d), 2),
        "raw_diff_mean_abs": round(st.mean(abs(x) for x in raw_d), 2),
        "raw_diff_max_abs": round(max(abs(x) for x in raw_d), 2),
        "trait_mean_abs_diff": round(st.mean(trait), 2) if trait else None,
    }


def render_md(rep: dict) -> str:
    if not rep.get("n"):
        return "# APEX v2.4 repeatability\n\nNo comparable results.\n" + "\n".join(f"- {f}" for f in rep.get("failures", []))
    pct = lambda x: f"{x * 100:.0f}%"
    lines = [
        f"# APEX v2.4 repeatability — batch {rep['batch_id']}", "",
        f"Same request sent twice, {rep['n']} prospects (forced archetypes excluded).", "",
        "| Field | Same on second call |", "|---|---|",
        f"| Archetype | {pct(rep['same_archetype'])} |",
        f"| Gap label | {pct(rep['same_gap_label'])} |",
        f"| Primary failure mode | {pct(rep['same_fm_primary'])} |",
        f"| Secondary failure mode | {pct(rep['same_fm_secondary'])} |",
        f"| Eval confidence | {pct(rep['same_eval_confidence'])} |",
        f"| Tier | {pct(rep['same_tier'])} |", "",
        f"Raw score: mean change {rep['raw_diff_mean']:+}, mean |change| {rep['raw_diff_mean_abs']}, "
        f"max |change| {rep['raw_diff_max_abs']}. Trait mean |change|: {rep['trait_mean_abs_diff']}.", "",
        "| Prospect | Pos | Archetype | FM primary | Tier | Raw |", "|---|---|---|---|---|---|",
    ]
    for r in rep["rows"]:
        f = lambda k: r[k][0] if r[k][0] == r[k][1] else f"{r[k][0]} → {r[k][1]}"
        lines.append(f"| {r['name']} | {r['position']} | {f('archetype')} | {f('fm_primary')} | {f('tier')} | "
                     f"{r['raw'][0]} → {r['raw'][1]} |")
    if rep["failures"]:
        lines += ["", "Not compared:"] + [f"- {x}" for x in rep["failures"]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--collect", metavar="BATCH_ID")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--model", default=V.DEFAULT_MODEL)
    ap.add_argument("--effort", default=V.DEFAULT_EFFORT)
    ap.add_argument("--season-id", type=int, default=V.SEASON_ID)
    a = ap.parse_args(argv)
    if not (a.submit or a.collect):
        ap.error("--submit or --collect")
    args = _args(a.model, a.effort, a.season_id)
    args.n, args.seed, args.apply, args.collect = a.n, a.seed, a.apply, a.collect
    with connect() as conn:
        if a.collect:
            return collect(conn, V._make_client(True), args)
        return submit(conn, V._make_client(bool(a.apply)) if a.apply else None, args)


if __name__ == "__main__":
    raise SystemExit(main())
