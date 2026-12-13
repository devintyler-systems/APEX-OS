"""
tests/test_team_fitevaluator.py — S-4 Coverage Safety deployment rules and
secondary-need credit in draftos.team_fitevaluator.evaluate_team_fit().
"""
from __future__ import annotations

from draftos.team_fitevaluator import (
    S4_LOW_MAN_BONUS,
    S4_SINGLE_HIGH_PENALTY,
    S4_ZONE_BONUS,
    SECONDARY_NEED_BONUS,
    evaluate_team_fit,
)


def _player(archetype="S-4 Coverage Safety", pos="S", fms=("FM-6", "FM-1")):
    return {
        "position_group": pos,
        "matched_archetype": archetype,
        "active_fm_codes": list(fms),
        "capital_range": "R7–UDFA",
        "apex_tier": "DAY3",
        "eval_confidence": "Tier B",
        "divergence_rank_delta": 0,
    }


def _team(coverage="zone", man="medium", premium=(), secondary=(), depth=None):
    return {
        "team_id": "TST",
        "team_name": "Test",
        "primary_defense_family": "4-3_zone",
        "coverage_bias": coverage,
        "man_rate_tolerance": man,
        "premium_needs": list(premium),
        "secondary_needs": list(secondary),
        "depth_chart_pressure": depth or {},
        "draft_capital": {"pick_1": 100},
    }


def test_s4_zone_low_man_gets_both_bonuses_and_suppresses_fm6():
    r = evaluate_team_fit(_player(), _team(coverage="zone", man="low"))
    assert r["deployment_fit"] == 60 + S4_ZONE_BONUS + S4_LOW_MAN_BONUS
    assert "FM-6" in r["fm_suppressed"]
    assert any("Zone coverage family" in w for w in r["why_for"])


def test_s4_high_man_is_penalized_and_activates_fm6():
    r = evaluate_team_fit(_player(), _team(coverage="man", man="high"))
    assert r["deployment_fit"] == 60 - S4_SINGLE_HIGH_PENALTY
    assert "FM-6" in r["fm_activated"]
    assert any("single-high" in w for w in r["why_against"])


def test_s4_zone_with_high_man_does_not_suppress_fm6():
    r = evaluate_team_fit(_player(), _team(coverage="zone", man="high"))
    assert r["deployment_fit"] == 60 + S4_ZONE_BONUS - S4_SINGLE_HIGH_PENALTY
    assert "FM-6" in r["fm_activated"]


def test_s4_rules_do_not_touch_other_safety_archetypes():
    base = evaluate_team_fit(_player(archetype="S-2 Box Enforcer"), _team(coverage="man", man="high"))
    assert base["deployment_fit"] == 60
    assert "FM-6" in base["fm_activated"]


def test_secondary_need_credit_below_premium():
    sec = evaluate_team_fit(_player(archetype="S-2 Box Enforcer"), _team(coverage="man", secondary=["S"]))
    prem = evaluate_team_fit(_player(archetype="S-2 Box Enforcer"), _team(coverage="man", premium=["S"]))
    assert sec["deployment_fit"] == 60 + SECONDARY_NEED_BONUS
    assert prem["deployment_fit"] == 68
    assert any("secondary need" in w for w in sec["why_for"])


def test_premium_need_wins_over_secondary_listing():
    r = evaluate_team_fit(_player(archetype="S-2 Box Enforcer"),
                          _team(coverage="man", premium=["S"], secondary=["S"]))
    assert r["deployment_fit"] == 68


def test_missing_secondary_needs_key_is_backward_compatible():
    team = _team(coverage="man")
    team.pop("secondary_needs")
    r = evaluate_team_fit(_player(archetype="S-2 Box Enforcer"), team)
    assert r["deployment_fit"] == 60


def test_deterministic():
    a = evaluate_team_fit(_player(), _team(coverage="zone", man="low", secondary=["S"]))
    b = evaluate_team_fit(_player(), _team(coverage="zone", man="low", secondary=["S"]))
    assert a == b
