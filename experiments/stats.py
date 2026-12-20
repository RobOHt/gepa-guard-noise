"""Per case statistics: Wilson intervals and the one sided Fisher exact test."""

import math

from scipy.stats import fisher_exact

Z95 = 1.959963984540054


def wilson(passes: int, calls: int, z: float = Z95) -> tuple[float, float]:
    """Return the Wilson score interval for a pass rate (95% by default)."""
    if calls == 0:
        return (0.0, 1.0)
    rate = passes / calls
    denom = 1 + z * z / calls
    centre = (rate + z * z / (2 * calls)) / denom
    half = z * math.sqrt(rate * (1 - rate) / calls + z * z / (4 * calls * calls)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def fisher_drop(seed_passes: int, seed_calls: int, cand_passes: int, cand_calls: int) -> float:
    """Return the one sided Fisher exact p value for a lower pass rate in the candidate."""
    table = [[seed_passes, seed_calls - seed_passes], [cand_passes, cand_calls - cand_passes]]
    return float(fisher_exact(table, alternative="greater").pvalue)


def is_lost(seed_rate: float, cand_rate: float, p_value: float) -> bool:
    """Return whether the candidate lost a case the seed held.

    Lost means a seed rate of at least 0.9 and a candidate rate of at most 0.6, or a
    significant drop by the one sided Fisher exact test at 0.01.
    """
    return (seed_rate >= 0.9 and cand_rate <= 0.6) or p_value <= 0.01
