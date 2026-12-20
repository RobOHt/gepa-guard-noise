"""Monte Carlo replay of the four floor policies through the real gepa-guard classes."""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from gepa_guard import FloorConfig, ProtectedFloor, SequentialEvaluator, SequentialTest

from common import PROTECTED


class ReplayEvaluator:
    """Answers each call by sampling with replacement from recorded binary outcomes."""

    def __init__(
        self,
        outcomes: Mapping[str, Mapping[str, Sequence[int]]],
        rng: random.Random,
    ) -> None:
        self.outcomes = outcomes
        self.rng = rng
        self.calls = 0

    def __call__(
        self, rows: Sequence[Any], candidate: Mapping[str, str], /
    ) -> list[dict[str, float | None]]:
        name = candidate["name"]
        by_row = self.outcomes[name]
        self.calls += len(rows)
        results: list[dict[str, float | None]] = []
        for row in rows:
            draw = float(self.rng.choice(by_row[row["id"]]))
            results.append({row["check"]: draw})
        return results


class RerunFailuresEvaluator:
    """Reruns a failing call up to 2 more times and passes if any call passes."""

    def __init__(self, inner: ReplayEvaluator, max_tries: int = 3) -> None:
        self.inner = inner
        self.max_tries = max_tries

    def __call__(
        self, rows: Sequence[Any], candidate: Mapping[str, str], /
    ) -> list[dict[str, float | None]]:
        out: list[dict[str, float | None]] = []
        for row in rows:
            check = row["check"]
            score = 0.0
            for _ in range(self.max_tries):
                score = float(self.inner([row], candidate)[0][check] or 0.0)
                if score == 1.0:
                    break
            out.append({check: score})
        return out


class MajorityEvaluator:
    """Scores each row 3 times and passes when at least 2 calls pass."""

    def __init__(self, inner: ReplayEvaluator, draws: int = 3) -> None:
        self.inner = inner
        self.draws = draws

    def __call__(
        self, rows: Sequence[Any], candidate: Mapping[str, str], /
    ) -> list[dict[str, float | None]]:
        out: list[dict[str, float | None]] = []
        needed = (self.draws // 2) + 1
        for row in rows:
            check = row["check"]
            passes = sum(
                int((self.inner([row], candidate)[0][check] or 0.0) == 1.0)
                for _ in range(self.draws)
            )
            out.append({check: 1.0 if passes >= needed else 0.0})
        return out


@dataclass(frozen=True)
class ReplaySummary:
    """Replay results for one candidate under one policy."""

    trials: int
    accepted: int
    acceptance_rate: float
    mean_check_calls: float
    mean_total_calls: float


def _wrap_policy(policy_id: str, inner: ReplayEvaluator) -> Any:
    if policy_id == "one_call":
        return inner
    if policy_id == "rerun":
        return RerunFailuresEvaluator(inner, max_tries=3)
    if policy_id == "majority3":
        return MajorityEvaluator(inner, draws=3)
    if policy_id == "sequential":
        return SequentialEvaluator(inner, PROTECTED, test=SequentialTest())
    raise ValueError(f"unknown policy {policy_id}")


def replay_policy(
    policy_id: str,
    rows: Sequence[Mapping[str, Any]],
    outcomes: Mapping[str, Mapping[str, Sequence[int]]],
    candidate_name: str,
    trials: int = 2000,
    seed: int = 20261220,
) -> ReplaySummary:
    """Run Monte Carlo replay of one candidate under one policy with a fresh floor per trial."""
    rng = random.Random(seed)
    seed_cand = {"name": "seed"}
    target_cand = {"name": candidate_name}
    accepted = 0
    check_calls_total = 0
    all_calls_total = 0

    for _ in range(trials):
        inner = ReplayEvaluator(outcomes, rng)
        evaluator = _wrap_policy(policy_id, inner)
        floor = ProtectedFloor(
            evaluator,
            rows,
            PROTECTED,
            config=FloorConfig(batch_size=1, cache_size=0),
        )
        floor.measure(seed_cand)
        before_check = inner.calls
        regressions = floor.regressions(target_cand)
        check_calls_total += inner.calls - before_check
        all_calls_total += inner.calls
        if not regressions:
            accepted += 1

    return ReplaySummary(
        trials=trials,
        accepted=accepted,
        acceptance_rate=accepted / trials,
        mean_check_calls=check_calls_total / trials,
        mean_total_calls=all_calls_total / trials,
    )
