# Handoff Notes — Agent D (Tests, Seed, Docs, Infra)

## Latest Verification (`.\.venv\Scripts\python.exe -m pytest -v`)
- **15 / 15 tests passed** in `2.34s` (`tests/test_scoring.py`, `tests/test_privacy.py`, `tests/test_verification.py`, `tests/test_handoff.py`, `tests/test_workflow.py`).
- **`seed.py` verified:** Seeded 12 items (5 true pairs + 2 decoys) through `Orchestrator.on_item_reported` and produced **5/5 true matches** (`0.895`–`0.967`) with both decoys filtered out by the category and temporal gates.

---

## Agent B — Events, Verification, Notifications, Handoff, Orchestrator & Routes

### Files Owned & Hardened
- `app/services/events.py`: `log_event()`, `timed()`, `SlidingWindowRateLimiter` (`enforce_rate_limit()`), recursive privacy sanitization (including email redaction), and Google Cloud Logging structured JSON stdout formatter (`severity`, `agent`, `action`, `item_id`, `claim_id`).
- `app/agents/verifier.py`: `VerifierAgent` (`start_claim`, `grade` with `selectinload`), `assess_claim_risk()`, non-leaking 3-question generator, self-claim `403`, conflict `flagged`, 3-attempt lockout `429`.
- `app/agents/notifier.py`: `NotifierAgent` (`InAppChannel`, `EmailChannel` stub) with batched `Item` loading (no N+1) across all 7 notification kinds.
- `app/agents/handoff.py`: `HandoffAgent` (`secrets.choice` 6-char codes excluding `0/O/1/I`, QR PNG base64, `hmac.compare_digest` verification with `selectinload`, single-use `409`, 48h expiry `410`).
- `app/orchestrator.py`: `Orchestrator` sequencing all 4 workflows with `timed()` and `"error"` `AgentEvent` fallback.
- `app/routes/{claims,notifications,handoff,events,stats}.py`: strict Pydantic `Path`/`Query`/body validation (`422`), sliding-window `429` rate limiting on answer submission and handoff verification, `selectinload` image gate (`403` before approval), and 2-query aggregated `/api/stats`.


---

## Agent A — Services, Intake/Matcher & Item/Location Routes (Rubric Hardened)

### Files Owned & Hardened
- `app/services/gemini.py`: Reuses a single thread-safe `google.genai.Client` (`GEMINI_MODEL` default `gemini-3.8-flash` for vision + structured JSON; `GEMINI_EMBED_MODEL` default `gemini-embedding-001` for batched embeddings), bounded LRU embedding cache (`EMBEDDING_CACHE_MAX_SIZE=1024`) + `embed_texts()`, secret/PII redaction (`redact_sensitive_text()`), HTML/control-char sanitization (`sanitize_plain_text()`), and `CloudRunJsonFormatter` emitting `{severity, message, agent, item_id}` JSON lines to `stdout`.
- `app/services/images.py`: Strict magic-byte header validation (`JPEG`/`PNG`/`WEBP`) before Pillow decode, 8 MB cap, EXIF/GPS/XMP/ICC metadata stripping via `Image.frombytes("RGB", ...)` after `ImageOps.exif_transpose()`, white-backed alpha compositing, `1024px` max dimension, and Gaussian blur + `"Verify to view"` watermark on `found` public copies.
- `app/services/geo.py`: 12 `CAMPUS_LOCATIONS` (`Main Gate` aligned to `12.9792, 77.6584`), campus alias lookup, WGS84 bounds + unknown-location `ValueError` validation, `haversine_km()`, and `None`-safe `location_score()`.
- `app/agents/intake.py`: Documents exact Gemini models in module docstring, skips re-extraction/re-embedding for unchanged items via SHA-256 signature cache, embeds once per item at intake via `embed_texts()`, and logs structured JSON (`agent="IntakeAgent"`, `item_id`).
- `app/agents/matcher.py`: Pre-filters SQLAlchemy candidates strictly to open items (`Item.status == "open"`) of the opposite type and same category before calling `score_pair()`, and logs structured JSON (`agent="MatcherAgent"`, `item_id`).
- `app/routes/items.py` & `app/routes/locations.py`: Enforces HTML stripping + field length limits (`title <= 200`, `description <= 2000`, `location_name/reporter_name/reporter_contact <= 120`, `q <= 200`), bounded pagination (`limit` 1..50, `offset >= 0`) across `GET /api/items`, `GET /api/items/{id}/matches`, `GET /api/my/items`, and `GET /api/locations`, and never logs contact details or API keys.
