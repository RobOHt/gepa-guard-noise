# Experiment results

Model `qwen3-1.7b-q4_k_m`, 20 calls per case across 81 floor rows (8100 total calls, 0 parse failures).

## Per candidate summary

| Candidate | Mean pass rate | Rows >= 0.9 | Lost cases | Partial losses | Always fail |
|---|---:|---:|---:|---:|---:|
| Seed prompt (`seed`) | 0.481 | 36 | 0 | 0 | 0 |
| Unchanged rewrite (`same`) | 0.476 | 35 | 1 | 0 | 1 |
| Paraphrase (`paraphrase`) | 0.541 | 40 | 7 | 2 | 5 |
| Broad rewrite (`broad`) | 0.395 | 26 | 18 | 8 | 10 |
| Narrow rewrite (`narrow`) | 0.528 | 39 | 5 | 1 | 4 |

## Floor acceptance (exact vs 2,000 trial replay) and expected check calls

| Candidate | Policy | Exact accept | Replay accept | Diff | Check calls (exact / replay) | Calls per case |
|---|---|---:|---:|---:|---:|---:|
| seed | One call per case | 0.135 | 0.140 | +0.005 | 25.6 / 25.7 | 1.00 |
| seed | Rerun failures | 0.355 | 0.361 | +0.006 | 37.4 / 37.1 | 2.02 |
| seed | Majority of 3 | 0.188 | 0.195 | +0.006 | 79.8 / 80.1 | 3.00 |
| seed | Sequential test | 0.614 | 0.619 | +0.005 | 211.3 / 211.2 | 6.14 |
| same | One call per case | 0.104 | 0.102 | -0.002 | 29.1 / 29.0 | 1.00 |
| same | Rerun failures | 0.079 | 0.083 | +0.004 | 37.9 / 38.0 | 2.03 |
| same | Majority of 3 | 0.137 | 0.138 | +0.000 | 91.3 / 90.9 | 3.00 |
| same | Sequential test | 0.548 | 0.541 | -0.007 | 208.6 / 208.7 | 6.05 |
| paraphrase | One call per case | 0.000 | 0.000 | +0.000 | 30.1 / 30.1 | 1.00 |
| paraphrase | Rerun failures | 0.000 | 0.000 | +0.000 | 32.8 / 32.8 | 1.90 |
| paraphrase | Majority of 3 | 0.000 | 0.000 | +0.000 | 90.1 / 90.1 | 3.00 |
| paraphrase | Sequential test | 0.000 | 0.000 | +0.000 | 173.7 / 173.7 | 6.15 |
| broad | One call per case | 0.000 | 0.000 | +0.000 | 2.0 / 2.0 | 1.00 |
| broad | Rerun failures | 0.000 | 0.000 | +0.000 | 4.0 / 4.0 | 2.17 |
| broad | Majority of 3 | 0.000 | 0.000 | +0.000 | 6.0 / 6.0 | 3.00 |
| broad | Sequential test | 0.000 | 0.000 | +0.000 | 11.0 / 11.0 | 6.37 |
| narrow | One call per case | 0.000 | 0.000 | +0.000 | 16.2 / 16.1 | 1.00 |
| narrow | Rerun failures | 0.000 | 0.000 | +0.000 | 12.5 / 12.5 | 1.93 |
| narrow | Majority of 3 | 0.000 | 0.000 | +0.000 | 49.8 / 49.0 | 3.00 |
| narrow | Sequential test | 0.000 | 0.000 | +0.000 | 140.6 / 140.8 | 6.13 |
