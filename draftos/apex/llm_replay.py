"""
APEX v2.4 record-and-replay for model calls.

Current Claude models reject sampling parameters (temperature, top_p, top_k), so a
re-run cannot be made deterministic by asking for temperature 0. Instead every
accepted response is stored in apex_llm_calls, keyed by the sha256 of the canonical
request. A re-run with identical inputs replays the stored response and makes no API
call, so the same inputs always produce the same score.

The request hash covers everything that can change the response: scorer version,
model, effort, max_tokens, fallback setting, output schema, the full system prompt
(by its sha256) and the full user prompt.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def build_request(
    *,
    scorer_version: str,
    model: str,
    effort: str,
    max_tokens: int,
    fallbacks: bool,
    schema: dict,
    system_prompt: str,
    user_prompt: str,
) -> dict:
    return {
        "scorer_version": scorer_version,
        "model": model,
        "effort": effort,
        "max_tokens": max_tokens,
        "fallbacks": bool(fallbacks),
        "schema": schema,
        "system_sha256": sha256_text(system_prompt),
        "user_prompt": user_prompt,
    }


def request_sha256(request: dict) -> str:
    return sha256_text(canonical_json(request))


def lookup_call(conn, req_sha: str):
    return conn.execute(
        "SELECT * FROM apex_llm_calls WHERE request_sha256 = ?", (req_sha,)
    ).fetchone()


@dataclass
class CallResult:
    text: str | None
    stop_reason: str | None
    model_served: str | None
    fallback_used: bool
    input_tokens: int | None
    output_tokens: int | None
    stop_category: str | None = None


def request_params(request: dict, system_prompt: str) -> dict:
    """Messages API parameters for a stored request (no fallbacks). Shared by the
    synchronous path and the Message Batches path, so both send the same request."""
    return dict(
        model=request["model"],
        max_tokens=request["max_tokens"],
        system=system_prompt,
        messages=[{"role": "user", "content": request["user_prompt"]}],
        output_config={
            "effort": request["effort"],
            "format": {"type": "json_schema", "schema": request["schema"]},
        },
    )


def result_from_message(resp) -> CallResult:
    """Read a Messages API response (sync or a batch result's message) by field."""
    text = None
    fallback_used = False
    for block in (getattr(resp, "content", None) or []):
        btype = getattr(block, "type", None)
        if btype == "fallback":
            fallback_used = True
        elif btype == "text" and text is None:
            text = block.text
    usage = getattr(resp, "usage", None)
    for entry in (getattr(usage, "iterations", None) or []):
        if getattr(entry, "type", None) == "fallback_message":
            fallback_used = True
    details = getattr(resp, "stop_details", None)
    return CallResult(
        text=text,
        stop_reason=getattr(resp, "stop_reason", None),
        model_served=getattr(resp, "model", None),
        fallback_used=fallback_used,
        input_tokens=getattr(usage, "input_tokens", None),
        output_tokens=getattr(usage, "output_tokens", None),
        stop_category=getattr(details, "category", None) if details else None,
    )


def call_model(client, request: dict, system_prompt: str) -> CallResult:
    """One synchronous Messages API call. Raises the SDK's typed errors on API failure."""
    kwargs = request_params(request, system_prompt)
    if request["fallbacks"]:
        resp = client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
    else:
        resp = client.messages.create(**kwargs)
    return result_from_message(resp)


def store_call(
    conn,
    *,
    req_sha: str,
    request: dict,
    system_prompt: str,
    result: CallResult,
    season_id: int,
    prospect_id: int,
    model_version: str,
) -> int:
    """Insert the prompt text (once) and the call row. Does not commit."""
    conn.execute(
        "INSERT OR IGNORE INTO apex_prompt_texts (sha256, text) VALUES (?, ?)",
        (request["system_sha256"], system_prompt),
    )
    cur = conn.execute(
        """
        INSERT INTO apex_llm_calls (
            request_sha256, season_id, prospect_id, model_version, scorer_version,
            model_requested, model_served, fallback_used, effort, system_sha256,
            request_json, response_text, stop_reason, input_tokens, output_tokens, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            req_sha, season_id, prospect_id, model_version, request["scorer_version"],
            request["model"], result.model_served, int(result.fallback_used), request["effort"],
            request["system_sha256"], canonical_json(request), result.text, result.stop_reason,
            result.input_tokens, result.output_tokens,
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    return int(cur.lastrowid)
