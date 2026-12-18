"""
APEX v2.4 scorer (MS-3) - reproducible, position-PVC, guarded measurables.

v2.4 runs as a shadow track next to v2.3. It writes apex_scores rows with
model_version='apex_v2.4' and never touches v2.3 rows, divergence_flags, the app
views or draft_results. Promoting v2.4 to the board is a later milestone.

What changes vs v2.3 (scripts/run_apex_scoring_2026.py):
  1. Model: v2.3 pins claude-sonnet-4-20250514, which is retired, so v2.3 can no
     longer re-score. v2.4 defaults to claude-opus-5-5 at effort=high, with the
     output constrained by a JSON schema.
  2. Reproducibility: current models reject temperature, so determinism is
     record-and-replay. Every accepted response is stored in apex_llm_calls, keyed
     by the sha256 of the canonical request (migration 0063). Same inputs -> replay,
     no API call, identical score. Every v2.4 row carries llm_call_id,
     weights_version and scorer_version.
  3. Composite = raw_score x frozen position PVC (pvc_position_versions,
     'pvc_pos_v2.4'). Archetype weights are not applied, so composite <= 100.
  4. Measurables: jfosterfilm_2026 first, bigboard_2026 size fields only, every
     value range-checked (draftos/apex/measurables.py). Implausible -> 'unknown'.
  5. Prompt: an evidence rule (no named games, opponents, dates or stats that are
     not in the prompt) and an evaluation date of 2026-04-23.
  6. Server-side refusal fallbacks are on, but a response served by a fallback
     model is stored and NOT scored unless --accept-fallback 1, so the v2.4 track
     stays single-model.

DO NOT grade v2.4 against the 2026 draft: the current model was trained after the
draft and may know the results. Grade it on career outcomes or the 2027 class.

Usage:
    python -m scripts.run_apex_scoring_v24_2026 --batch pilot --apply 0
    python -m scripts.run_apex_scoring_v24_2026 --batch pilot --apply 1
    python -m scripts.run_apex_scoring_v24_2026 --batch ids --prospect-ids 9,72 --apply 1
    python -m scripts.run_apex_scoring_v24_2026 --batch all --apply 0|1
    python -m scripts.run_apex_scoring_v24_2026 --batch all --submit-batch --fallbacks 0 --apply 0|1
    python -m scripts.run_apex_scoring_v24_2026 --collect-batch msgbatch_... --fallbacks 0 --apply 0|1
    python -m scripts.run_apex_scoring_v24_2026 --verify
    python -m scripts.run_apex_scoring_v24_2026 --usage
    python -m scripts.run_apex_scoring_v24_2026 --rewrite-stored --apply 0|1   # capital / borderline (no API)

Flags:
    --apply 0|1          0 = dry run: builds every prompt, reports up-to-date /
                         replay / API-call counts, writes nothing, calls nothing.
    --force              Replace a v2.4 row whose inputs changed since it was scored.
    --max-calls N        Stop after N new API calls (default: unlimited).
    --model / --effort   Default claude-opus-5-5 / high. Both are part of the
                         request hash, so changing either re-scores.
    --fallbacks 0|1      Server-side refusal fallbacks (default 1).
    --accept-fallback 0|1  Score responses served by a fallback model (default 0).
    --submit-batch       Send every prospect that needs a new call as one Message Batch
                         (50% of the synchronous price, results within 24 h). Requires
                         --fallbacks 0: the Batches API rejects server-side fallbacks.
                         Stored responses are replayed locally, never resubmitted.
    --collect-batch ID   Score a finished batch through the same validate/store/write path.
                         Safe to re-run: written prospects read as UP-TO-DATE.
"""
from __future__ import annotations

import argparse
import inspect
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from draftos.apex.engine import compute_apex_tier, derive_capital_range, get_versioned_pvc, tier_borderline
from draftos.apex.llm_replay import (
    CallResult,
    build_request,
    call_model,
    lookup_call,
    request_params,
    request_sha256,
    result_from_message,
    store_call,
)
from draftos.apex.measurables import load_measurables
from draftos.apex.prompts import build_system_prompt, build_user_prompt
from draftos.apex.writer import backup_once, upsert_apex_score_v24
from draftos.db.connect import connect

# The v2.3 scorer owns the analyst override dicts and position resolution.
# Importing it does not run anything (its CLI is behind __main__).
from scripts import run_apex_scoring_2026 as v23

MODEL_VERSION   = "apex_v2.4"
SCORER_VERSION  = "v24.1"
WEIGHTS_VERSION = "pvc_pos_v2.4"
SEASON_ID       = 1
DEFAULT_MODEL   = "claude-opus-5-5"
DEFAULT_EFFORT  = "high"
MAX_TOKENS      = 16000
API_SLEEP_SEC   = 1

# Pilot: the three CB/S/QB misses from the grading plus two anchors.
PILOT_PIDS = (9, 72, 71, 41, 16)  # Simpson, Hood, Cisse, Bailey, Reese

# Never scored on the 2026 board (CLAUDE.md: calibration artifacts + non-2026 rows).
CALIBRATION_ARTIFACT_PIDS = frozenset({504, 880, 1278, 1371, 1391, 1729, 1925, 3011})
EXCLUDED_PIDS = CALIBRATION_ARTIFACT_PIDS | frozenset(v23.NON_2026_PROSPECT_PIDS) | frozenset({842})

V24_SYSTEM_ADDENDUM = """

======================================================================
APEX v2.4 OVERRIDES (these take precedence over anything above)
======================================================================
1. EVALUATION DATE: evaluate the prospect as of 2026-04-23, the eve of the
   2026 NFL Draft. Do not use, infer from, or mention where, when or whether he
   was drafted, his contract, or anything that happened after that date.
2. EVIDENCE RULE: you may use general knowledge of the player to judge traits.
   But in strengths, red_flags, signature_play and translation_risk, do NOT name
   a specific game, opponent, season, date or statistic unless it appears in the
   data in this prompt. Describe the recurring pattern instead (for example
   "against press-man looks" or "on third-and-long"). This replaces the Section E
   instruction to cite the stat and the instruction above to rely on training
   knowledge for production statistics.
3. PVC: report raw_score only. The engine applies a frozen position coefficient.
   Do not apply PVC or archetype weights yourself.
4. Your output is constrained to a JSON schema. Return exactly that object.
"""

_NUMBER_FIELDS = (
    "archetype_gap", "v_processing", "v_athleticism", "v_scheme_vers", "v_comp_tough",
    "v_character", "c1_public_record", "c2_motivation", "c3_psych_profile",
    "v_dev_traj", "v_production", "v_injury", "raw_score",
)
_TRAIT_FIELDS = tuple(f for f in _NUMBER_FIELDS if f not in ("archetype_gap", "raw_score"))
_FLAG_FIELDS = ("schwesinger_full", "schwesinger_half", "smith_rule", "two_way_premium")
_STRING_FIELDS = tuple(
    sorted(set(v23._REQUIRED_FIELDS) - set(_NUMBER_FIELDS) - set(_FLAG_FIELDS))
)
_NONEMPTY_FIELDS = ("strengths", "red_flags", "signature_play", "translation_risk", "archetype")
_GAP_LABELS = {"CLEAN", "SOLID", "TWEENER", "COMPRESSION", "NO_FIT"}
_CONFIDENCE = {"Tier A", "Tier B", "Tier C"}

_ARCH_FAMILY: dict[str, set[str]] = {
    "OT": {"OT", "OG", "C"}, "OG": {"OT", "OG", "C"}, "C": {"OT", "OG", "C"},
    "OL": {"OT", "OG", "C"},
    "ILB": {"ILB", "OLB", "LB"}, "OLB": {"ILB", "OLB", "LB"}, "LB": {"ILB", "OLB", "LB"},
    "IDL": {"IDL", "DT"}, "DT": {"IDL", "DT"},
}


def output_schema() -> dict:
    props: dict = {}
    for f in _NUMBER_FIELDS:
        props[f] = {"type": "number"}
    for f in _FLAG_FIELDS:
        props[f] = {"type": "integer"}
    for f in _STRING_FIELDS:
        props[f] = {"type": "string"}
    return {
        "type": "object",
        "properties": dict(sorted(props.items())),
        "required": sorted(props),
        "additionalProperties": False,
    }


def _arch_code(text: str | None) -> str | None:
    m = re.match(r"^\s*([A-Z]+-\d+)\b", text or "")
    return m.group(1) if m else None


def validate_v24(data: dict, position: str, forced_code: str | None) -> list[str]:
    """Stricter than v2.3: types, ranges, enums, archetype family, FM codes."""
    errors: list[str] = []
    missing = set(v23._REQUIRED_FIELDS) - set(data)
    if missing:
        return [f"missing fields: {sorted(missing)}"]
    for f in _TRAIT_FIELDS:
        v = data[f]
        if not isinstance(v, (int, float)) or not (1.0 <= float(v) <= 10.0):
            errors.append(f"{f}={v!r} outside 1-10")
    raw = data["raw_score"]
    if not isinstance(raw, (int, float)) or not (0.0 <= float(raw) <= 100.0):
        errors.append(f"raw_score={raw!r} outside 0-100")
    gap = data["archetype_gap"]
    if not isinstance(gap, (int, float)) or not (0.0 <= float(gap) <= 100.0):
        errors.append(f"archetype_gap={gap!r} outside 0-100")
    for f in _FLAG_FIELDS:
        if data[f] not in (0, 1):
            errors.append(f"{f}={data[f]!r} not 0/1")
    if data["gap_label"] not in _GAP_LABELS:
        errors.append(f"gap_label={data['gap_label']!r}")
    if data["eval_confidence"] not in _CONFIDENCE:
        errors.append(f"eval_confidence={data['eval_confidence']!r}")
    for f in _NONEMPTY_FIELDS:
        if not str(data.get(f) or "").strip():
            errors.append(f"{f} empty")
    code = _arch_code(data["archetype"])
    if code is None:
        errors.append(f"archetype={data['archetype']!r} not '[POS]-[N] Name'")
    elif forced_code:
        if code != forced_code:
            errors.append(f"archetype {code} != forced {forced_code}")
    else:
        prefix = code.split("-")[0]
        allowed = _ARCH_FAMILY.get(position, {position})
        if prefix not in allowed:
            errors.append(f"archetype {code} not in {position} family {sorted(allowed)}")
    if not re.match(r"^FM-[1-6]\b", str(data["failure_mode_primary"])):
        errors.append(f"failure_mode_primary={data['failure_mode_primary']!r}")
    sec = str(data["failure_mode_secondary"]).strip()
    if sec.upper() != "NONE" and not re.match(r"^FM-[1-6]\b", sec):
        errors.append(f"failure_mode_secondary={sec!r}")
    return errors


def compute_score(conn, data: dict, position: str, override_capital: str | None) -> dict:
    """Pure: stored response + frozen PVC -> score fields. Used for writes and --verify.

    Capital policy (Session 127, migration 0064): capital comes from the composite. An analyst
    override's capital_range was written before the draft; it is kept as analyst_capital (a note)
    and no longer replaces the derived range. tier_borderline flags composites within
    BORDERLINE_BAND of a tier cutoff.
    """
    raw = float(data["raw_score"])
    pvc = get_versioned_pvc(conn, WEIGHTS_VERSION, position)
    composite = round(raw * pvc, 1)
    return {
        "raw_score": raw,
        "pvc": pvc,
        "apex_composite": composite,
        "apex_tier": compute_apex_tier(composite),
        "capital": derive_capital_range(composite),
        "analyst_capital": override_capital,
        "tier_borderline": tier_borderline(composite),
    }


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

@dataclass
class ProspectInputs:
    prospect_id: int
    display_name: str
    position: str
    school: str
    forced_code: str | None
    override_capital: str | None
    ras_score: float | None
    user_prompt: str
    rejected_measurables: list[str]


def _override_fields(prospect_id: int) -> dict:
    """Same derivation as v2.3 _score_prospect, so analyst overrides carry over."""
    o = v23.ARCHETYPE_OVERRIDES.get(prospect_id) or {}
    arch_direction = o.get("archetype_direction")
    forced = o.get("forced_archetype")
    if arch_direction is None and o.get("archetype_rationale"):
        label = o.get("archetype_label") or forced or ""
        parts = [f"Assigned archetype: {label}\n\nRationale: {o['archetype_rationale']}"]
        for k in ("eval_confidence_note", "fm_4_note", "fm_6_note", "bust_warning", "divergence_note"):
            if o.get(k):
                parts.append(o[k])
        arch_direction = "\n\n".join(parts)
    return {
        "archetype_direction": arch_direction,
        "forced": forced,
        "label": o.get("archetype_label"),
        "paa_findings": o.get("paa_findings"),
        "eval_conf": o.get("eval_confidence"),
        "capital": o.get("capital_range"),
        "fm_flags": o.get("fm_flags"),
    }


def build_inputs(conn, prospect: dict, season_id: int) -> ProspectInputs:
    pid = prospect["prospect_id"]
    position = v23._resolve_position(pid, prospect["position_group"], prospect["position_raw"])
    school = prospect["school_canonical"] or "Unknown"
    name = prospect["display_name"]
    ov = _override_fields(pid)

    consensus = v23._get_consensus_data(conn, pid, season_id)
    ras = v23._get_ras_data(conn, pid, season_id)

    ctx = [
        f"  Prospect: {name} ({position}, {school})",
        f"  DraftOS consensus rank: #{consensus['consensus_rank']}  "
        f"score={consensus['consensus_score']:.1f}/100",
        f"  RAS (Relative Athletic Score): {ras:.2f}/10.00" if ras is not None
        else "  RAS: not available",
        "  Use general knowledge of the player to judge traits, under the v2.4 evidence rule.",
    ]
    web_context = "\n".join(ctx)

    measurables_block, rejected = load_measurables(conn, pid, season_id)
    arch_for_prefix = ov["forced"] or ov["label"]
    if arch_for_prefix:
        prefix = v23.MEASURABLES_ARCHETYPE_CONTEXT.get(arch_for_prefix.split()[0], "")
        if prefix and measurables_block:
            measurables_block = prefix + "\n\n" + measurables_block
    if measurables_block:
        web_context += "\n\n" + measurables_block

    # Comps only from an analyst-assigned archetype: v2.4 must not inherit v2.3's call.
    comp_code = _arch_code(ov["forced"] or ov["label"])
    comp_fm = ov["fm_flags"][0] if ov["fm_flags"] else None
    comp_context = v23._get_comp_context(conn, comp_code, comp_fm) if comp_code else ""

    user_prompt = build_user_prompt({
        "name": name,
        "position": position,
        "school": school,
        "consensus_rank": consensus["consensus_rank"],
        "consensus_tier": consensus["consensus_tier"],
        "consensus_score": consensus["consensus_score"],
        "ras_total": ras,
        "web_context": web_context,
        "archetype_direction": ov["archetype_direction"],
        "forced_archetype": bool(ov["forced"]),
        "paa_findings": ov["paa_findings"],
        "override_eval_conf": ov["eval_conf"],
        "override_capital": ov["capital"],
        "override_fm_flags": ov["fm_flags"],
        "comp_context": comp_context,
    })
    return ProspectInputs(
        prospect_id=pid,
        display_name=name,
        position=position,
        school=school,
        forced_code=_arch_code(ov["forced"]),
        override_capital=ov["capital"],
        ras_score=ras,
        user_prompt=user_prompt,
        rejected_measurables=rejected,
    )


def select_prospects(conn, batch: str, pids: list[int] | None, season_id: int) -> list[dict]:
    base = """
        SELECT p.prospect_id, p.display_name, p.position_group, p.position_raw,
               p.school_canonical, p.is_active,
               COALESCE(r.consensus_rank, 9999) AS consensus_rank
        FROM prospects p
        LEFT JOIN prospect_consensus_rankings r
          ON r.prospect_id = p.prospect_id AND r.season_id = p.season_id
        WHERE p.season_id = ? AND p.is_active = 1
    """
    if batch in ("pilot", "ids"):
        want = list(PILOT_PIDS) if batch == "pilot" else list(pids or [])
        if not want:
            raise SystemExit("--batch ids needs --prospect-ids")
        rows = conn.execute(
            base + f" AND p.prospect_id IN ({','.join('?' * len(want))})", (season_id, *want)
        ).fetchall()
        found = {r["prospect_id"] for r in rows}
        for pid in want:
            if pid not in found:
                print(f"  [SKIP] pid={pid}: not an active season-{season_id} prospect")
        order = {pid: i for i, pid in enumerate(want)}
        rows = sorted(rows, key=lambda r: order[r["prospect_id"]])
    elif batch == "all":
        # Same universe as v2.3 --batch all: active prospects with a non-calibration v2.3 score.
        rows = conn.execute(
            base + """
              AND EXISTS (SELECT 1 FROM apex_scores a
                          WHERE a.prospect_id = p.prospect_id AND a.season_id = p.season_id
                            AND a.model_version = 'apex_v2.3' AND a.is_calibration_artifact = 0)
            ORDER BY consensus_rank, p.prospect_id
            """,
            (season_id,),
        ).fetchall()
    else:
        raise SystemExit(f"unknown batch {batch!r}")

    out = []
    for r in rows:
        pid = r["prospect_id"]
        if pid in EXCLUDED_PIDS:
            print(f"  [SKIP] pid={pid} {r['display_name']}: calibration artifact / non-2026")
            continue
        cal = conn.execute(
            "SELECT 1 FROM apex_scores WHERE prospect_id=? AND season_id=? AND is_calibration_artifact=1",
            (pid, season_id),
        ).fetchone()
        if cal:
            print(f"  [SKIP] pid={pid} {r['display_name']}: flagged calibration artifact")
            continue
        try:
            mis = conn.execute(
                "SELECT 1 FROM apex_overrides WHERE prospect_id=? AND season_id=? "
                "AND override_type='POSITIONAL_MISCLASSIFICATION'",
                (pid, season_id),
            ).fetchone()
        except Exception:
            mis = None
        if mis:
            print(f"  [SKIP] pid={pid} {r['display_name']}: POSITIONAL_MISCLASSIFICATION override")
            continue
        out.append(dict(r))
    return out


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

@dataclass
class Tally:
    up_to_date: int = 0
    stale_skipped: int = 0
    replayed: int = 0
    api_calls: int = 0
    would_call: int = 0
    written: int = 0
    failed: int = 0
    fallback_held: int = 0
    rejected_measurables: int = 0
    failures: list[str] = field(default_factory=list)


def _parse(text: str | None) -> dict | None:
    if not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


@dataclass
class Prepared:
    inp: "ProspectInputs"
    label: str
    request: dict
    req_sha: str
    call: object  # stored apex_llm_calls row or None


def prepare(conn, prospect: dict, *, system_prompt: str, schema: dict, args, tally: Tally) -> Prepared | None:
    """Build the request and decide whether this prospect needs work.
    Returns None when it is up to date, stale without --force, or this is a dry run."""
    inp = build_inputs(conn, prospect, args.season_id)
    label = f"pid={inp.prospect_id} {inp.display_name} ({inp.position})"
    if inp.rejected_measurables:
        tally.rejected_measurables += 1
        print(f"  {label}: measurables refused -> unknown: {', '.join(inp.rejected_measurables)}")

    request = build_request(
        scorer_version=SCORER_VERSION, model=args.model, effort=args.effort,
        max_tokens=MAX_TOKENS, fallbacks=bool(args.fallbacks), schema=schema,
        system_prompt=system_prompt, user_prompt=inp.user_prompt,
    )
    req_sha = request_sha256(request)

    existing = conn.execute(
        """
        SELECT a.llm_call_id, c.request_sha256
        FROM apex_scores a LEFT JOIN apex_llm_calls c ON c.call_id = a.llm_call_id
        WHERE a.prospect_id = ? AND a.season_id = ? AND a.model_version = ?
        """,
        (inp.prospect_id, args.season_id, MODEL_VERSION),
    ).fetchone()
    if existing and existing["request_sha256"] == req_sha:
        tally.up_to_date += 1
        print(f"  UP-TO-DATE  {label}")
        return None
    if existing and not args.force:
        tally.stale_skipped += 1
        print(f"  STALE       {label}: inputs changed since scoring (pass --force to re-score)")
        return None

    call = lookup_call(conn, req_sha)
    if call is None and not args.apply:
        tally.would_call += 1
        print(f"  WOULD CALL  {label}  prompt={len(inp.user_prompt):,} chars")
        return None
    if call is not None and not args.apply:
        tally.replayed += 1
        print(f"  WOULD REPLAY {label}  (stored call {call['call_id']})")
        return None
    return Prepared(inp=inp, label=label, request=request, req_sha=req_sha, call=call)


def finish(conn, prep: Prepared, *, new_result: CallResult | None, system_prompt: str,
           args, tally: Tally, state: dict) -> None:
    """Validate a response (new or replayed), store a new one, and write the score."""
    inp, label, call = prep.inp, prep.label, prep.call
    if new_result is not None:
        if new_result.stop_reason != "end_turn" or not new_result.text:
            tally.failed += 1
            why = str(new_result.stop_reason) + (f"/{new_result.stop_category}" if new_result.stop_category else "")
            tally.failures.append(f"{label}: stop_reason={why}")
            print(f"  [FAIL] {label}: stop_reason={why} (not stored)")
            return
        text, fallback_used, served = new_result.text, new_result.fallback_used, new_result.model_served
    else:
        text, fallback_used, served = call["response_text"], bool(call["fallback_used"]), call["model_served"]
        tally.replayed += 1
        print(f"  REPLAY      {label}  (stored call {call['call_id']}, no API call)")

    data = _parse(text)
    errors = ["response is not a JSON object"] if data is None else validate_v24(
        data, inp.position, inp.forced_code
    )
    if errors:
        tally.failed += 1
        tally.failures.append(f"{label}: invalid response: {'; '.join(errors)}")
        print(f"  [FAIL] {label}: invalid response (not stored): {'; '.join(errors)}")
        return

    state["backed_up"] = backup_once(state["backed_up"])
    if new_result is not None:
        call_id = store_call(
            conn, req_sha=prep.req_sha, request=prep.request, system_prompt=system_prompt,
            result=new_result, season_id=args.season_id, prospect_id=inp.prospect_id,
            model_version=MODEL_VERSION,
        )
    else:
        call_id = int(call["call_id"])

    off_model = fallback_used or (served is not None and served != args.model)
    if off_model and not args.accept_fallback:
        conn.commit()  # keep the paid response; do not score it
        tally.fallback_held += 1
        print(f"  [HELD] {label}: served by {served} (fallback). Stored as call {call_id}, "
              f"not scored. Re-run with --accept-fallback 1 to score it.")
        return

    score = compute_score(conn, data, inp.position, inp.override_capital)
    data = dict(data)
    data["capital_base"] = score["capital"]
    data["capital_adjusted"] = score["capital"]
    upsert_apex_score_v24(
        conn,
        prospect_id=inp.prospect_id, season_id=args.season_id, model_version=MODEL_VERSION,
        apex_data=data, apex_composite=score["apex_composite"], apex_tier=score["apex_tier"],
        pvc=score["pvc"], ras_score=inp.ras_score, llm_call_id=call_id,
        weights_version=WEIGHTS_VERSION, scorer_version=SCORER_VERSION,
        tier_borderline=score["tier_borderline"], analyst_capital=score["analyst_capital"],
    )
    conn.commit()
    tally.written += 1
    print(f"  WRITTEN     {label}: {data['archetype']} raw={score['raw_score']:.1f} "
          f"x {score['pvc']} = {score['apex_composite']} {score['apex_tier']} | {score['capital']}")


def process_prospect(
    conn, client, prospect: dict, *, system_prompt: str, schema: dict, args, tally: Tally,
    state: dict,
) -> None:
    prep = prepare(conn, prospect, system_prompt=system_prompt, schema=schema, args=args, tally=tally)
    if prep is None:
        return
    new_result: CallResult | None = None
    if prep.call is None:
        if args.max_calls is not None and tally.api_calls >= args.max_calls:
            print(f"  DEFERRED    {prep.label}: --max-calls {args.max_calls} reached")
            return
        if tally.api_calls:
            time.sleep(API_SLEEP_SEC)
        print(f"  CALLING     {prep.label}  model={args.model} effort={args.effort}")
        tally.api_calls += 1
        try:
            new_result = call_model(client, prep.request, system_prompt)
        except Exception as e:  # typed SDK errors; fatal ones re-raised below
            name = type(e).__name__
            tally.failed += 1
            tally.failures.append(f"{prep.label}: {name}: {e}")
            print(f"  [ERROR] {prep.label}: {name}: {e}")
            if name in ("AuthenticationError", "PermissionDeniedError", "NotFoundError", "BadRequestError"):
                raise
            return
    finish(conn, prep, new_result=new_result, system_prompt=system_prompt, args=args,
           tally=tally, state=state)


# ---------------------------------------------------------------------------
# Message Batches (50% of the synchronous price; results within 24 h)
# ---------------------------------------------------------------------------
# The Batches API rejects the server-side `fallbacks` parameter, so batch mode
# requires --fallbacks 0. `fallbacks` is part of the request hash: a prospect
# scored synchronously with fallbacks on (the 5 pilot rows) reads as STALE in
# batch mode and is left alone unless --force. A refused batch request is
# reported, not stored; re-run those pids synchronously (fallbacks on) if wanted.
#
# custom_id = "p<pid>-<first 56 hex of request_sha256>", so --collect-batch needs
# no local state: each result is matched to the prospect and to the exact request.

BATCH_LOG_DIR = Path(__file__).resolve().parents[1] / "data" / "exports" / "apex_batches"


def _custom_id(pid: int, req_sha: str) -> str:
    return f"p{pid}-{req_sha[:56]}"


def _parse_custom_id(cid: str) -> tuple[int, str]:
    head, sha = cid.split("-", 1)
    return int(head[1:]), sha


def _estimate_per_call(conn, model: str) -> float | None:
    """Mean synchronous $/call for this model from recorded usage (list price)."""
    rates = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
    if model not in rates:
        return None
    r = conn.execute(
        "SELECT COUNT(*) n, SUM(input_tokens) i, SUM(output_tokens) o FROM apex_llm_calls "
        "WHERE model_requested = ? AND input_tokens IS NOT NULL", (model,),
    ).fetchone()
    if not r or not r["n"]:
        return None
    ri, ro = rates[model]
    return (r["i"] * ri + r["o"] * ro) / 1e6 / r["n"]


def submit_batch(conn, client, args) -> Tally:
    if args.fallbacks:
        raise SystemExit("Batch mode needs --fallbacks 0 (the Batches API rejects server-side fallbacks).")
    prospects = select_prospects(conn, args.batch, args.prospect_ids, args.season_id)
    system_prompt = build_system_prompt() + V24_SYSTEM_ADDENDUM
    schema = output_schema()
    mode = "APPLY" if args.apply else "DRY RUN"
    print(f"\nAPEX {MODEL_VERSION} ({SCORER_VERSION}) | BATCH SUBMIT | {mode} | batch={args.batch} | "
          f"{len(prospects)} prospects | model={args.model} effort={args.effort} | fallbacks=0")
    tally = Tally()
    state = {"backed_up": False}
    to_submit: list[Prepared] = []
    for p in prospects:
        prep = prepare(conn, p, system_prompt=system_prompt, schema=schema, args=args, tally=tally)
        if prep is None:
            continue
        if prep.call is not None:  # already paid for: replay now, do not resubmit
            finish(conn, prep, new_result=None, system_prompt=system_prompt, args=args,
                   tally=tally, state=state)
            continue
        to_submit.append(prep)
    if args.max_calls is not None:
        to_submit = to_submit[: args.max_calls]

    n = len(to_submit) if args.apply else tally.would_call
    if args.max_calls is not None and not args.apply:
        n = min(n, args.max_calls)
    per = _estimate_per_call(conn, args.model)
    est = f"~${per * n * 0.5:,.2f} at 50% batch pricing (sync ~${per * n:,.2f})" if per else "no usage history for this model"
    print(f"\nRequests to submit: {n} | estimate {est}")
    print(f"Summary: up-to-date={tally.up_to_date} stale-skipped={tally.stale_skipped} "
          f"replayed={tally.replayed} written={tally.written} failed={tally.failed}")
    if not args.apply:
        print("[DRY RUN] Nothing submitted. Re-run with --apply 1 to submit the batch.")
        return tally
    if not to_submit:
        print("Nothing to submit.")
        return tally

    requests = [{"custom_id": _custom_id(pr.inp.prospect_id, pr.req_sha),
                 "params": request_params(pr.request, system_prompt)} for pr in to_submit]
    batch = client.messages.batches.create(requests=requests)
    tally.api_calls = len(requests)
    BATCH_LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = {"batch_id": batch.id, "submitted_at": datetime.now(timezone.utc).isoformat(),
           "model": args.model, "effort": args.effort, "scorer_version": SCORER_VERSION,
           "requests": len(requests), "pids": [pr.inp.prospect_id for pr in to_submit]}
    (BATCH_LOG_DIR / f"{batch.id}.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    print(f"\nSUBMITTED batch {batch.id}: {len(requests)} requests "
          f"(status {getattr(batch, 'processing_status', '?')}).")
    print(f"Collect with: python -m scripts.run_apex_scoring_v24_2026 --collect-batch {batch.id} "
          f"--model {args.model} --effort {args.effort} --fallbacks 0 --apply 1")
    return tally


def collect_batch(conn, client, args) -> Tally:
    """Fetch a finished batch and score its results through the same validate/store/write path."""
    batch = client.messages.batches.retrieve(args.collect_batch)
    counts = getattr(batch, "request_counts", None)
    print(f"\nBatch {batch.id}: status={batch.processing_status} counts={counts}")
    tally = Tally()
    if batch.processing_status != "ended":
        print("Not finished yet. Results arrive within 24 h; run this again later.")
        return tally
    if not args.apply:
        print("[DRY RUN] Batch has ended. Re-run with --apply 1 to score its results.")
        return tally
    if args.fallbacks:
        raise SystemExit("Collect with --fallbacks 0 (the batch was submitted without fallbacks).")

    system_prompt = build_system_prompt() + V24_SYSTEM_ADDENDUM
    schema = output_schema()
    state = {"backed_up": False}
    results = list(client.messages.batches.results(batch.id))
    pids = sorted({_parse_custom_id(r.custom_id)[0] for r in results})
    by_pid = {p["prospect_id"]: p for p in select_prospects(conn, "ids", pids, args.season_id)}
    for r in sorted(results, key=lambda x: x.custom_id):  # results arrive in any order
        pid, sha_prefix = _parse_custom_id(r.custom_id)
        rtype = getattr(r.result, "type", None)
        if pid not in by_pid:
            tally.failed += 1
            tally.failures.append(f"pid={pid}: no longer an eligible prospect")
            print(f"  [SKIP] pid={pid}: no longer an eligible prospect")
            continue
        prep = prepare(conn, by_pid[pid], system_prompt=system_prompt, schema=schema, args=args, tally=tally)
        if prep is None:
            continue
        if not prep.req_sha.startswith(sha_prefix):
            tally.failed += 1
            tally.failures.append(f"{prep.label}: inputs changed after submission")
            print(f"  [STALE-INPUT] {prep.label}: inputs changed after the batch was submitted (not stored)")
            continue
        if prep.call is not None:
            finish(conn, prep, new_result=None, system_prompt=system_prompt, args=args, tally=tally, state=state)
            continue
        if rtype != "succeeded":
            tally.failed += 1
            err = getattr(getattr(r.result, "error", None), "type", None) or rtype
            tally.failures.append(f"{prep.label}: batch result {err}")
            print(f"  [FAIL] {prep.label}: batch result {err} (resubmit with --submit-batch)")
            continue
        tally.api_calls += 1
        finish(conn, prep, new_result=result_from_message(r.result.message), system_prompt=system_prompt,
               args=args, tally=tally, state=state)
    print(f"\nSummary: results={len(results)} written={tally.written} up-to-date={tally.up_to_date} "
          f"replayed={tally.replayed} held-fallback={tally.fallback_held} failed={tally.failed}")
    for f in tally.failures:
        print(f"  FAILED: {f}")
    return tally


def run(conn, client, args) -> Tally:
    prospects = select_prospects(conn, args.batch, args.prospect_ids, args.season_id)
    system_prompt = build_system_prompt() + V24_SYSTEM_ADDENDUM
    schema = output_schema()
    mode = "APPLY" if args.apply else "DRY RUN"
    print(f"\nAPEX {MODEL_VERSION} ({SCORER_VERSION}, {WEIGHTS_VERSION}) | {mode} | "
          f"batch={args.batch} | {len(prospects)} prospects | model={args.model} effort={args.effort}")
    tally = Tally()
    state = {"backed_up": False}
    for p in prospects:
        process_prospect(conn, client, p, system_prompt=system_prompt, schema=schema,
                         args=args, tally=tally, state=state)
    print(
        f"\nSummary: up-to-date={tally.up_to_date} stale-skipped={tally.stale_skipped} "
        f"replayed={tally.replayed} api-calls={tally.api_calls} would-call={tally.would_call} "
        f"written={tally.written} held-fallback={tally.fallback_held} failed={tally.failed} "
        f"| prospects with refused measurables={tally.rejected_measurables}"
    )
    for f in tally.failures:
        print(f"  FAILED: {f}")
    if not args.apply:
        print("[DRY RUN] No API calls, no writes. Re-run with --apply 1.")
    return tally


# ---------------------------------------------------------------------------
# Verify / usage
# ---------------------------------------------------------------------------

def verify(conn, season_id: int = SEASON_ID) -> list[str]:
    """Recompute every v2.4 row from its stored response. Returns problems ([] = OK)."""
    problems: list[str] = []
    rows = conn.execute(
        """
        SELECT a.*, p.position_group, p.position_raw
        FROM apex_scores a JOIN prospects p ON p.prospect_id = a.prospect_id
        WHERE a.season_id = ? AND a.model_version = ?
        """,
        (season_id, MODEL_VERSION),
    ).fetchall()
    for r in rows:
        pid = r["prospect_id"]
        if r["llm_call_id"] is None or r["weights_version"] is None or r["scorer_version"] is None:
            problems.append(f"pid={pid}: missing provenance")
            continue
        if r["apex_composite"] is None or r["apex_composite"] > 100:
            problems.append(f"pid={pid}: composite {r['apex_composite']} > 100")
        call = conn.execute("SELECT * FROM apex_llm_calls WHERE call_id=?", (r["llm_call_id"],)).fetchone()
        if call is None:
            problems.append(f"pid={pid}: llm_call_id {r['llm_call_id']} not found")
            continue
        if request_sha256(json.loads(call["request_json"])) != call["request_sha256"]:
            problems.append(f"pid={pid}: request hash mismatch on call {call['call_id']}")
        if call["prospect_id"] != pid:
            problems.append(f"pid={pid}: call {call['call_id']} belongs to pid {call['prospect_id']}")
        data = _parse(call["response_text"])
        if data is None:
            problems.append(f"pid={pid}: stored response unparseable")
            continue
        position = v23._resolve_position(pid, r["position_group"], r["position_raw"])
        override_capital = (v23.ARCHETYPE_OVERRIDES.get(pid) or {}).get("capital_range")
        s = compute_score(conn, data, position, override_capital)
        for k_row, k_s in (("raw_score", "raw_score"), ("pvc", "pvc"),
                           ("apex_composite", "apex_composite"), ("apex_tier", "apex_tier"),
                           ("capital_base", "capital"), ("capital_adjusted", "capital"),
                           ("tier_borderline", "tier_borderline"),
                           ("analyst_capital", "analyst_capital")):
            if r[k_row] != s[k_s]:
                problems.append(f"pid={pid}: {k_row} row={r[k_row]!r} replay={s[k_s]!r}")
        if r["matched_archetype"] != data.get("archetype"):
            problems.append(f"pid={pid}: archetype row={r['matched_archetype']!r} replay={data.get('archetype')!r}")
    print(f"v2.4 rows checked: {len(rows)} | problems: {len(problems)}")
    return problems


CAPITAL_POLICY_RATIONALE = (
    "S127 v2.4 capital policy (migration 0064): capital_base/capital_adjusted derived from the "
    "v2.4 composite; the analyst pre-draft capital_range is kept in analyst_capital as a note. "
    "tier_borderline flags composites within BORDERLINE_BAND of a tier cutoff."
)


def rewrite_stored(conn, args) -> list[dict]:
    """Bring stored v2.4 rows in line with compute_score. No API call; composite and tier never
    change (same response, same PVC). Logs every capital change in override_log."""
    rows = conn.execute(
        """
        SELECT a.*, p.position_group, p.position_raw, p.display_name
        FROM apex_scores a JOIN prospects p ON p.prospect_id = a.prospect_id
        WHERE a.season_id = ? AND a.model_version = ? ORDER BY a.apex_composite DESC
        """,
        (args.season_id, MODEL_VERSION),
    ).fetchall()
    changes: list[dict] = []
    for r in rows:
        pid = r["prospect_id"]
        call = conn.execute("SELECT response_text FROM apex_llm_calls WHERE call_id=?",
                            (r["llm_call_id"],)).fetchone()
        data = _parse(call["response_text"]) if call else None
        if data is None:
            print(f"  [SKIP] pid={pid}: no stored response")
            continue
        position = v23._resolve_position(pid, r["position_group"], r["position_raw"])
        override_capital = (v23.ARCHETYPE_OVERRIDES.get(pid) or {}).get("capital_range")
        s = compute_score(conn, data, position, override_capital)
        if (r["apex_composite"], r["apex_tier"]) != (s["apex_composite"], s["apex_tier"]):
            print(f"  [SKIP] pid={pid}: composite/tier differ from replay; run --verify")
            continue
        new = {"capital_base": s["capital"], "capital_adjusted": s["capital"],
               "tier_borderline": s["tier_borderline"], "analyst_capital": s["analyst_capital"]}
        if all(r[k] == v for k, v in new.items()):
            continue
        changes.append({"pid": pid, "name": r["display_name"], "composite": r["apex_composite"],
                        "tier": r["apex_tier"], "old_capital": r["capital_adjusted"], **new})

    cap = [c for c in changes if c["old_capital"] != c["capital_adjusted"]]
    flagged = sum(1 for r in rows if tier_borderline(r["apex_composite"]))
    print(f"\nv2.4 rows: {len(rows)} | rows to update: {len(changes)} | capital changes: {len(cap)} "
          f"| borderline tiers: {flagged}")
    for c in cap:
        print(f"  CAPITAL  pid={c['pid']:<5} {c['name']:<24} {c['composite']:>5} {c['tier']:<6} "
              f"{c['old_capital']!r} -> {c['capital_adjusted']!r}")
    if not args.apply:
        print("[DRY RUN] No writes. Re-run with --apply 1.")
        return changes
    if not changes:
        print("Nothing to update.")
        return changes
    backup_once(False)
    now = datetime.now(timezone.utc).isoformat()
    for c in changes:
        conn.execute(
            """UPDATE apex_scores SET capital_base=?, capital_adjusted=?, tier_borderline=?,
               analyst_capital=? WHERE prospect_id=? AND season_id=? AND model_version=?""",
            (c["capital_base"], c["capital_adjusted"], c["tier_borderline"], c["analyst_capital"],
             c["pid"], args.season_id, MODEL_VERSION),
        )
        if c["old_capital"] != c["capital_adjusted"]:
            conn.execute(
                "INSERT INTO override_log (prospect_id, season_id, model_version, override_type, "
                "field_changed, old_value, new_value, magnitude, rationale, applied_at, applied_by) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (c["pid"], args.season_id, MODEL_VERSION, "CAPITAL_POLICY_V24", "capital_adjusted",
                 c["old_capital"], c["capital_adjusted"], None, CAPITAL_POLICY_RATIONALE, now,
                 "run_apex_scoring_v24_2026 --rewrite-stored"),
            )
    conn.commit()
    print(f"Updated {len(changes)} rows; {len(cap)} override_log rows (CAPITAL_POLICY_V24).")
    return changes


def usage(conn) -> None:
    rows = conn.execute(
        """
        SELECT model_requested, model_served, COUNT(*) n, SUM(input_tokens) i, SUM(output_tokens) o,
               SUM(fallback_used) fb
        FROM apex_llm_calls WHERE model_version = ? GROUP BY 1, 2
        """,
        (MODEL_VERSION,),
    ).fetchall()
    if not rows:
        print("No v2.4 calls recorded yet.")
        return
    for r in rows:
        n, i, o = r["n"], r["i"] or 0, r["o"] or 0
        print(f"{r['model_requested']} (served {r['model_served']}): {n} calls, "
              f"input {i:,} tok (avg {i // n:,}), output {o:,} tok (avg {o // n:,}), fallbacks {r['fb']}")
        if r["model_requested"] == "claude-opus-5-5":
            per = (i * 4 + o * 20) / 1e6 / n
            print(f"  ~${per:.3f} per prospect at $4/$20 per MTok list price "
                  f"(check your account's actual rate); x269 prospects ~ ${per * 269:,.0f}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _make_client(apply: bool):
    if not apply:
        return None
    import anthropic

    params = inspect.signature(anthropic.Anthropic(api_key="probe").beta.messages.create).parameters
    if "output_config" not in params or "fallbacks" not in params:
        raise SystemExit(
            f"anthropic SDK {anthropic.__version__} is too old for v2.4 (needs output_config "
            "and fallbacks). Run: pip install -r requirements-scoring.txt"
        )
    key = v23._resolve_api_key()
    return anthropic.Anthropic(api_key=key, max_retries=4) if key else anthropic.Anthropic(max_retries=4)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", choices=("pilot", "ids", "all"))
    ap.add_argument("--prospect-ids", type=lambda s: [int(x) for x in s.split(",") if x.strip()])
    ap.add_argument("--apply", type=int, choices=(0, 1), default=0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--effort", default=DEFAULT_EFFORT, choices=("low", "medium", "high", "xhigh", "max"))
    ap.add_argument("--fallbacks", type=int, choices=(0, 1), default=1)
    ap.add_argument("--accept-fallback", type=int, choices=(0, 1), default=0)
    ap.add_argument("--season-id", type=int, default=SEASON_ID)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--usage", action="store_true")
    ap.add_argument("--submit-batch", action="store_true",
                    help="Submit the selected prospects as one Message Batch (50%% price, needs --fallbacks 0)")
    ap.add_argument("--rewrite-stored", action="store_true",
                    help="Recompute capital / tier_borderline / analyst_capital on stored v2.4 rows (no API)")
    ap.add_argument("--collect-batch", metavar="BATCH_ID",
                    help="Score the results of a submitted batch (run after it has ended)")
    args = ap.parse_args(argv)

    with connect() as conn:
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='apex_llm_calls'"
        ).fetchone() is None:
            print("ERROR: migration 0063 not applied. Run: python -m draftos.db.migrate")
            return 2
        cols = {r[1] for r in conn.execute("PRAGMA table_info(apex_scores)")}
        if "tier_borderline" not in cols:
            print("ERROR: migration 0064 not applied. Run: python -m draftos.db.migrate")
            return 2
        if args.rewrite_stored:
            rewrite_stored(conn, args)
            return 0
        if args.verify:
            problems = verify(conn, args.season_id)
            for p in problems:
                print(f"  PROBLEM: {p}")
            print("OK: v2.4 rows reproduce from stored responses" if not problems else "FAIL")
            return 1 if problems else 0
        if args.usage:
            usage(conn)
            return 0
        if args.collect_batch:
            client = _make_client(True)  # reading batch status is free; scoring still needs --apply 1
            tally = collect_batch(conn, client, args)
            return 1 if tally.failed else 0
        if not args.batch:
            ap.error("--batch is required unless --verify, --usage or --collect-batch")
        client = _make_client(bool(args.apply))
        tally = submit_batch(conn, client, args) if args.submit_batch else run(conn, client, args)
    return 1 if tally.failed else 0


if __name__ == "__main__":
    sys.exit(main())
