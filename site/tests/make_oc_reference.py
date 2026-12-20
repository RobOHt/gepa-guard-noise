"""Write oc_reference.local.json, the exact values the site's node tests check.

The sequential test below is a port of research/build/oc3.py with P(lost)
added. The floor scenarios use the policy formulas of SPEC 4.2. Run from the
repository root with

    python site/tests/make_oc_reference.py

The node test prefers site/data/oc_reference.json from the experiment when it
exists and falls back to this file for the per case grid.
"""

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def oc(p, hold, lost, alpha, beta, mc):
    """Return P(holds), P(lost) and E[calls] of the truncated test at pass rate p."""
    a = math.log(beta / (1 - alpha))
    b = math.log((1 - beta) / alpha)
    sp = math.log(lost / hold)
    sf = math.log((1 - lost) / (1 - hold))
    st = {(0, 0): 1.0}
    ph = 0.0
    pl = 0.0
    ec = 0.0
    for _ in range(mc):
        nx = {}
        for (s, f), pr in st.items():
            ec += pr
            for ds, df, q in ((1, 0, p), (0, 1, 1 - p)):
                if q == 0:
                    continue
                s2, f2 = s + ds, f + df
                llr = s2 * sp + f2 * sf
                w = pr * q
                if llr <= a:
                    ph += w
                elif llr >= b:
                    pl += w
                elif s2 + f2 >= mc:
                    if llr < 0:
                        ph += w
                    else:
                        pl += w
                else:
                    nx[(s2, f2)] = nx.get((s2, f2), 0) + w
        st = nx
    return ph, pl, ec


SETTINGS = [
    # hold, lost, false_veto, missed_loss, max_calls. The first row is the default.
    (0.9, 0.5, 0.001, 0.05, 24),
    (0.95, 0.5, 0.001, 0.05, 24),
    (0.95, 0.7, 0.001, 0.05, 40),
    (0.97, 0.7, 0.001, 0.05, 40),
    (0.98, 0.8, 0.001, 0.05, 60),
    (0.97, 0.8, 0.001, 0.05, 60),
    (0.9, 0.5, 0.01, 0.2, 8),
    (0.9, 0.5, 0.001, 0.05, 1),
    (0.8, 0.3, 0.05, 0.1, 12),
]

P_GRID = [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.65, 0.7, 0.8, 0.85, 0.9, 0.95, 0.97, 0.99, 1.0, 1 / 3, 0.777]


def hold_probability(policy, p, test):
    if policy == "one_call":
        return p
    if policy == "rerun":
        return 1 - (1 - p) ** 3
    if policy == "majority3":
        return p**3 + 3 * p * p * (1 - p)
    return oc(p, *test)[0]


def floor_accept(policy, seed_rates, cand_rates, test):
    prob = 1.0
    for s, c in zip(seed_rates, cand_rates, strict=True):
        hs = hold_probability(policy, s, test)
        prob *= (1 - hs) + hs * hold_probability(policy, c, test)
    return prob


FLOOR_CASES = [
    # n, p, k, q
    (41, 0.97, 0, 0.3),
    (41, 0.97, 2, 0.3),
    (81, 0.97, 2, 0.6),
    (81, 1.0, 2, 0.6),
    (81, 0.99, 1, 0.5),
    (60, 0.95, 5, 0.7),
    (10, 0.8, 3, 0.0),
]


def main():
    grid = []
    for hold, lost, alpha, beta, mc in SETTINGS:
        for p in P_GRID:
            ph, pl, ec = oc(p, hold, lost, alpha, beta, mc)
            grid.append(
                {
                    "hold": hold,
                    "lost": lost,
                    "false_veto": alpha,
                    "missed_loss": beta,
                    "max_calls": mc,
                    "p": p,
                    "p_hold": ph,
                    "p_lost": pl,
                    "expected_calls": ec,
                }
            )
    floor = []
    for test in (SETTINGS[0], SETTINGS[2]):
        for n, p, k, q in FLOOR_CASES:
            for policy in ("one_call", "rerun", "majority3", "sequential"):
                seed = [p] * n
                same = [p] * n
                regressed = [q] * k + [p] * (n - k)
                floor.append(
                    {
                        "policy": policy,
                        "test": dict(zip(("hold", "lost", "false_veto", "missed_loss", "max_calls"), test, strict=True)),
                        "n": n,
                        "p": p,
                        "k": k,
                        "q": q,
                        "accept_unchanged": floor_accept(policy, seed, same, test),
                        "accept_regressed": floor_accept(policy, seed, regressed, test),
                    }
                )
    out = {"source": "site/tests/make_oc_reference.py, a port of research/build/oc3.py", "grid": grid, "floor": floor}
    path = HERE / "oc_reference.local.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(grid)} grid rows and {len(floor)} floor rows to {path}")


if __name__ == "__main__":
    main()
