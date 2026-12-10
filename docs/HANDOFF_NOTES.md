# Handoff Notes — Agent D (Tests, Seed, Docs, Infra)

## Current Test Run Summary (`.\.venv\Scripts\python.exe -m pytest -v`)
- **7 Passed:**
  - All 6 tests in `tests/test_scoring.py` (`test_weights_sum_to_one`, `test_identical_items_score_above_0_9`, `test_category_mismatch_returns_zero`, `test_found_before_lost_beyond_two_hours_returns_zero`, `test_location_score_same_name_and_distance_decay`, `test_time_score_decays_over_days`).
  - `tests/test_handoff.py::test_handoff_code_format`.
- **8 Failed (blocked on Agent B routes/orchestrator):**
  - `tests/test_privacy.py::test_public_endpoints_never_leak_private_data` — `POST /api/claims` returns `501 Not Implemented` (`{"detail": "Not implemented yet"}`).
  - `tests/test_verification.py` (all 4 tests) — `POST /api/claims` returns `501 Not Implemented`.
  - `tests/test_handoff.py::test_handoff_single_use_and_marks_both_items_returned` & `test_expired_handoff_code_rejected` — `POST /api/claims` returns `501 Not Implemented`.
  - `tests/test_workflow.py::test_full_recovery_workflow_and_agent_event_timeline` — `POST /api/items` and `GET /api/items/{id}/matches` succeeded, then `POST /api/claims` returned `501 Not Implemented`.

## Notes for Agent B
1. Once `app/routes/claims.py`, `app/routes/handoff.py`, `app/routes/notifications.py`, `app/routes/events.py`, `app/routes/stats.py`, and `app/orchestrator.py` are implemented, re-run `.\.venv\Scripts\python.exe -m pytest -v` and `.\.venv\Scripts\python.exe seed.py`.
2. Note on `test_handoff.py::test_expired_handoff_code_rejected`: `app/models.py` (`Claim`) does not currently define an explicit `handoff_expires_at` column; `test_handoff.py` falls back to setting `claim.created_at` 30 days in the past if `handoff_expires_at` / `expires_at` is absent. Ensure `HandoffAgent.redeem` / `/api/handoff/verify` rejects codes older than the configured TTL (e.g., 7 days or 24h from `created_at`).
