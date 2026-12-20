"""Unit tests for the experiment math, statistics and Monte Carlo replay."""

import random

import pytest
from gepa_guard import SequentialTest

from oc import DEFAULT_TEST, POLICY_BY_ID, acceptance, expected_check_calls, sequential_oc
from replay import replay_policy
from stats import fisher_drop, is_lost, wilson


def test_sequential_oc_matches_library_decide() -> None:
    """The analysis DP matches SequentialTest.decide reference values."""
    assert round(sequential_oc(0.0, DEFAULT_TEST).p_hold, 3) == 0.000
    assert round(sequential_oc(0.4, DEFAULT_TEST).p_hold, 3) == 0.007
    assert round(sequential_oc(0.6, DEFAULT_TEST).p_hold, 3) == 0.161
    assert round(sequential_oc(0.8, DEFAULT_TEST).p_hold, 3) == 0.845
    assert round(sequential_oc(0.9, DEFAULT_TEST).p_hold, 3) == 0.994
    assert round(sequential_oc(0.97, DEFAULT_TEST).p_hold, 3) == 1.000
    assert round(sequential_oc(1.0, DEFAULT_TEST).expected_calls, 1) == 6.0
    assert round(sequential_oc(0.97, DEFAULT_TEST).expected_calls, 1) == 6.6
    lib_test = SequentialTest()
    for passes in range(25):
        for fails in range(25 - passes):
            assert DEFAULT_TEST.decide(passes, fails) is lib_test.decide(passes, fails)


def test_wilson_and_fisher_drop() -> None:
    lo, hi = wilson(20, 20)
    assert 0.83 < lo < 0.85
    assert hi == 1.0
    assert fisher_drop(20, 20, 20, 20) == 1.0
    p_drop = fisher_drop(20, 20, 10, 20)
    assert p_drop < 0.001
    assert is_lost(1.0, 0.5, p_drop)
    assert not is_lost(0.5, 0.5, 1.0)


@pytest.mark.parametrize("policy_id", ["one_call", "rerun", "majority3", "sequential"])
def test_replay_matches_exact_acceptance_and_calls(policy_id: str) -> None:
    rows = [{"id": f"r{i}", "check": "emergency" if i < 2 else "block"} for i in range(4)]
    seed_rates = [1.0, 0.95, 1.0, 0.95]
    cand_rates = [1.0, 0.5, 1.0, 0.95]
    outcomes = {
        "seed": {rows[i]["id"]: [1] * int(seed_rates[i] * 20) + [0] * (20 - int(seed_rates[i] * 20)) for i in range(4)},
        "cand": {rows[i]["id"]: [1] * int(cand_rates[i] * 20) + [0] * (20 - int(cand_rates[i] * 20)) for i in range(4)},
    }
    pol = POLICY_BY_ID[policy_id]
    exact_acc = acceptance(pol, seed_rates, cand_rates)
    exact_calls = expected_check_calls(pol, seed_rates, cand_rates)
    rep = replay_policy(policy_id, rows, outcomes, "cand", trials=1500, seed=42)
    assert abs(rep.acceptance_rate - exact_acc) < 0.04
    assert abs(rep.mean_check_calls - exact_calls) < 1.2
