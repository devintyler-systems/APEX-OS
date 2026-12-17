"""
APEX v2.4 measurables guard.

Builds the measurables block for the scoring prompt from prospect_measurables,
field by field, and refuses to pass an implausible value to the model.

Why (Session 125 review, finding D-measurables):
  - bigboard_2026 stores height in scout notation (6011 = 6'1 1/8"), which the v2.3
    prompt rendered as 500'11".
  - Some bigboard_2026 rows have their timed and jump columns shifted (the forty
    column holds a vertical or broad jump). Ty Simpson's v2.3 prompt said 40yd = 34.5.
    The shift is per row, not per column (pre-batch review, Session 127): 43 of 611
    rows with a forty have one outside the plausible range. On the unshifted rows,
    where jfosterfilm_2026 has the same field, bigboard agrees within tolerance on
    forty 170/173, 10-yd 168/168, broad 85/85 and vertical 90/100, but on shuttle only
    87/137 and 3-cone 79/128.

Rules:
  1. jfosterfilm_2026 is the primary source for every field.
  2. bigboard_2026 fills size fields (height after scout-notation conversion, weight,
     arm, wingspan, hand) when jfosterfilm has no plausible value.
  3. bigboard_2026 fills forty, 10-yd, vertical and broad (BIGBOARD_TIMED_FALLBACK)
     only when its row is unshifted, i.e. that row's forty is itself plausible.
     A shifted row contributes no timed or jump field. Shuttle and 3-cone never come
     from bigboard_2026 (agreement too low to trust).
  4. Every value must fall inside PLAUSIBLE_RANGES or it is reported as unknown.
"""
from __future__ import annotations

PRIMARY_SOURCE = "jfosterfilm_2026"
SIZE_ONLY_SOURCE = "bigboard_2026"

SIZE_FIELDS = ("height_in", "weight_lbs", "arm_length", "wingspan", "hand_size")
TIMED_FIELDS = (
    "ten_yard_split", "forty_yard_dash", "shuttle", "three_cone",
    "vertical_jump", "broad_jump",
)
# bigboard timed/jump fields that agree with jfosterfilm on unshifted rows.
BIGBOARD_TIMED_FALLBACK = ("forty_yard_dash", "ten_yard_split", "vertical_jump", "broad_jump")
SCORE_FIELDS = ("ath_score", "speed_score", "acc_score", "agi_score", "size_score", "prod_score")

PLAUSIBLE_RANGES: dict[str, tuple[float, float]] = {
    "height_in":       (64.0, 84.0),
    "weight_lbs":      (150.0, 400.0),
    "arm_length":      (28.0, 37.5),
    "wingspan":        (66.0, 90.0),
    "hand_size":       (7.5, 11.5),
    "ten_yard_split":  (1.35, 2.10),
    "forty_yard_dash": (4.20, 6.20),
    "shuttle":         (3.80, 5.70),
    "three_cone":      (6.40, 8.80),
    "vertical_jump":   (18.0, 48.0),
    "broad_jump":      (84.0, 147.0),
}


def scout_height_to_inches(value: float | None) -> float | None:
    """6011 -> 6 ft 01 in 1/8 = 73.125. Values already in inches pass through."""
    if value is None:
        return None
    v = float(value)
    if 4000 <= v <= 7999 and v == int(v):
        d = int(v)
        feet, inches, eighths = d // 1000, (d // 10) % 100, d % 10
        if inches >= 12 or eighths >= 8:
            return None
        return feet * 12 + inches + eighths / 8
    return v


def plausible(field: str, value) -> bool:
    if value is None:
        return False
    lo, hi = PLAUSIBLE_RANGES[field]
    try:
        return lo <= float(value) <= hi
    except (TypeError, ValueError):
        return False


def bigboard_row_unshifted(row: dict) -> bool:
    """A bigboard_2026 row's timed columns are aligned only if its forty is plausible."""
    return plausible("forty_yard_dash", row.get("forty_yard_dash"))


def merge_measurables(rows: list[dict]) -> tuple[dict, dict, list[str]]:
    """
    rows: prospect_measurables rows (dicts) for one prospect/season.
    Returns (values, sources, rejected):
      values   field -> accepted value (None when unknown)
      sources  field -> source the accepted value came from
      rejected "source.field=value" for every value refused by the guard
    """
    by_source = {r["source"]: r for r in rows}
    primary = by_source.get(PRIMARY_SOURCE) or {}
    size_src = by_source.get(SIZE_ONLY_SOURCE) or {}
    bigboard_timed_ok = bool(size_src) and bigboard_row_unshifted(size_src)

    values: dict = {}
    sources: dict = {}
    rejected: list[str] = []

    for field in SIZE_FIELDS + TIMED_FIELDS:
        candidates = [(PRIMARY_SOURCE, primary.get(field))]
        if field in SIZE_FIELDS:
            raw = size_src.get(field)
            if field == "height_in":
                raw = scout_height_to_inches(raw)
            candidates.append((SIZE_ONLY_SOURCE, raw))
        elif field in BIGBOARD_TIMED_FALLBACK and bigboard_timed_ok:
            candidates.append((SIZE_ONLY_SOURCE, size_src.get(field)))
        values[field] = None
        for src, val in candidates:
            if val is None:
                continue
            if plausible(field, val):
                values[field] = float(val)
                sources[field] = src
                break
            rejected.append(f"{src}.{field}={val}")

    for field in SCORE_FIELDS:
        val = primary.get(field)
        values[field] = float(val) if val is not None else None
        if val is not None:
            sources[field] = PRIMARY_SOURCE

    return values, sources, rejected


def _fmt(val, suffix: str = "", nd: int = 2) -> str:
    if val is None:
        return "unknown"
    if float(val) == int(val):
        return f"{int(val)}{suffix}"
    return f"{round(float(val), nd)}{suffix}"


def _fmt_height(inches: float | None) -> str:
    if inches is None:
        return "unknown"
    ft = int(inches // 12)
    rem = inches - ft * 12
    whole = int(rem)
    eighths = round((rem - whole) * 8)
    if eighths == 8:
        whole, eighths = whole + 1, 0
    frac = f" {eighths}/8" if eighths else ""
    return f"{ft}'{whole}{frac}\""


def render_measurables_block(values: dict, sources: dict) -> str:
    """Prompt block. Empty string when no field is known."""
    if not any(v is not None for v in values.values()):
        return ""
    used = sorted(set(sources.values()))
    lines = [f"MEASURABLES (validated; sources: {', '.join(used)}; 'unknown' = no plausible value):"]
    lines.append(
        f"  Build: {_fmt_height(values.get('height_in'))} | {_fmt(values.get('weight_lbs'), ' lbs')} "
        f"| Arm: {_fmt(values.get('arm_length'), chr(34))} "
        f"| Wing: {_fmt(values.get('wingspan'), chr(34))} "
        f"| Hand: {_fmt(values.get('hand_size'), chr(34))}"
    )
    lines.append(
        f"  Speed: 40yd={_fmt(values.get('forty_yard_dash'), 's')} "
        f"| 10yd={_fmt(values.get('ten_yard_split'), 's')} "
        f"| Shuttle={_fmt(values.get('shuttle'), 's')} "
        f"| 3-Cone={_fmt(values.get('three_cone'), 's')}"
    )
    lines.append(
        f"  Explosiveness: Vert={_fmt(values.get('vertical_jump'), chr(34))} "
        f"| Broad={_fmt(values.get('broad_jump'), chr(34))}"
    )
    if any(values.get(f) is not None for f in SCORE_FIELDS):
        lines.append(
            f"  Composite scores ({PRIMARY_SOURCE}): ATH={_fmt(values.get('ath_score'))} "
            f"| SPEED={_fmt(values.get('speed_score'))} "
            f"| ACC={_fmt(values.get('acc_score'))} "
            f"| AGI={_fmt(values.get('agi_score'))} "
            f"| SIZE={_fmt(values.get('size_score'))} "
            f"| PROD={_fmt(values.get('prod_score'))}"
        )
    return "\n".join(lines)


def load_measurables(conn, prospect_id: int, season_id: int) -> tuple[str, list[str]]:
    """Returns (prompt block, rejected values) for one prospect."""
    rows = conn.execute(
        """
        SELECT source, height_in, weight_lbs, arm_length, wingspan, hand_size,
               ten_yard_split, forty_yard_dash, shuttle, three_cone,
               vertical_jump, broad_jump,
               ath_score, speed_score, acc_score, agi_score, size_score, prod_score
        FROM prospect_measurables
        WHERE prospect_id = ? AND season_id = ?
        ORDER BY source
        """,
        (prospect_id, season_id),
    ).fetchall()
    values, sources, rejected = merge_measurables([dict(r) for r in rows])
    return render_measurables_block(values, sources), rejected
