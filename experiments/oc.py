"""Exact acceptance math for the four policies.

The sequential test is Wald's sequential probability ratio test between a check that holds
(pass rate `hold`) and a check that is lost (pass rate `lost`), truncated at `max_calls`.
`sequential_oc` computes its exact operating characteristic by dynamic programming over the
states (passes, fails). Nothing here imports gepa-guard, so the analysis can check the
library against an independent implementation.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from math import comb


@dataclass(frozen=True)
class TestSettings:
    """Settings of the sequential test. The defaults match `SequentialTest`."""

    __test__ = False  # not a pytest test class

    hold: float = 0.9
    lost: float = 0.5
    false_veto: float = 0.001
    missed_loss: float = 0.05
    max_calls: int = 24

    def __post_init__(self) -> None:
        """Validate the settings as `SequentialTest` does."""
        if not 0 < self.lost < self.hold < 1:
            raise ValueError("need 0 < lost < hold < 1")
        if not 0 < self.false_veto < 1 or not 0 < self.missed_loss < 1:
            raise ValueError("false_veto and missed_loss must be in (0, 1)")
        if self.false_veto + self.missed_loss >= 1:
            raise ValueError("false_veto + missed_loss must be below 1")
        if self.max_calls < 1:
            raise ValueError("max_calls must be at least 1")

    def as_dict(self) -> dict[str, float | int]:
        """Return the settings as a plain dictionary."""
        return {
            "hold": self.hold,
            "lost": self.lost,
            "false_veto": self.false_veto,
            "missed_loss": self.missed_loss,
            "max_calls": self.max_calls,
        }

    def llr(self, passes: int, fails: int) -> float:
        """Return the log likelihood ratio of lost against holds. Positive favours lost."""
        return passes * math.log(self.lost / self.hold) + fails * math.log((1 - self.lost) / (1 - self.hold))

    @property
    def lower(self) -> float:
        """Return the boundary at or below which the check holds."""
        return math.log(self.missed_loss / (1 - self.false_veto))

    @property
    def upper(self) -> float:
        """Return the boundary at or above which the check is lost."""
        return math.log((1 - self.missed_loss) / self.false_veto)

    def decide(self, passes: int, fails: int) -> bool | None:
        """Return True (holds), False (lost) or None (call again)."""
        llr = self.llr(passes, fails)
        if llr <= self.lower:
            return True
        if llr >= self.upper:
            return False
        if passes + fails >= self.max_calls:
            return llr < 0
        return None


DEFAULT_TEST = TestSettings()


@dataclass(frozen=True)
class OperatingPoint:
    """Exact behaviour of the sequential test on one check with true pass rate p."""

    p_hold: float
    p_lost: float
    expected_calls: float


def sequential_oc(p: float, settings: TestSettings = DEFAULT_TEST) -> OperatingPoint:
    """Return P(holds), P(lost) and E[calls] of the sequential test at true pass rate p.

    Dynamic programming over the states (passes, fails) from (0, 0). Each call passes with
    probability p. A state that the rule decides stops. Every state reached before a decision
    costs one more call.
    """
    if not 0 <= p <= 1:
        raise ValueError("p must be in [0, 1]")
    states = {(0, 0): 1.0}
    hold = lost = calls = 0.0
    while states:
        following: dict[tuple[int, int], float] = {}
        for (passes, fails), mass in states.items():
            calls += mass
            for step, chance in (((1, 0), p), ((0, 1), 1 - p)):
                if chance == 0:
                    continue
                state = (passes + step[0], fails + step[1])
                weight = mass * chance
                decided = settings.decide(*state)
                if decided is True:
                    hold += weight
                elif decided is False:
                    lost += weight
                else:
                    following[state] = following.get(state, 0.0) + weight
        states = following
    return OperatingPoint(hold, lost, calls)


@cache
def _sequential_cached(p: float, settings: TestSettings) -> OperatingPoint:
    """Return `sequential_oc`, cached by rate and settings."""
    return sequential_oc(p, settings)


@dataclass(frozen=True)
class Policy:
    """How a floor decides one case from repeated calls of a check."""

    id: str
    label: str
    note: str
    p_hold: Callable[[float], float]
    expected_calls: Callable[[float], float]


POLICIES = (
    Policy("one_call", "One call per case", "What the floor does today", lambda p: p, lambda p: 1.0),
    Policy(
        "rerun",
        "Rerun failures",
        "Up to 2 more calls when a call fails, pass if any call passes",
        lambda p: 1 - (1 - p) ** 3,
        lambda p: 1 + (1 - p) + (1 - p) ** 2,
    ),
    Policy(
        "majority3",
        "Majority of 3",
        "Three calls, pass if two pass",
        lambda p: p**3 + 3 * p**2 * (1 - p),
        lambda p: 3.0,
    ),
    Policy(
        "sequential",
        "Sequential test",
        "SequentialTest with the defaults",
        lambda p: _sequential_cached(p, DEFAULT_TEST).p_hold,
        lambda p: _sequential_cached(p, DEFAULT_TEST).expected_calls,
    ),
)
POLICY_BY_ID = {policy.id: policy for policy in POLICIES}


def case_factors(policy: Policy, seed_rates: Sequence[float], cand_rates: Sequence[float]) -> list[float]:
    """Return, per case, the chance that the case does not veto the candidate.

    A case vetoes when the floor protects it (the seed is called held) and the candidate is
    called lost. The chance it does not is (1 - h(seed)) + h(seed) * h(candidate).
    """
    factors = []
    for seed, cand in zip(seed_rates, cand_rates, strict=True):
        h_seed = policy.p_hold(seed)
        factors.append((1 - h_seed) + h_seed * policy.p_hold(cand))
    return factors


def acceptance(policy: Policy, seed_rates: Sequence[float], cand_rates: Sequence[float]) -> float:
    """Return the exact chance that the floor accepts the candidate."""
    return math.prod(case_factors(policy, seed_rates, cand_rates))


def expected_check_calls(policy: Policy, seed_rates: Sequence[float], cand_rates: Sequence[float]) -> float:
    """Return the expected calls to check a candidate on a fresh floor, with early stop.

    The floor checks protected rows in floor order and stops after the first row with a
    regression. Row i is reached when no earlier row vetoed, is checked when the seed was
    called held there, and then costs the policy's expected calls at the candidate's rate.
    """
    total, reach = 0.0, 1.0
    factors = case_factors(policy, seed_rates, cand_rates)
    for seed, cand, factor in zip(seed_rates, cand_rates, factors, strict=True):
        total += reach * policy.p_hold(seed) * policy.expected_calls(cand)
        reach *= factor
    return total


def full_calls(policy: Policy, rates: Sequence[float]) -> float:
    """Return the expected calls to decide every case once at the given rates."""
    return sum(policy.expected_calls(rate) for rate in rates)


def any_accepted_independent(accept: float, proposals: Sequence[int]) -> list[float]:
    """Return the chance that at least one of M independent proposals is accepted."""
    return [1 - (1 - accept) ** m for m in proposals]


def any_accepted_shared_floor(
    policy: Policy, seed_rates: Sequence[float], cand_rates: Sequence[float], proposals: Sequence[int]
) -> list[float]:
    """Return the chance that at least one of M proposals passes one floor measured once.

    The protected set is drawn once from the seed. Given it, each proposal is accepted
    independently. Uses exact rational arithmetic for the inclusion and exclusion sum
    1 - sum_k C(M, k) (-1)^k prod_i [(1 - h(s_i)) + h(s_i) h(c_i)^k].
    """
    h_seed = [Fraction(policy.p_hold(rate)) for rate in seed_rates]
    h_cand = [Fraction(policy.p_hold(rate)) for rate in cand_rates]
    top = max(proposals)
    moments = []
    for k in range(top + 1):
        moments.append(math.prod((1 - hs) + hs * hc**k for hs, hc in zip(h_seed, h_cand, strict=True)))
    out = []
    for m in proposals:
        none = sum(comb(m, k) * (-1) ** k * moments[k] for k in range(m + 1))
        out.append(float(1 - none))
    return out
