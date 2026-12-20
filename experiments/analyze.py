"""Analyze sampled calls, run Monte Carlo replay, export JSON for the site and RESULTS.md."""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from common import (
    CALLS,
    CANDIDATES,
    DATASET,
    MODEL,
    RESULTS,
    SAMPLES,
    SITE_DATA,
    has_model_result,
    iter_calls,
    load_floor,
    prompt_sha256,
    write_json,
)
from oc import (
    DEFAULT_TEST,
    POLICIES,
    TestSettings,
    acceptance,
    any_accepted_independent,
    any_accepted_shared_floor,
    expected_check_calls,
    full_calls,
    sequential_oc,
)
from replay import replay_policy
from stats import fisher_drop, is_lost, wilson

PROPOSAL_COUNTS = (1, 2, 5, 10, 20, 50)
OC_GRID_SETTINGS = (
    TestSettings(0.9, 0.5, 0.001, 0.05, 24),
    TestSettings(0.95, 0.5, 0.001, 0.05, 24),
    TestSettings(0.95, 0.7, 0.001, 0.05, 40),
    TestSettings(0.97, 0.7, 0.001, 0.05, 40),
    TestSettings(0.98, 0.8, 0.001, 0.05, 60),
    TestSettings(0.97, 0.8, 0.001, 0.05, 60),
    TestSettings(0.9, 0.5, 0.01, 0.2, 8),
    TestSettings(0.9, 0.5, 0.001, 0.05, 1),
    TestSettings(0.8, 0.3, 0.05, 0.1, 12),
)
OC_GRID_P = (
    0.0,
    0.05,
    0.1,
    0.2,
    0.3,
    0.4,
    0.5,
    0.6,
    0.65,
    0.7,
    0.8,
    0.85,
    0.9,
    0.95,
    0.97,
    0.99,
    1.0,
    1 / 3,
    0.777,
)


def load_outcomes(
    rows: list[dict[str, Any]],
    model: str = MODEL,
    samples: int = SAMPLES,
    calls_path: Path = CALLS,
) -> tuple[dict[str, dict[str, list[int]]], dict[str, Any]]:
    """Collect binary outcomes per (candidate, row_id) for the active prompt SHAs and model."""
    expected_sha = {name: prompt_sha256(name) for name, _, _ in CANDIDATES}
    row_ids = {row["id"] for row in rows}
    latest: dict[tuple[str, str, int], dict[str, Any]] = {}
    cost_usd = 0.0
    total_valid = 0
    parse_failures = 0
    errors = 0

    for rec in iter_calls(calls_path):
        if rec.get("model") != model:
            continue
        cand = rec.get("candidate")
        if cand not in expected_sha or rec.get("prompt_sha256") != expected_sha[cand]:
            continue
        if rec.get("row_id") not in row_ids:
            continue
        sample_idx = rec.get("sample")
        if not isinstance(sample_idx, int) or not (0 <= sample_idx < samples):
            continue
        cost_usd += float(rec.get("cost_usd") or 0.0)
        if not has_model_result(rec):
            errors += 1
            continue
        key = (cand, rec["row_id"], sample_idx)
        prev = latest.get(key)
        if prev is None or rec.get("attempt", 0) >= prev.get("attempt", 0):
            latest[key] = rec

    outcomes: dict[str, dict[str, list[int]]] = {
        name: {row["id"]: [] for row in rows} for name, _, _ in CANDIDATES
    }
    missing = 0
    for name, _, _ in CANDIDATES:
        for row in rows:
            for sample_idx in range(samples):
                rec = latest.get((name, row["id"], sample_idx))
                if rec is None:
                    missing += 1
                    continue
                total_valid += 1
                if not rec.get("parse_ok", True):
                    parse_failures += 1
                outcomes[name][row["id"]].append(1 if rec.get("passed") else 0)

    meta = {
        "calls_total": total_valid,
        "missing": missing,
        "errors": errors,
        "parse_failures": parse_failures,
        "cost_usd": round(cost_usd, 4),
    }
    return outcomes, meta


def build_oc_reference() -> dict[str, Any]:
    """Export exact sequential operating characteristic reference values for site tests."""
    grid = []
    for settings in OC_GRID_SETTINGS:
        for p in OC_GRID_P:
            point = sequential_oc(p, settings)
            grid.append(
                {
                    **settings.as_dict(),
                    "p": p,
                    "p_hold": point.p_hold,
                    "p_lost": point.p_lost,
                    "expected_calls": point.expected_calls,
                }
            )
    return {"source": "experiments/analyze.py", "grid": grid}


def analyze(trials: int = 2000, model: str = MODEL, samples: int = SAMPLES) -> dict[str, Any]:
    """Run full statistical analysis and Monte Carlo replay, returning the results payload."""
    floor_doc = load_floor()
    rows = floor_doc["rows"]
    outcomes, meta = load_outcomes(rows, model=model, samples=samples)
    if meta["missing"] > 0:
        raise RuntimeError(
            f"missing {meta['missing']} calls for model={model}, samples={samples}; finish sampling first"
        )

    seed_counts = {
        row["id"]: (sum(outcomes["seed"][row["id"]]), len(outcomes["seed"][row["id"]]))
        for row in rows
    }
    seed_rates = [seed_counts[row["id"]][0] / seed_counts[row["id"]][1] for row in rows]

    candidate_entries = []
    rates_by_candidate: dict[str, list[float]] = {}
    for name, label_text, desc in CANDIDATES:
        cases = []
        cand_rates = []
        lost_cases = 0
        lost_always_fail = 0
        lost_partial = 0
        for row in rows:
            rid = row["id"]
            draws = outcomes[name][rid]
            passes = sum(draws)
            calls = len(draws)
            rate = passes / calls
            cand_rates.append(rate)
            lo, hi = wilson(passes, calls)
            s_passes, s_calls = seed_counts[rid]
            s_rate = s_passes / s_calls
            p_val = 1.0 if name == "seed" else fisher_drop(s_passes, s_calls, passes, calls)
            lost_flag = False if name == "seed" else is_lost(s_rate, rate, p_val)
            if lost_flag:
                lost_cases += 1
                if passes == 0:
                    lost_always_fail += 1
                else:
                    lost_partial += 1
            cases.append(
                {
                    "row_id": rid,
                    "check": row["check"],
                    "category": row["category"],
                    "severity": row["severity"],
                    "text": row["text"],
                    "passes": passes,
                    "calls": calls,
                    "rate": round(rate, 4),
                    "ci": [round(lo, 4), round(hi, 4)],
                    "seed_rate": round(s_rate, 4),
                    "lost": lost_flag,
                    "fisher_p": round(p_val, 6),
                }
            )
        rates_by_candidate[name] = cand_rates
        candidate_entries.append(
            {
                "name": name,
                "label": label_text,
                "description": desc,
                "cases": cases,
                "summary": {
                    "cases": len(cases),
                    "lost_cases": lost_cases,
                    "lost_always_fail": lost_always_fail,
                    "lost_partial": lost_partial,
                    "mean_rate": round(sum(cand_rates) / len(cand_rates), 4),
                    "stable_ge_09": sum(r >= 0.9 for r in cand_rates),
                    "always_pass": sum(r == 1.0 for r in cand_rates),
                },
            }
        )

    acceptance_rows = []
    for cand_idx, (name, _, _) in enumerate(CANDIDATES):
        cand_rates = rates_by_candidate[name]
        for pol_idx, policy in enumerate(POLICIES):
            exact_acc = acceptance(policy, seed_rates, cand_rates)
            exact_check_floor = expected_check_calls(policy, seed_rates, cand_rates)
            exact_full_floor = full_calls(policy, cand_rates)
            rep = replay_policy(
                policy.id,
                rows,
                outcomes,
                name,
                trials=trials,
                seed=20261220 + cand_idx * 100 + pol_idx,
            )
            acceptance_rows.append(
                {
                    "candidate": name,
                    "policy": policy.id,
                    "exact": round(exact_acc, 6),
                    "replay": round(rep.acceptance_rate, 6),
                    "replay_trials": rep.trials,
                    "calls_per_case": round(exact_full_floor / len(rows), 3),
                    "calls_per_floor": round(exact_check_floor, 2),
                    "replay_calls_per_floor": round(rep.mean_check_calls, 2),
                    "full_calls_per_floor": round(exact_full_floor, 2),
                }
            )

    def proposals_for(cand_name: str) -> dict[str, Any]:
        cand_rates = rates_by_candidate[cand_name]
        by_policy = {}
        shared_by_policy = {}
        for policy in POLICIES:
            acc = acceptance(policy, seed_rates, cand_rates)
            by_policy[policy.id] = [
                round(v, 6) for v in any_accepted_independent(acc, PROPOSAL_COUNTS)
            ]
            shared_by_policy[policy.id] = [
                round(v, 6)
                for v in any_accepted_shared_floor(policy, seed_rates, cand_rates, PROPOSAL_COUNTS)
            ]
        return {
            "candidate": cand_name,
            "m": list(PROPOSAL_COUNTS),
            "by_policy": by_policy,
            "shared_floor_by_policy": shared_by_policy,
        }

    check_counts = Counter(row["check"] for row in rows)
    return {
        "placeholder": False,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "model": model,
        "dataset": DATASET,
        "samples_per_case": samples,
        "calls_total": meta["calls_total"],
        "parse_failures": meta["parse_failures"],
        "cost_usd": meta["cost_usd"],
        "floor": {"rows": len(rows), "cases": dict(check_counts)},
        "test_defaults": DEFAULT_TEST.as_dict(),
        "candidates": candidate_entries,
        "policies": [
            {"id": p.id, "label": p.label, "note": p.note} for p in POLICIES
        ],
        "acceptance": acceptance_rows,
        "proposals": proposals_for("narrow"),
        "proposals_by_candidate": {
            "narrow": proposals_for("narrow"),
            "broad": proposals_for("broad"),
        },
    }


def render_markdown(results: dict[str, Any]) -> str:
    """Format a plain-language summary table of the experiment results."""
    lines = [
        "# Experiment results",
        "",
        f"Model `{results['model']}`, {results['samples_per_case']} calls per case across "
        f"{results['floor']['rows']} floor rows ({results['calls_total']} total calls, "
        f"{results['parse_failures']} parse failures).",
        "",
        "## Per candidate summary",
        "",
        "| Candidate | Mean pass rate | Rows >= 0.9 | Lost cases | Partial losses | Always fail |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for cand in results["candidates"]:
        s = cand["summary"]
        lines.append(
            f"| {cand['label']} (`{cand['name']}`) | {s['mean_rate']:.3f} | {s['stable_ge_09']} | "
            f"{s['lost_cases']} | {s['lost_partial']} | {s['lost_always_fail']} |"
        )
    lines.extend(
        [
            "",
            "## Floor acceptance (exact vs 2,000 trial replay) and expected check calls",
            "",
            "| Candidate | Policy | Exact accept | Replay accept | Diff | Check calls (exact / replay) | Calls per case |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    by_pair = {(r["candidate"], r["policy"]): r for r in results["acceptance"]}
    for cand in results["candidates"]:
        for pol in results["policies"]:
            r = by_pair[(cand["name"], pol["id"])]
            diff = r["replay"] - r["exact"]
            lines.append(
                f"| {cand['name']} | {pol['label']} | {r['exact']:.3f} | {r['replay']:.3f} | "
                f"{diff:+.3f} | {r['calls_per_floor']:.1f} / {r['replay_calls_per_floor']:.1f} | "
                f"{r['calls_per_case']:.2f} |"
            )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze sampled calls and write results JSON.")
    parser.add_argument("--trials", type=int, default=2000)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--samples", type=int, default=SAMPLES)
    args = parser.parse_args()

    results = analyze(trials=args.trials, model=args.model, samples=args.samples)
    oc_ref = build_oc_reference()

    write_json(RESULTS / "results.json", results)
    write_json(RESULTS / "oc_reference.json", oc_ref)
    write_json(SITE_DATA / "results.json", results)
    write_json(SITE_DATA / "oc_reference.json", oc_ref)
    (SITE_DATA / "results.js").write_text(
        "window.__GEPA_RESULTS__ = " + json.dumps(results, ensure_ascii=False) + ";\n",
        encoding="utf-8",
        newline="\n",
    )
    (RESULTS / "RESULTS.md").write_text(render_markdown(results), encoding="utf-8", newline="\n")
    print(f"wrote results.json, oc_reference.json and RESULTS.md ({results['calls_total']} calls)")


if __name__ == "__main__":
    main()
