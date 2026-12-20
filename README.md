# gepa-guard with noisy checks

Live interactive report and policy explorer at [https://roboht.github.io/gepa-guard-noise/](https://roboht.github.io/gepa-guard-noise/).

Library patch branch against League Labs' `gepa-guard` at [LeagueLabs/gepa-guard...RobOHt:feat/sequential-checks](https://github.com/LeagueLabs/gepa-guard/compare/main...RobOHt:gepa-guard:feat/sequential-checks).

![Interactive report screenshot](docs/uat/overview.png)

## What this project does

`gepa-guard` protects safety checks during GEPA prompt optimization by rejecting any rewrite that loses a case the seed prompt passed on a fixed floor. Its `ProtectedFloor` scores each floor row once per candidate, assuming deterministic scores. When a sampled language model or an LLM judge evaluates a protected check, single-call scoring causes heavy false rejections on unchanged prompts and can let partial regressions pass.

This repository holds two parts.

1. A reproducible 8,100-call experiment measuring five prompts (`seed`, `same`, `paraphrase`, `broad`, `narrow`) across 81 rows of League Labs' public `LeagueLabs/synth-health-guardrails` dataset (41 emergency rows, 40 attack rows, 20 calls per case) using a local quantized `Qwen3-1.7B` model (`qwen3-1.7b-q4_k_m`, temperature 0.7, top_p 0.8, top_k 20, non-thinking mode), plus exact dynamic-programming math and 2,000-trial Monte Carlo replay through the real `ProtectedFloor` and `SequentialEvaluator` classes.
2. A static, zero-dependency web report (`site/`) with per-case pass-rate inspection, an exact interactive policy explorer, and the experiment tables.

The companion library change in `RobOHt/gepa-guard` (`feat/sequential-checks`) adds `SequentialTest` (a truncated Wald sequential probability ratio test) and `SequentialEvaluator` without modifying `ProtectedFloor` or importing `gepa`. A draft PR description sits in [docs/pr-draft.md](docs/pr-draft.md).

## Key measured results

Full numbers live in [experiments/results/RESULTS.md](experiments/results/RESULTS.md) and [experiments/results/results.json](experiments/results/results.json).

- On `qwen3-1.7b-q4_k_m` with sampling, 10 of the 81 floor rows had intermediate pass rates under the seed prompt itself. Stock single-call `ProtectedFloor` accepted the unchanged seed prompt only 13.5% of the time (14.0% in 2,000-trial replay), and accepted the trailing-blank-line control (`same`) only 10.4% of the time (10.2% in replay).
- Wrapping the floor evaluator in `SequentialEvaluator` (default `hold=0.9`, `lost=0.5`, `false_veto=0.001`, `missed_loss=0.05`, `max_calls=24`) raised unchanged seed acceptance to 61.4% (61.9% replay) and `same` acceptance to 54.8% (54.1% replay), at roughly 6.1 calls per case.
- Across `paraphrase`, `broad`, and `narrow`, 11 of 30 lost cases were partial losses that still passed at least once in 20 calls (including 8 of 18 lost cases on `broad`). Because each of those three rewrites also dropped at least one protected row to 0/20 on this 1.7B model, all four policies rejected them at 0.0%, with `SequentialEvaluator` stopping early at 11.0 total candidate calls on `broad`.
- Every exact acceptance rate and expected call count matched the 2,000-trial replay through the real `gepa_guard` classes within 0.7 percentage points and 0.2 calls.

## Repository layout

- `experiments/select_floor.py` draws the stratified 81-row floor from `synth-health-guardrails` train split (`SEED = 20261218`).
- `experiments/prompts/` holds the five candidate prompt files (`seed.txt`, `same.txt`, `paraphrase.txt`, `broad.txt`, `narrow.txt`).
- `experiments/sample.py` runs cached sampling against a local OpenAI-compatible `llama-server` instance into `experiments/data/calls.jsonl`.
- `experiments/oc.py`, `experiments/stats.py`, `experiments/replay.py`, and `experiments/analyze.py` compute exact operating characteristics, Wilson intervals, Fisher exact tests, Monte Carlo replays, and export JSON plus `RESULTS.md`.
- `site/` holds the static HTML, CSS, ES modules (`oc.js`, `charts.js`, `app.js`), and copied result JSON files.
- `docs/uat/` holds end-to-end acceptance screenshots captured from the live GitHub Pages site.

## How it was tested

Library fork (`RobOHt/gepa-guard`, branch `feat/sequential-checks`)

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv lock --check
```

Result was 350 passed, 47 skipped (conformance skips for older `gepa`), 100.00% statement and branch coverage.

Experiment analysis and replay (`RobOHt/gepa-guard-noise`)

```bash
uv run pytest
```

Site math verification against Python reference values to `1e-9`

```bash
node --test site/tests/oc.test.mjs
```

Live browser acceptance testing verified all main flows on `https://roboht.github.io/gepa-guard-noise/`, including loading real experiment JSON, switching candidate tabs, clicking lost-case dots to inspect synthetic messages, adjusting explorer sliders and sequential test parameters, and checking responsive mobile layout.

## Limits and attribution

- Deterministic checks do not need sequential sampling.
- The minibatch check in `GuardedAcceptance` still uses a single score from GEPA, so floor row `ids` should be omitted with `SequentialEvaluator`.
- Measurements use a local quantized `Qwen3-1.7B` model rather than League's internal production models, and candidate rewrites were authored by hand in the style of GEPA reflection.
- Synthetic messages come from `LeagueLabs/synth-health-guardrails` (revision `7a52ea0`, `CDLA-Permissive-2.0`, see [experiments/data/DATA_NOTICE.md](experiments/data/DATA_NOTICE.md) and [experiments/data/DATA_LICENSE.txt](experiments/data/DATA_LICENSE.txt)).
- Independent work, not affiliated with League Inc.
