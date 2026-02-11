# OGBarin Checkpoints

## Current Checkpoint Includes
- Runtime phrase bank selection with cooldown (no immediate repeats per `(npc_id, player_id)` relationship).
- Onboarding + anti-loop breaker (two-choice prompt for stalled/new players).
- Vendor onboarding tag steering to avoid early `terms` phrasing.
- Rumor distortion presentation layer (`clean/slanted/mythic`) with deterministic seeded behavior.

## Run Local Loop
- Activate venv: `.\.venv\Scripts\Activate.ps1`
- CLI loop: `python -m backend.run_day2_loop`
- API server: `python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8010`
- Tester UI: `http://127.0.0.1:8010/`

## Green Validation Set
- `python -m backend.tools.lint_phrase_corpus`
- `python -m compileall backend tests`
- `python -m unittest backend.tests_smoke_turns -v`
- `python -m unittest tests.test_roles tests.test_phrase_bank tests.test_rumor_distortion tests.test_persistence tests.test_perf_regression -v`

## Milestone Tags
- `ogbarin-checkpoint-corpus-green-2026-02-11`: corpus + role portability checkpoint merge.
- `ogbarin-checkpoint-rumor-distortion-docs-green-2026-02-11`: docs polish checkpoint (this pass).
