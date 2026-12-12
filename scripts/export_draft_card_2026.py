"""
export_draft_card_2026.py — DraftOS Draft Card exporter (2026, season_id=1).

Renders one self-contained HTML Draft Card per prospect in the DraftOS detail
drawer style (scripts/draftos_drawer_reference.html). EXPORT LAYER ONLY:
reads the DB, never writes to it, never calls the API. No backup is needed
because nothing in the database changes.

Score row selection (--mode)
  at_draft (default)
    1. Drafted prospects: the apex_scores row whose apex_composite matches
       draft_results.apex_score_at_draft (the card the board showed at the pick).
    2. Otherwise: the newest row scored before Round 1 opened (DRAFT_R1_START_UTC).
    3. Otherwise: the newest row.
  latest
    The newest apex_scores row.
  Calibration artifacts (is_calibration_artifact=1) and inactive prospects
  (prospects.is_active=0) are never exported.

Fallback rules (each one that fires is printed on the card and in the manifest)
  F1 CAPITAL   For rows written before the Session 65 capital patch
               (model_version in PRE_CAPITAL_PATCH_VERSIONS), capital is
               re-derived from apex_composite with
               draftos.apex.engine.derive_capital_range. Later rows keep their
               stored capital, including analyst-written conditional ranges.
  F2 BORROW    Fields missing on the selected row (failure modes, translation
               risk) are borrowed from the newest other row for the same
               prospect that has them, with the source apex_id shown.
  F3 SIGNATURE A signature play is used only if it sits on the selected row and
               its apex_id is not in SIGNATURE_PLAY_SUPPRESS. Otherwise the card
               shows a "Signature Rep" built from the pass-rush charting CSV, or
               no signature block when there is no charting row.
  F4 COMPS     Comps are chosen by mechanism from historical_comps. COMP_OVERRIDES
               replaces a pick by pid, with its rationale printed on the card.

Usage
  python -m scripts.export_draft_card_2026 --pid 41 --apply 0
  python -m scripts.export_draft_card_2026 --pid 41 --apply 1
  python -m scripts.export_draft_card_2026 --batch drafted --apply 1
  python -m scripts.export_draft_card_2026 --batch all --mode latest --apply 1

Output
  data/exports/draft_cards/{slug}_{pid}_2026.html
  data/exports/draft_cards/draft_cards_manifest_2026.json

Idempotent: output depends only on DB state and the charting CSV (no run
timestamps in the HTML). Files whose content is unchanged are not rewritten.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from draftos.apex.engine import derive_capital_range, get_pvc  # noqa: E402

SEASON_ID = 1
DRAFT_YEAR = 2026
# Round 1 opened Thursday 2026-04-23 20:00 ET = 2026-04-24 00:00 UTC.
DRAFT_R1_START_UTC = "2026-04-24T00:00:00+00:00"
AT_DRAFT_MATCH_TOL = 0.05
# Model versions whose stored capital predates the Session 65 composite-based patch.
PRE_CAPITAL_PATCH_VERSIONS = frozenset({"apex_v2.2"})

DEFAULT_DB = ROOT / "data" / "edge" / "draftos.sqlite"
DEFAULT_OUT = ROOT / "data" / "exports" / "draft_cards"
PASS_RUSH_CSV = ROOT / "PASSRUSHMOVES4-23-26 - PASSRUSHMOVES4-23-26.csv"
MANIFEST_NAME = f"draft_cards_manifest_{DRAFT_YEAR}.json"

EXCLUDED_TAG_NAMES = {"apex_rank_2026"}

# F3 — signature plays that must not be printed. Keyed by apex_scores.apex_id
# so a future rescore with clean text is not suppressed by accident.
SIGNATURE_PLAY_SUPPRESS: dict[int, str] = {
    793: ("David Bailey v2.3: cites the 'Red River Showdown vs Oklahoma'. That is the "
          "Texas-Oklahoma game; Texas Tech does not play in it. No source in repo."),
}

# F4 — comp overrides by prospect_id. Each entry names the historical_comps row
# (player_name + archetype_code), the card archetype it applies to
# (when_archetype), and the rationale printed on the card. An override never
# fires on a card scored under a different archetype.
COMP_OVERRIDES: dict[int, dict[str, dict[str, str]]] = {
    41: {
        "ceiling": {
            "player_name": "Von Miller",
            "archetype_code": "EDGE-1",
            "when_archetype": "EDGE-1",
            "rationale": ("Speed-based EDGE-1 is the mechanism match for a 251-lb speed rusher; "
                          "power/length EDGE-1 comps (Mack, Peppers) win a different way."),
        },
    },
}

FM_PIP_COLORS = {1: "#e05c5c", 2: "#e8a84a", 3: "#5b9cf0", 4: "#e05c5c", 5: "#c47ae0", 6: "#a57ee0"}
TIER_STYLE = {
    "ELITE":  ("var(--elite)", "var(--elite-dim)", "rgba(240,192,64,.38)", "★ Elite", "Top tier"),
    "DAY1":   ("var(--cold)", "var(--cold-dim)", "rgba(126,180,226,.32)", "Day 1", "R1 value"),
    "DAY2":   ("var(--green)", "var(--green-dim)", "rgba(90,184,122,.28)", "Day 2", "R2–R3 value"),
    "DAY3":   ("var(--mid)", "var(--wire)", "var(--wire2)", "Day 3", "R4–R7 value"),
    "UDFA-P": ("var(--dim)", "transparent", "var(--wire)", "UDFA-P", "Priority FA"),
    "UDFA":   ("var(--dim)", "transparent", "var(--wire)", "UDFA", "Free agent"),
}
SCARCITY_NOTES = {
    "QB": "Franchise QBs are the scarcest asset in pro football.",
    "EDGE": "Franchise EDGE rushers go top-10 at 3x the rate of any other position.",
    "CB": "CB-1 man-cover corners number 8–10 NFL-wide.",
    "OT": "Blindside OTs with pass-pro ceiling go top-15 at 2x the non-QB rate.",
    "S": "Rangy single-high safeties are rarer than the label implies.",
    "IDL": "3-tech disruptors command R1 capital; 1-tech anchors go R2–R3.",
    "WR": "WR-1 separators number 12–15 NFL-wide.",
    "TE": "Receiving Y-tight ends are the rarest skill position.",
    "RB": "RB capital is structurally depressed (PVC 0.70).",
    "ILB": "Coverage-capable ILBs are the fastest-rising positional premium.",
    "OLB": "Pass-rush OLBs go R1–R2; pure run-stoppers fall to R3–UDFA.",
    "OG": "Interior OL value is scheme-sensitive.",
    "C": "Green Dot centers are rarer than the position suggests.",
}


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def slugify(t: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]", "_", (t or "").lower())).strip("_")


def norm_name(t: str) -> str:
    return re.sub(r"[^a-z]", "", (t or "").lower())


def split_arch(a: str) -> tuple[str, str]:
    m = re.match(r"\s*([A-Z]+-\d+)\s*(.*)", a or "")
    return (m.group(1), m.group(2).strip()) if m else ("", (a or "").strip())


def fm_num(fm: str | None) -> int | None:
    m = re.search(r"FM-(\d+)", fm or "")
    return int(m.group(1)) if m else None


def sentences(text: str | None, limit: int = 3) -> list[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text.strip())
    return [p.strip() for p in parts if p.strip()][:limit]


def split_score(v: float | None) -> tuple[str, str]:
    if v is None:
        return "—", ""
    whole, dec = f"{v:.1f}".split(".")
    return whole, "." + dec


def ro_connect(db: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


# ─────────────────────────────────────────────────────────────────────────────
# Data access
# ─────────────────────────────────────────────────────────────────────────────

def eligible_rows(conn, pid: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT a.* FROM apex_scores a JOIN prospects p ON p.prospect_id=a.prospect_id "
        "WHERE a.prospect_id=? AND a.season_id=? AND p.season_id=? AND p.is_active=1 "
        "AND COALESCE(a.is_calibration_artifact,0)=0 "
        "ORDER BY a.scored_at DESC, a.apex_id DESC", (pid, SEASON_ID, SEASON_ID))]


def draft_result(conn, pid: int) -> dict | None:
    r = conn.execute("SELECT * FROM draft_results WHERE prospect_id=? AND season_id=?",
                     (pid, SEASON_ID)).fetchone()
    return dict(r) if r else None


def select_row(rows: list[dict], dr: dict | None, mode: str) -> tuple[dict | None, str]:
    if not rows:
        return None, "no eligible apex_scores row"
    if mode == "latest":
        return rows[0], "latest scored row"
    if dr and dr.get("apex_score_at_draft") is not None:
        target = float(dr["apex_score_at_draft"])
        hit = [r for r in rows if r["apex_composite"] is not None
               and abs(float(r["apex_composite"]) - target) < AT_DRAFT_MATCH_TOL]
        if hit:
            return hit[0], f"matched draft_results.apex_score_at_draft={target:.1f}"
    pre = [r for r in rows if (r["scored_at"] or "") < DRAFT_R1_START_UTC]
    if pre:
        return pre[0], "newest row scored before Round 1"
    return rows[0], "latest scored row (no pre-draft row)"


def as_of_composites(conn, mode: str) -> dict[int, tuple[float, str]]:
    """Composite per active non-calibration prospect under the same selection rule
    (without the draft_results match, which only exists for drafted players)."""
    cutoff = DRAFT_R1_START_UTC if mode == "at_draft" else "9999"
    out: dict[int, tuple[float, str]] = {}
    for r in conn.execute(
        "SELECT a.prospect_id, a.apex_composite, p.position_group, a.scored_at "
        "FROM apex_scores a JOIN prospects p ON p.prospect_id=a.prospect_id "
        "WHERE a.season_id=? AND p.is_active=1 AND COALESCE(a.is_calibration_artifact,0)=0 "
        "AND a.apex_composite IS NOT NULL AND a.scored_at < ? "
        "ORDER BY a.prospect_id, a.scored_at DESC, a.apex_id DESC", (SEASON_ID, cutoff)):
        if r["prospect_id"] not in out:
            out[r["prospect_id"]] = (float(r["apex_composite"]), r["position_group"])
    return out


def position_rank(pid: int, composite: float, pos: str, pool: dict[int, tuple[float, str]]) -> int:
    pool = dict(pool)
    pool[pid] = (composite, pos)
    peers = sorted(((c, p_id) for p_id, (c, g) in pool.items() if g == pos), key=lambda t: (-t[0], t[1]))
    return [p_id for _, p_id in peers].index(pid) + 1


def load_pass_rush(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return {norm_name(r["PLAYER"]): r for r in csv.DictReader(fh)}


def pct(v: str | None) -> float:
    try:
        return float((v or "").strip().rstrip("%"))
    except ValueError:
        return 0.0


def charting_signature(pr: dict, ten_split: float | None) -> str:
    fams = {"speed": pct(pr.get("OVERALL_SPEED")), "inside": pct(pr.get("OVERALL_INSIDE")),
            "power": pct(pr.get("OVERALL_POWER"))}
    moves = {k.split("_", 1)[1].replace("(1)", "").replace("(2)", "").replace("-", " ").lower(): pct(v)
             for k, v in pr.items() if k.startswith(("POWER_", "INSIDE_", "SPEED_"))}
    top_move, top_pct = max(moves.items(), key=lambda kv: (kv[1], kv[0]))
    lead = max(fams.items(), key=lambda kv: kv[1])
    burst = f"A {ten_split:.2f} ten-yard split sets up the rush. " if ten_split else ""
    counter = ""
    if lead[0] == "speed" and fams["inside"] >= 20:
        counter = (f" When tackles overset to protect the corner he goes back inside: "
                   f"{fams['inside']:.1f}% of wins come on inside moves.")
    return (f"{burst}{lead[0].capitalize()} is the primary win mechanism at {lead[1]:.1f}% of "
            f"{pr.get('WINS', '?')} charted wins; the single most-used winning move is the "
            f"{top_move} ({top_pct:.1f}%).{counter}")


def pick_comps(conn, pid: int, arch_code: str, fm_primary: str | None) -> tuple[dict | None, dict | None, list[str]]:
    notes: list[str] = []
    rows = [dict(r) for r in conn.execute(
        "SELECT comp_id, player_name, archetype_code, translation_outcome, fm_code, outcome_summary, "
        "peak_years, comp_confidence FROM historical_comps ORDER BY comp_id")]
    fam = arch_code.split("-")[0] if arch_code else ""
    conf_rank = {"A": 0, "B": 1, "C": 2}

    def by_conf(c):
        return (conf_rank.get(c.get("comp_confidence") or "", 3), c["comp_id"])

    same = [c for c in rows if c["archetype_code"] == arch_code]
    hits = sorted([c for c in same if c["translation_outcome"] == "HIT"],
                  key=lambda c: (c["fm_code"] is not None, *by_conf(c)))
    ceiling = hits[0] if hits else None

    fm = f"FM-{fm_num(fm_primary)}" if fm_num(fm_primary) else None
    risk_pool = [c for c in rows if c["translation_outcome"] in ("PARTIAL", "MISS")]

    def has_fm(c):
        return fm and fm in re.findall(r"FM-\d+", c.get("fm_code") or "")
    fm_risk = (next(iter(sorted([c for c in risk_pool if c["archetype_code"] == arch_code and has_fm(c)], key=by_conf)), None)
               or next(iter(sorted([c for c in risk_pool if c["archetype_code"].startswith(fam + "-") and has_fm(c)], key=by_conf)), None)
               or next(iter(sorted([c for c in risk_pool if c["archetype_code"] == arch_code], key=by_conf)), None))

    for slot, ov in COMP_OVERRIDES.get(pid, {}).items():
        if ov.get("when_archetype") and ov["when_archetype"] != arch_code:
            continue
        match = next((c for c in rows if c["player_name"] == ov["player_name"]
                      and c["archetype_code"] == ov["archetype_code"]), None)
        if not match:
            notes.append(f"F4 override for {slot} ({ov['player_name']}) not found in historical_comps; auto pick kept")
            continue
        prev = (ceiling if slot == "ceiling" else fm_risk)
        if slot == "ceiling":
            ceiling = match
        else:
            fm_risk = match
        notes.append(f"F4 {slot} comp set to {match['player_name']} (auto pick: "
                     f"{prev['player_name'] if prev else 'none'}). {ov['rationale']}")
    return ceiling, fm_risk, notes


def team_fit(conn, team_name: str | None, pid: int) -> dict | None:
    if not team_name:
        return None
    t = conn.execute("SELECT team_id FROM team_draft_context WHERE team_name=? AND season_id=?",
                     (team_name, SEASON_ID)).fetchone()
    if not t:
        return None
    f = conn.execute("SELECT * FROM team_prospect_fit WHERE prospect_id=? AND team_id=? AND season_id=?",
                     (pid, t["team_id"], SEASON_ID)).fetchone()
    return dict(f) if f else None


# ─────────────────────────────────────────────────────────────────────────────
# Card assembly
# ─────────────────────────────────────────────────────────────────────────────

def build_card(conn, pid: int, mode: str, pool, pass_rush) -> dict | None:
    p = conn.execute("SELECT * FROM prospects WHERE prospect_id=? AND season_id=? AND is_active=1",
                     (pid, SEASON_ID)).fetchone()
    if not p:
        return None
    p = dict(p)
    rows = eligible_rows(conn, pid)
    dr = draft_result(conn, pid)
    row, why = select_row(rows, dr, mode)
    if row is None:
        return None
    fallbacks: list[str] = []

    # F1 capital
    composite = float(row["apex_composite"])
    stored = row.get("capital_adjusted") or row.get("capital_base")
    if row.get("model_version") in PRE_CAPITAL_PATCH_VERSIONS or not stored:
        capital = derive_capital_range(composite)
        if capital != (stored or "").split(",")[0].strip():
            fallbacks.append(f"F1 capital re-derived from composite {composite:.1f}: {capital} "
                             f"(stored on row: {stored or 'none'})")
    else:
        capital = stored

    # F2 borrow
    borrowed: dict[str, str | None] = {}
    for field in ("failure_mode_primary", "failure_mode_secondary", "translation_risk"):
        val = row.get(field)
        if not val:
            donor = next((r for r in rows if r["apex_id"] != row["apex_id"] and r.get(field)), None)
            if donor:
                val = donor[field]
                fallbacks.append(f"F2 {field} borrowed from {donor['model_version']} (apex_id {donor['apex_id']})")
        borrowed[field] = val

    # F3 signature
    sig_label, sig_text = None, None
    raw_sig = row.get("signature_play")
    if raw_sig and row["apex_id"] not in SIGNATURE_PLAY_SUPPRESS:
        sig_label, sig_text = "Signature Play", raw_sig
    else:
        if raw_sig:
            fallbacks.append(f"F3 signature play suppressed (apex_id {row['apex_id']}): "
                             f"{SIGNATURE_PLAY_SUPPRESS[row['apex_id']]}")
        pr = pass_rush.get(norm_name(p["display_name"]))
        if pr:
            m = conn.execute("SELECT ten_yard_split FROM prospect_measurables WHERE prospect_id=? AND season_id=?",
                             (pid, SEASON_ID)).fetchone()
            sig_label = "Signature Rep · charting"
            sig_text = charting_signature(pr, m["ten_yard_split"] if m else None)
            fallbacks.append("F3 signature rep built from pass-rush charting CSV (4/23/26)")

    arch_code, arch_name = split_arch(row.get("matched_archetype"))
    ceiling, fm_risk, comp_notes = pick_comps(conn, pid, arch_code, borrowed["failure_mode_primary"])
    fallbacks.extend(comp_notes)

    if mode == "at_draft" and dr and dr.get("consensus_rank_at_draft"):
        consensus = int(dr["consensus_rank_at_draft"])
    else:
        c = conn.execute("SELECT consensus_rank FROM prospect_consensus_rankings WHERE prospect_id=? AND season_id=?",
                         (pid, SEASON_ID)).fetchone()
        consensus = c["consensus_rank"] if c else None

    div = conn.execute("SELECT divergence_flag, divergence_rank_delta FROM divergence_flags "
                       "WHERE prospect_id=? AND season_id=? AND model_version=? ORDER BY div_id DESC LIMIT 1",
                       (pid, SEASON_ID, row["model_version"])).fetchone()
    ras = conn.execute("SELECT ras_total FROM ras WHERE prospect_id=? AND season_id=?", (pid, SEASON_ID)).fetchone()
    tags = [r["tag_name"] for r in conn.execute(
        "SELECT td.tag_name FROM prospect_tags pt JOIN tag_definitions td ON td.tag_def_id=pt.tag_def_id "
        "WHERE pt.prospect_id=? AND pt.is_active=1 ORDER BY td.display_order, td.tag_def_id", (pid,))
        if r["tag_name"] not in EXCLUDED_TAG_NAMES][:4]

    return {
        "pid": pid, "p": p, "row": row, "row_reason": why, "mode": mode, "dr": dr,
        "composite": composite, "capital": capital, "fm1": borrowed["failure_mode_primary"],
        "fm2": borrowed["failure_mode_secondary"], "translation_risk": borrowed["translation_risk"],
        "sig_label": sig_label, "sig_text": sig_text, "arch_code": arch_code, "arch_name": arch_name,
        "ceiling": ceiling, "fm_risk": fm_risk, "consensus": consensus,
        "pos_rank": position_rank(pid, composite, p["position_group"], pool),
        "div": dict(div) if div else None, "ras": ras["ras_total"] if ras else None, "tags": tags,
        "fit": team_fit(conn, dr["team_name"] if dr else None, pid), "fallbacks": fallbacks,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Rendering
# ─────────────────────────────────────────────────────────────────────────────

CSS = """
:root{color-scheme:dark;--ink:#0a0c0f;--ink2:#0f1318;--ink3:#161b22;--page:#060809;
--wire:rgba(255,255,255,0.06);--wire2:rgba(255,255,255,0.11);--wire3:rgba(255,255,255,0.20);
--dim:rgba(255,255,255,0.40);--mid:rgba(255,255,255,0.62);--text:rgba(255,255,255,0.92);
--cold:#7eb4e2;--cold2:#4a90d4;--cold-dim:rgba(126,180,226,0.10);--cold-dim2:rgba(126,180,226,0.20);
--amber:#e8a84a;--amber2:#c98828;--amber-dim:rgba(232,168,74,0.13);--red:#e05c5c;--red-dim:rgba(224,92,92,0.12);
--green:#5ab87a;--green-dim:rgba(90,184,122,0.12);--elite:#f0c040;--elite-dim:rgba(240,192,64,0.12);--violet:#a57ee0;
--cond:"Barlow Condensed","Arial Narrow",system-ui,sans-serif;--body:"Barlow",system-ui,-apple-system,"Segoe UI",sans-serif}
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
body{background:var(--page);color:var(--text);font-family:var(--body);padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:24px 40px}
.drawer{max-width:1080px;margin:0 auto;display:grid;grid-template-columns:270px minmax(0,1fr);background:var(--ink);border:1px solid var(--wire2);border-left:4px solid transparent;border-image:linear-gradient(180deg,var(--cold),var(--violet),var(--amber),var(--green)) 1}
.num{font-variant-numeric:tabular-nums}
.rail{background:var(--ink2);border-right:1px solid var(--wire2);padding:28px 20px 22px 24px;display:flex;flex-direction:column;gap:16px;min-width:0}
.pos-chip{display:inline-flex;align-items:center;gap:6px;background:var(--cold-dim2);border:1px solid rgba(74,144,212,.5);border-radius:3px;padding:3px 10px;font-size:10px;font-weight:700;letter-spacing:.10em;color:var(--cold);text-transform:uppercase;width:fit-content}
.dot{width:5px;height:5px;border-radius:50%;background:currentColor;opacity:.75}
.player-name{font-family:var(--cond);font-size:56px;font-weight:900;line-height:.86;letter-spacing:-.02em;text-transform:uppercase;overflow-wrap:anywhere}
.name-slash{width:34px;height:2px;background:linear-gradient(90deg,var(--cold2),transparent);margin-top:10px}
.meta-row{display:flex;flex-wrap:wrap;gap:5px}
.meta-chip{font-size:10px;font-weight:600;color:var(--mid);background:var(--wire);border:1px solid var(--wire2);border-radius:3px;padding:2px 8px;letter-spacing:.04em}
.meta-chip.hi{color:var(--cold);border-color:rgba(126,180,226,.28);background:var(--cold-dim)}
.meta-chip.pick{color:var(--elite);border-color:rgba(240,192,64,.32);background:var(--elite-dim)}
.apex-window{background:var(--ink3);border:1px solid var(--wire2);border-radius:5px;padding:16px 16px 12px;display:grid;gap:12px}
.score-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.lbl{font-size:8px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--dim)}
.score-val{font-family:var(--cond);font-size:46px;font-weight:800;line-height:.92;color:var(--cold)}
.score-val.apex{color:var(--amber)}
.score-val small{font-size:22px;font-weight:600;opacity:.65}
.tier-badge{display:flex;align-items:center;justify-content:space-between;border-radius:4px;padding:9px 14px}
.tier-text{font-family:var(--cond);font-size:22px;font-weight:900;letter-spacing:.12em;text-transform:uppercase}
.tier-sub{font-size:8px;font-weight:700;letter-spacing:.10em;text-transform:uppercase;color:var(--dim)}
.formula{font-family:var(--cond);font-size:10px;color:var(--dim);letter-spacing:.04em}
.sec-h{font-size:8px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--dim);display:flex;align-items:center;gap:8px;margin-bottom:9px}
.sec-h::after{content:"";flex:1;height:1px;background:var(--wire)}
.trait{display:grid;grid-template-columns:76px 1fr 24px;gap:8px;align-items:center;margin-bottom:7px}
.trait span:first-child{font-size:11px;font-weight:500;color:var(--mid)}
.track{height:3px;background:var(--wire);border-radius:2px;overflow:hidden}
.fill{display:block;height:100%;border-radius:2px;background:var(--green)}
.fill.mid{background:var(--cold)} .fill.lo{background:var(--amber)}
.tv{font-family:var(--cond);font-size:13px;font-weight:700;text-align:right}
.conf-row{display:grid;grid-template-columns:1fr 1fr;gap:6px}
.box{background:var(--ink3);border:1px solid var(--wire);border-radius:4px;padding:9px 11px;display:grid;gap:3px}
.box .v{font-family:var(--cond);font-size:15px;font-weight:700}
.green{color:var(--green)} .amber{color:var(--amber)} .cold{color:var(--cold)} .red{color:var(--red)}
.capital-val{font-family:var(--cond);font-size:19px;font-weight:700}
.note{font-size:10px;color:var(--dim);line-height:1.5}
.watermark{margin-top:auto;padding-top:12px;border-top:1px solid var(--wire);display:flex;justify-content:space-between;align-items:flex-end;gap:10px}
.brand{font-family:var(--cond);font-size:13px;font-weight:900;letter-spacing:.2em;color:rgba(255,255,255,.16);line-height:1.2}
.brand small{display:block;font-size:8px;letter-spacing:.08em;font-weight:600}
.wm-meta{font-size:8px;color:var(--dim);text-align:right;line-height:1.7;letter-spacing:.04em}
.content{padding:28px 30px 32px 28px;display:flex;flex-direction:column;gap:22px;position:relative;overflow:hidden;min-width:0}
.ghost{position:absolute;right:-10px;top:6px;font-family:var(--cond);font-size:150px;font-weight:900;line-height:.9;color:rgba(255,255,255,.035);pointer-events:none;user-select:none}
.arch-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;position:relative}
.arch-code{font-family:var(--cond);font-size:12px;font-weight:700;letter-spacing:.18em;color:var(--cold);margin-bottom:4px}
.arch-name{font-family:var(--cond);font-size:clamp(30px,5vw,42px);font-weight:800;text-transform:uppercase;color:var(--amber);line-height:.95;text-wrap:balance}
.ras{text-align:right;flex-shrink:0}
.ras .v{font-family:var(--cond);font-size:34px;font-weight:800;color:var(--green);line-height:1}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.htag{display:inline-flex;align-items:center;padding:3px 10px;border-radius:3px;font-size:10px;font-weight:700;letter-spacing:.06em;text-transform:uppercase}
.htag.t0{background:var(--green-dim);border:1px solid rgba(90,184,122,.3);color:var(--green)}
.htag.t1{background:var(--cold-dim);border:1px solid rgba(126,180,226,.28);color:var(--cold)}
.htag.t2{background:var(--amber-dim);border:1px solid rgba(232,168,74,.28);color:var(--amber)}
.htag.t3{background:var(--wire);border:1px solid var(--wire2);color:var(--mid)}
.sec-d{font-size:9px;font-weight:700;letter-spacing:.18em;text-transform:uppercase;color:var(--dim);display:flex;align-items:center;gap:8px;margin-bottom:12px}
.sec-d::after{content:"";flex:1;height:1px;background:var(--wire)}
.pips{display:grid;grid-template-columns:repeat(6,1fr);gap:4px;margin-bottom:10px}
.pip{height:5px;border-radius:2px;background:var(--wire2)}
.fm-tags{display:flex;flex-wrap:wrap;gap:6px}
.fm-tag{padding:5px 11px;border-radius:3px;font-size:11px;font-weight:700;letter-spacing:.03em;border:1px solid}
.sig{background:var(--ink3);border:1px solid var(--wire);border-left:3px solid var(--cold2);border-radius:0 5px 5px 0;padding:13px 16px;display:grid;gap:7px}
.sig-lbl{font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--cold);display:flex;align-items:center;gap:7px}
.sig p{font-size:13px;line-height:1.65;color:var(--mid);font-style:italic}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.panel{background:var(--ink3);border:1px solid var(--wire);border-radius:5px;padding:14px 15px;min-width:0}
.ph{font-size:10px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;margin-bottom:8px;display:flex;align-items:center;gap:7px}
.ph i{width:7px;height:7px;border-radius:1px;display:inline-block}
.ph.g{color:var(--green)} .ph.g i{background:var(--green)}
.ph.r{color:var(--red)} .ph.r i{background:var(--red)}
.item{font-size:12px;line-height:1.6;color:var(--mid);padding:8px 0;border-top:1px solid var(--wire);display:flex;gap:9px}
.item:first-of-type{border-top:0}
.item::before{content:"";width:3px;height:3px;border-radius:50%;margin-top:8px;flex-shrink:0;background:var(--green)}
.panel.rf .item::before{background:rgba(224,92,92,.65)}
.risk{background:var(--amber-dim);border:1px solid rgba(232,168,74,.22);border-left:3px solid var(--amber2);border-radius:0 5px 5px 0;padding:12px 16px;display:flex;gap:11px}
.risk b{font-family:var(--cond);font-size:15px;color:var(--amber);line-height:1.4}
.risk p{font-size:12px;line-height:1.65;color:rgba(232,168,74,.88)}
.scheme{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.scard{background:var(--ink3);border:1px solid var(--wire);border-radius:5px;padding:12px;display:grid;gap:5px;align-content:start}
.scard .k{font-size:8px;font-weight:700;letter-spacing:.14em;text-transform:uppercase}
.scard .t{font-family:var(--cond);font-size:15px;font-weight:700}
.scard p{font-size:11px;color:var(--mid);line-height:1.5}
.comps{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.comp{background:var(--ink3);border:1px solid var(--wire2);border-left:3px solid var(--green);border-radius:5px;padding:15px 16px;display:grid;gap:7px;align-content:start}
.comp.partial{border-left-color:var(--amber)} .comp.miss{border-left-color:var(--red)}
.comp .k{font-size:9px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--green)}
.comp.partial .k{color:var(--amber)} .comp.miss .k{color:var(--red)}
.comp h3{font-family:var(--cond);font-size:30px;font-weight:900;text-transform:uppercase;line-height:1;letter-spacing:.01em}
.badge{display:inline-flex;align-items:center;gap:5px;width:fit-content;font-size:9px;font-weight:700;letter-spacing:.10em;text-transform:uppercase;padding:2px 8px;border-radius:2px;background:var(--green-dim);color:var(--green);border:1px solid rgba(90,184,122,.25)}
.comp.partial .badge{background:var(--amber-dim);color:var(--amber);border-color:rgba(232,168,74,.25)}
.comp.miss .badge{background:var(--red-dim);color:var(--red);border-color:rgba(224,92,92,.25)}
.badge::before{content:"";width:4px;height:4px;border-radius:50%;background:currentColor}
.comp p{font-size:11.5px;line-height:1.65;color:var(--mid)}
.comp .yr{font-family:var(--cond);font-size:10px;color:rgba(255,255,255,.28);letter-spacing:.06em}
.prov{border-top:1px solid var(--wire);padding-top:12px;display:grid;gap:4px}
.prov li{font-size:10px;color:var(--dim);line-height:1.55;list-style:none}
.foot{font-family:var(--cond);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:rgba(255,255,255,.2);text-align:right}
@media (max-width:820px){.drawer{grid-template-columns:1fr}.rail{border-right:0;border-bottom:1px solid var(--wire2)}
.two,.comps,.scheme{grid-template-columns:1fr}.content{padding:22px 18px 26px}.ghost{font-size:110px}}
"""


def trait_row(label: str, val) -> str:
    if val is None:
        return (f'<div class="trait"><span>{esc(label)}</span><span class="track"></span>'
                f'<span class="tv">—</span></div>')
    v = float(val)
    cls = "" if v >= 8.0 else ("mid" if v >= 6.5 else "lo")
    if label == "Processing" and v < 9.0:
        cls = "mid" if v >= 6.5 else "lo"
    return (f'<div class="trait"><span>{esc(label)}</span><span class="track"><span class="fill {cls}" '
            f'style="width:{min(v, 10) * 10:.0f}%"></span></span><span class="tv num">{v:.1f}</span></div>')


def fm_tag(fm: str | None) -> str:
    n = fm_num(fm)
    if not n:
        return ""
    c = FM_PIP_COLORS[n]
    return (f'<span class="fm-tag" style="color:{c};border-color:{c}55;background:{c}24">{esc(fm)}</span>')


def comp_card(c: dict | None, kind: str) -> str:
    if not c:
        return ""
    outcome = (c.get("translation_outcome") or "").upper()
    cls = {"HIT": "", "PARTIAL": "partial", "MISS": "miss"}.get(outcome, "")
    label = "Archetype Ceiling" if kind == "ceiling" else "FM Risk Comp"
    yrs = f'<span class="yr">{esc(c["peak_years"])}</span>' if c.get("peak_years") else ""
    fm = f' · {esc(c["fm_code"])}' if c.get("fm_code") and kind != "ceiling" else ""
    return (f'<div class="comp {cls}"><span class="k">{label}</span><h3>{esc(c["player_name"])}</h3>'
            f'<span class="badge">{esc(outcome.title())}{fm}</span>'
            f'<p>{esc(c.get("outcome_summary"))}</p>{yrs}</div>')


def render(card: dict) -> str:
    p, row, dr = card["p"], card["row"], card["dr"]
    pos, name = p["position_group"], p["display_name"]
    first, _, last = name.partition(" ")
    name_html = f"{esc(first)}<br>{esc(last)}" if last else esc(first)
    raw = row.get("raw_score")
    pvc = row.get("pvc") if row.get("pvc") is not None else get_pvc(pos)
    rw, rd = split_score(raw)
    aw, ad = split_score(card["composite"])
    tier = (row.get("apex_tier") or "").upper()
    tcol, tbg, tbd, ttxt, tsub = TIER_STYLE.get(tier, TIER_STYLE["DAY3"])
    ver = (row.get("model_version") or "").replace("apex_", "")

    chips = [f'<span class="meta-chip">{esc(p["school_canonical"])}</span>']
    if card["consensus"]:
        chips.append(f'<span class="meta-chip">Consensus #{card["consensus"]}</span>')
    chips.append(f'<span class="meta-chip hi">#{card["pos_rank"]} at {esc(pos)}</span>')
    if dr:
        abbr = card["fit"]["team_id"] if card["fit"] else dr["team_name"]
        chips.append(f'<span class="meta-chip pick">Drafted R{dr["pick_round"]} P{dr["pick_in_round"]} · {esc(abbr)}</span>')

    div = card["div"]
    if div:
        flag = (div["divergence_flag"] or "").replace("_", " ").title().replace("Apex", "APEX")
        delta = div["divergence_rank_delta"]
        dcls = "amber" if "ALIGNED" in (div["divergence_flag"] or "") else ("cold" if "HIGH" in div["divergence_flag"] else "red")
        div_txt = f'{esc(flag)} {delta:+d}' if delta is not None else esc(flag)
    else:
        dcls, div_txt = "", "—"
    conf = row.get("eval_confidence") or "—"
    ccls = "green" if conf.endswith("A") else ("cold" if conf.endswith("B") else "amber")

    cap_note = SCARCITY_NOTES.get(pos, "")
    if dr:
        cap_note = f'Selected #{dr["pick_overall"]} overall. {cap_note}'

    ghost = f'#{dr["pick_overall"]}' if dr else (f'#{card["consensus"]}' if card["consensus"] else "")
    state = (f'Card state: at the pick, {esc(ver)}' if card["mode"] == "at_draft"
             else f'Card state: latest, {esc(ver)}')
    scored = (row.get("scored_at") or "")[:10]

    tags = "".join(f'<span class="htag t{i % 4}">{esc(t)}</span>' for i, t in enumerate(card["tags"]))
    pips_on = {fm_num(card["fm1"]), fm_num(card["fm2"])}
    pips = "".join(f'<span class="pip" style="background:{FM_PIP_COLORS[i]}"></span>' if i in pips_on
                   else '<span class="pip"></span>' for i in range(1, 7))
    fm_block = ""
    if card["fm1"] or card["fm2"]:
        fm_block = (f'<div><div class="sec-d">Failure Mode Risk</div><div class="pips" aria-hidden="true">{pips}</div>'
                    f'<div class="fm-tags">{fm_tag(card["fm1"])}{fm_tag(card["fm2"])}</div></div>')

    sig_block = ""
    if card["sig_text"]:
        sig_block = (f'<div class="sig"><div class="sig-lbl"><span class="dot"></span>{esc(card["sig_label"])}</div>'
                     f'<p>{esc(card["sig_text"])}</p></div>')

    strengths = "".join(f'<div class="item">{esc(s)}</div>' for s in sentences(row.get("strengths")))
    flags = "".join(f'<div class="item">{esc(s)}</div>' for s in sentences(row.get("red_flags")))
    sr_block = (f'<div class="two"><div class="panel"><div class="ph g"><i></i>Strengths</div>{strengths}</div>'
                f'<div class="panel rf"><div class="ph r"><i></i>Red Flags</div>{flags}</div></div>'
                if strengths or flags else "")
    risk_block = (f'<div class="risk"><b>!</b><p>{esc(card["translation_risk"])}</p></div>'
                  if card["translation_risk"] else "")

    scheme_block = ""
    fit = card["fit"]
    if fit:
        why_for = " ".join(json.loads(fit["why_for"] or "[]")) or "—"
        why_against = " ".join(json.loads(fit["why_against"] or "[]")) or "—"
        scheme_txt = (fit.get("fit_explanation") or "").split("|")
        scheme_name = scheme_txt[1].strip().replace("_", " ") if len(scheme_txt) > 1 else ""
        scheme_block = (
            f'<div><div class="sec-d">Scheme Landing · {esc(fit["team_id"])}</div><div class="scheme">'
            f'<div class="scard"><span class="k" style="color:var(--dim)">Landing spot</span>'
            f'<span class="t num">{esc(scheme_name)} · fit {fit["fit_score"]:.1f}</span>'
            f'<p>{esc(fit["fit_tier"])} tier, "{esc(fit["verdict"])}". Deployment {fit["deployment_fit"]} · '
            f'pick {fit["pick_fit"]} · FM risk {fit["fm_risk_score"]}.</p></div>'
            f'<div class="scard"><span class="k green">Working for him</span><p>{esc(why_for)}</p></div>'
            f'<div class="scard"><span class="k red">Working against him</span><p>{esc(why_against)}</p></div>'
            f'</div></div>')

    comps_html = comp_card(card["ceiling"], "ceiling") + comp_card(card["fm_risk"], "fm")
    comps_block = (f'<div><div class="sec-d">Historical Comps</div><div class="comps">{comps_html}</div></div>'
                   if comps_html else "")

    prov = [f"Score row: {esc(row['model_version'])} apex_id {row['apex_id']}, scored {esc(scored)} "
            f"({esc(card['row_reason'])})."] + [esc(f) for f in card["fallbacks"]]
    prov_html = "".join(f"<li>{x}</li>" for x in prov)
    foot_n = f'#{dr["pick_overall"]:03d} overall' if dr else f'#{card["pid"]}'

    return f"""<meta charset="utf-8">
<title>{esc(name)} Draft Card</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800;900&family=Barlow:ital,wght@0,400;0,500;0,600;0,700;1,400&display=swap">
<style>{CSS}</style>
<!-- Generated by scripts/export_draft_card_2026.py — do not hand-edit; re-run the exporter. -->
<article class="drawer">
<aside class="rail">
<div style="display:grid;gap:10px">
<span class="pos-chip"><span class="dot"></span>{esc(pos)}</span>
<div><div class="player-name">{name_html}</div><div class="name-slash"></div></div>
<div class="meta-row">{''.join(chips)}</div>
</div>
<div class="apex-window">
<div class="score-grid">
<div><div class="lbl">Player Grade</div><div class="score-val num">{rw}<small>{rd}</small></div></div>
<div><div class="lbl">APEX Score</div><div class="score-val apex num">{aw}<small>{ad}</small></div></div>
</div>
<div class="tier-badge" style="background:{tbg};border:1px solid {tbd}"><span class="tier-text" style="color:{tcol}">{ttxt}</span><span class="tier-sub">{tsub}</span></div>
<div class="formula num">RPG {raw if raw is not None else '—'} × PVC {float(pvc):.2f} ({esc(pos)}) = APEX {card['composite']:.1f}</div>
</div>
<div><div class="sec-h">Football Traits</div>
{trait_row("Processing", row.get("v_processing"))}{trait_row("Athleticism", row.get("v_athleticism"))}{trait_row("Comp. Tough", row.get("v_comp_tough"))}{trait_row("Durability", row.get("v_injury"))}
</div>
<div><div class="sec-h">System Traits</div>
{trait_row("Scheme Vers.", row.get("v_scheme_vers"))}{trait_row("Production", row.get("v_production"))}{trait_row("Dev. Traj.", row.get("v_dev_traj"))}{trait_row("Character", row.get("v_character"))}
</div>
<div class="conf-row">
<div class="box"><span class="lbl">Confidence</span><span class="v {ccls}">{esc(conf)}</span></div>
<div class="box"><span class="lbl">Divergence</span><span class="v {dcls}">{div_txt}</span></div>
</div>
<div class="box"><span class="lbl">Draft Capital</span><span class="capital-val">{esc(card['capital'])}</span><span class="note">{esc(cap_note)}</span></div>
<div class="watermark"><div class="brand">DRAFTOS<small>{esc(ver)} · {DRAFT_YEAR}</small></div>
<div class="wm-meta">{'#' + str(card['consensus']) + ' · ' if card['consensus'] else ''}{esc(pos)} · {esc(p['school_canonical'])}<br>{state}</div></div>
</aside>
<section class="content">
<div class="ghost" aria-hidden="true">{esc(ghost)}</div>
<div>
<div class="arch-head"><div><div class="arch-code">{esc(card['arch_code'])}</div><div class="arch-name">{esc(card['arch_name'])}</div></div>
<div class="ras"><div class="lbl">RAS Score</div><div class="v num">{f"{card['ras']:.2f}" if card['ras'] is not None else '—'}</div></div></div>
<div class="tags">{tags}</div>
</div>
{fm_block}
{sig_block}
{sr_block}
{risk_block}
{scheme_block}
{comps_block}
<ul class="prov"><li><b>Provenance</b></li>{prov_html}</ul>
<div class="foot">DraftOS · {DRAFT_YEAR} Draft Class · {esc(foot_n)}</div>
</section>
</article>
"""


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def target_pids(conn, args) -> list[int]:
    if args.pid:
        return sorted(set(args.pid))
    base = ("SELECT DISTINCT a.prospect_id FROM apex_scores a JOIN prospects p ON p.prospect_id=a.prospect_id "
            "WHERE a.season_id=? AND p.is_active=1 AND COALESCE(a.is_calibration_artifact,0)=0")
    if args.batch == "drafted":
        q = base + " AND a.prospect_id IN (SELECT prospect_id FROM draft_results WHERE season_id=?) ORDER BY 1"
        return [r[0] for r in conn.execute(q, (SEASON_ID, SEASON_ID))]
    if args.batch == "top50":
        q = base + (" AND a.prospect_id IN (SELECT prospect_id FROM prospect_consensus_rankings "
                    "WHERE season_id=? AND consensus_rank<=50) ORDER BY 1")
        return [r[0] for r in conn.execute(q, (SEASON_ID, SEASON_ID))]
    return [r[0] for r in conn.execute(base + " ORDER BY 1", (SEASON_ID,))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pid", type=int, action="append", help="prospect_id (repeatable)")
    g.add_argument("--batch", choices=["drafted", "top50", "all"])
    ap.add_argument("--mode", choices=["at_draft", "latest"], default="at_draft")
    ap.add_argument("--apply", type=int, choices=[0, 1], default=0)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--pass-rush-csv", type=Path, default=PASS_RUSH_CSV)
    args = ap.parse_args(argv)

    conn = ro_connect(args.db)
    pool = as_of_composites(conn, args.mode)
    pass_rush = load_pass_rush(args.pass_rush_csv)
    pids = target_pids(conn, args)

    manifest_path = args.out_dir / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}

    written = unchanged = skipped = 0
    print(f"[draft-cards] mode={args.mode} apply={args.apply} targets={len(pids)} out={args.out_dir}")
    for pid in pids:
        card = build_card(conn, pid, args.mode, pool, pass_rush)
        if card is None:
            skipped += 1
            print(f"  SKIP pid={pid}: inactive, calibration-only, or unscored")
            continue
        doc = render(card)
        digest = hashlib.sha256(doc.encode("utf-8")).hexdigest()
        fname = f"{slugify(card['p']['display_name'])}_{pid}_{DRAFT_YEAR}.html"
        path = args.out_dir / fname
        same = path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest
        status = "UNCHANGED" if same else ("WRITE" if args.apply else "WOULD WRITE")
        print(f"  {status:<11} pid={pid:<5} {card['p']['display_name']:<26} "
              f"{card['row']['model_version']} {card['composite']:.1f} {card['row'].get('apex_tier')} "
              f"fallbacks={len(card['fallbacks'])}")
        for f in card["fallbacks"]:
            print(f"      - {f}")
        if same:
            unchanged += 1
        elif args.apply:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(doc, encoding="utf-8")
            written += 1
        manifest[f"{pid}:{args.mode}"] = {
            "prospect_id": pid, "display_name": card["p"]["display_name"], "mode": args.mode,
            "file": fname, "apex_id": card["row"]["apex_id"], "model_version": card["row"]["model_version"],
            "apex_composite": card["composite"], "apex_tier": card["row"].get("apex_tier"),
            "row_reason": card["row_reason"], "fallbacks": card["fallbacks"], "sha256": digest,
        }

    if args.apply:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        new_manifest = json.dumps(dict(sorted(manifest.items())), indent=2, ensure_ascii=False) + "\n"
        if not manifest_path.exists() or manifest_path.read_text(encoding="utf-8") != new_manifest:
            manifest_path.write_text(new_manifest, encoding="utf-8")
    print(f"[draft-cards] written={written} unchanged={unchanged} skipped={skipped}"
          + ("" if args.apply else "  (dry run: nothing written; re-run with --apply 1)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
