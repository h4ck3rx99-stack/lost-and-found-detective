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


---

## Agent A — Intake, Geospatial, Images, Gemini & Matching

### Files Owned & Implemented
- `app/services/geo.py`: 12 `CAMPUS_LOCATIONS` near `(12.98, 77.66)` (`Main Gate` aligned with `CONTRACT.md` at `12.9792, 77.6584`), `lookup_location()` with campus aliases (`Main Library`, `Cafeteria`, `Academic Block A`, `Exam Hall`, `Sports Complex`) and `len >= 3` substring guard, `resolve_coordinates()` validating WGS84 bounds and raising `ValueError` for unknown locations without `lat`/`lng`, `haversine_km()`, and `location_score()`.
- `app/services/images.py`: `save_item_images()` / `save_upload_bytes()` validating JPEG/PNG/WEBP (`<= 8 MB`), EXIF orientation, white-background compositing for transparent PNG/WEBP, resize max `1024px`, JPEG `q80` under `<MEDIA_DIR>/private/<uuid>.jpg`, and public derivative under `<MEDIA_DIR>/public/<uuid>.jpg` (blurred `radius=24` + `"Verify to view"` watermark for `found` items; unblurred for `lost` items). Respects `UPLOAD_DIR` / `PUBLIC_MEDIA_DIR` test overrides.
- `app/services/gemini.py`: `GeminiService` singleton `gemini_service` (`is_mock` property + `is_mock_mode()`) using `google-genai` (`20s` timeout, `3` retries + exponential backoff, automatic mock fallback) with `extract_attributes` (MIME sniffing + strict JSON schema + normalized canonical keys), `embed_text`, `generate_questions`, `grade_answers` (with anti-repeat attribute alignment), and `explain_match`.
- `app/agents/intake.py`: `IntakeAgent.process(db, item, image_bytes=None)` populating `category`, `public_attrs`, `private_attrs`, `visual_caption`, `text_emb`, and `image_emb` (`visual_caption` when an image is provided, `text_emb` otherwise), and logging `IntakeAgent` `AgentEvent` via `app.services.events.log_event`.
- `app/agents/matcher.py`: Pure `score_pair(lost, found) -> ScoreBreakdown` (`0.35*image + 0.30*text + 0.20*location + 0.15*time`, hard category gate + `-2h` temporal gate, `None`-safe coordinate fallback) and `MatcherAgent.find_matches(db, item)` upserting `Match` rows `>= 0.50`, setting `"open"` items to `"matched"`, logging per-candidate and summary `AgentEvent`s.
- `app/routes/locations.py`: `GET /api/locations`.
- `app/routes/items.py`: `POST /api/items` (returning HTTP `400` on invalid `type`, `occurred_at`, unknown location without `lat`/`lng`, empty/corrupt/`>8MB` image; invoking `Orchestrator.on_item_reported(db, item)`), `GET /api/items` (filtering + value-only `q` search across `title`, `description`, `public_attrs` values), `GET /api/items/{id}`, `GET /api/items/{id}/matches`, `GET /api/my/items` (case-insensitive email lookup).

### Integration & Verification Notes for Agents B, C, and D
1. **Verified Integration**: All 15 `pytest` tests (`test_scoring.py`, `test_privacy.py`, `test_verification.py`, `test_handoff.py`, `test_workflow.py`) pass together with Agent B's `Orchestrator`, `VerifierAgent`, `NotifierAgent`, `HandoffAgent`, and `events.py`.
2. **Live `curl` Verification (Mock Mode)**: `POST /api/items` for a lost bottle and a matching found bottle produces a persisted `Match` (`total_score = 0.8336`), triggers `NotifierAgent` notifications, and emits 15 `AgentEvent` rows; unknown locations without coordinates return `400 Bad Request`.
3. **Runtime Mock Override**: `GeminiService.is_mock_mode()` honors runtime `MOCK_MODE=0/false` when `GEMINI_API_KEY` is present in `os.environ`, even if `app.config.get_settings()` was cached earlier.

---

## Agent B — Events, Verification, Notifications, Handoff, Orchestrator & Routes

### Files Owned & Implemented
- `app/services/events.py`: `log_event()` + `timed(agent, action, ...)` context manager with recursive detail sanitization (`private_attrs`, `answers`, contacts, and raw `image_path` are stripped/summarized as counts so secrets never reach `AgentEvent.detail`).
- `app/agents/verifier.py`: `VerifierAgent.start_claim()`, `VerifierAgent.grade()`, `assess_claim_risk()`, and `VerificationError` (`400/403/404/409/429`). Enforces self-claim block (`403`), multi-claimant conflict flagging (`status = "flagged"` when `>= 2` distinct claimants), non-leaking deduplicated 3-question generation, strict 3-attempt lockout (`429`), and `VERIFY_THRESHOLD = 0.70`.
- `app/agents/notifier.py`: `NotifierAgent` with `NotificationChannel` interface (`InAppChannel` implemented + `EmailChannel` stub gated on `SMTP_HOST`/`SMTP_FROM` env vars) covering all 7 notification kinds (`match_found`, `claim_received`, `verification_passed`, `verification_failed`, `handoff_ready`, `item_returned`, `flagged`) with privacy-safe copy.
- `app/agents/handoff.py`: `HandoffAgent.generate_code()` / `generate_handoff_code()` (6-char unambiguous alphabet without `0/O/1/I`), `generate_qr_base64()`, `issue()`, and `redeem()` (single-use `409` on reuse, `410` after 48h expiry, updates both `found` and linked `lost` item statuses to `"returned"`).
- `app/orchestrator.py`: `Orchestrator` (with ASCII flow diagram docstring and module-level helpers) sequencing `on_item_reported`, `on_claim_started`, `on_answers_submitted`, and `on_handoff_verified` with `timed()` instrumentation and graceful `"error"` `AgentEvent` logging on non-fatal agent failures.
- `app/routes/claims.py`: `POST /api/claims` (`201`), `POST /api/claims/{id}/answers`, and `GET /api/claims/{id}/image` (`403` until `Claim.status == "approved"`, `FileResponse` thereafter).
- `app/routes/notifications.py`: `GET /api/notifications?contact=...` and `POST /api/notifications/{id}/read`.
- `app/routes/handoff.py`: `POST /api/handoff/verify`.
- `app/routes/events.py`: `GET /api/events` and `GET /api/events/recent`.
- `app/routes/stats.py`: `GET /api/stats` (`recovery_rate = returned / total_lost`).

### Verification Summary (Mock Mode)
- `ruff check` on all 10 Agent B owned files: `All checks passed!`.
- `.venv\Scripts\python.exe -m pytest -v`: `15 passed` (`test_scoring.py`, `test_verification.py`, `test_handoff.py`, `test_privacy.py`, `test_workflow.py`).
- Live `uvicorn app.main:app` + `curl.exe` E2E verification (`MOCK_MODE=1`):
  - `POST /api/items` (found item with image) -> `201`
  - `POST /api/claims` by reporter -> `403`; by claimant -> `201` (3 questions)
  - `GET /api/claims/{id}/image` before approval -> `403`
  - `POST /api/claims/{id}/answers` (matching answers) -> `200` (`status=approved`, `score=1.0`, 6-char `handoff.code` + `qr_png_base64`)
  - `GET /api/claims/{id}/image` after approval -> `200` (`image/jpeg`)
  - `POST /api/handoff/verify` -> `200` (`status=returned`); second verify -> `409`
  - `GET /api/notifications`, `POST /api/notifications/{id}/read`, `GET /api/events`, `GET /api/stats` -> `200`.
