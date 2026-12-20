<!--
Draft pull request for LeagueLabs/gepa-guard (branch RobOHt:gepa-guard:feat/sequential-checks).
Not opened upstream. Add the issue number and CHANGELOG PR number when opening.
-->

## Description

Adds `SequentialTest` and `SequentialEvaluator` so `ProtectedFloor` can gate prompt revisions when protected checks are stochastic, such as with a sampled task model or an LLM judge.

When a protected check passes at random rather than deterministically, scoring each floor row once causes false rejections on unchanged prompts and lets partial regressions slip past. `SequentialEvaluator` wraps any `Evaluator` (or gepa adapter via `from_adapter`) and decides each protected check per row with a truncated Wald sequential probability ratio test (`SequentialTest`). `ProtectedFloor` itself is unchanged.

Changes made in this pull request:
- Add `SequentialTest` frozen dataclass with parameter validation and `decide(passes, fails)` in `src/gepa_guard/sequential.py`.
- Add thread-safe `SequentialEvaluator` (and `from_adapter`) implementing the `Evaluator` protocol, tracking wrapped row calls in `evaluator.calls`.
- Export `SequentialTest` and `SequentialEvaluator` in `gepa_guard.__all__`.
- Add 53 unit and integration tests in `tests/test_sequential.py` and shared stand-in `ScriptedModel` in `tests/conftest.py`, keeping statement and branch coverage at 100.00%.
- Document noisy checks in `README.md` (including leaving out floor row `ids` when using `SequentialEvaluator`) and add an entry to `CHANGELOG.md` (add PR number on open).
- Note on upstream `feat/tolerance`: this change lives in a new module and does not modify `floor.py`, so it composes cleanly with a tolerance budget if both land.

## AI acknowledgement and disclosure
- [x] I have read and understood the AI assistance section of CONTRIBUTING.md.
- AI-powered tools (beyond simple IDE completion) were used in this contribution: yes

## PR checklist
- [ ] Issue raised or referenced? (open an issue first per CONTRIBUTING.md before submitting)
- [x] Tests updated or added, test first?
- [x] `uv run pytest`, `ruff check`, `ruff format --check`, `ty check` and `uv lock --check` pass?
- [x] Documentation updated or added?
- [x] AI disclosure updated?
- [x] `CHANGELOG.md` updated? (add PR number once opened)
