# Rubric Audit: Backtrack

Pre-submission audit against the 7 PromptWars judging parameters (2026-12-10).
Scores are deliberately conservative; every claim points at a file or a command result.

## Audit evidence

| Check | Result |
| :--- | :--- |
| `python -m pytest -v` | 28 passed (26 before the audit plus 2 new `/health` status tests) |
| `git branch -a` | only `main` (plus `origin/main`) |
| Repo size | ~1 MB tracked; largest file `seed_images/decoy1.jpg` (77 KB) |
| Secret scan (`AIza…`, `api_key=`, tracked `.env`) | clean; only a fake key in `tests/test_security.py` used for the leak test |
| `python seed.py` | 5/5 true pairs score >= 0.65 (0.91-0.97); both decoys score 0.00 (category / time gates) |
| `/health`, `/docs`, `/`, `/api/items`, `/api/stats` | all 200; public list leaks no `private_attrs`, `reporter_contact` or embeddings |
| Live Gemini | key valid, embeddings live; **generate calls hit the free-tier daily quota (20 req/day/model)** and silently fell back to mock |

## Parameter scores

| Parameter | Score | Evidence | Gap |
| :--- | :---: | :--- | :--- |
| **Code Quality** | 8 / 10 | Layered `app/models.py` / `schemas.py` / `services/` / `agents/` / `routes/`; type hints and docstrings throughout; pinned deps; `docs/CONTRACT.md` is the API source of truth. | `app/services/gemini.py` (~1.1k lines) and `static/js/app.js` (~74 KB) are large single files. |
| **Security** | 8 / 10 | `ItemPublic` excludes private fields (tested by sentinel leak test); found photos blurred; original photo gated on approval; magic-byte + 8 MB upload checks, EXIF stripped; 429 rate limits; 3-attempt lockout; security headers; key from Secret Manager; non-root container. | No auth (scoped demo decision); in-memory rate limiter; no CSP header. |
| **Efficiency** | 7.5 / 10 | Embeddings computed once at intake and cached; list/event caps (50/200); images resized to <= 1024px q80; runtime image excludes test deps. | Matcher scans candidates in Python; SQLite pins the service to one instance. |
| **Testing** | 8.5 / 10 | 28 deterministic Mock-Mode tests: scoring/gates, privacy leaks, security, efficiency, verification, handoff, E2E workflow, a11y markup, health status. | No coverage report; no browser/JS tests. |
| **Accessibility** | 7.5 / 10 | `lang`, skip link, single `<main>`, `aria-live` regions, labelled icon buttons, no positive `tabindex` (`tests/test_accessibility.py`). | No automated axe/contrast or focus-trap checks on JS-rendered modals. |
| **Alignment** | 9 / 10 | Every clause covered: images, descriptions, timestamps, locations, autonomous matching, 3-question verification, notifications, QR handoff, orchestrated agent timeline. | Notifications are in-app only (no email/SMS). |
| **Google Services** | 8.5 / 10 | Live on Cloud Run (`asia-south1`) built by Cloud Build + Artifact Registry; `GEMINI_API_KEY` from Secret Manager; Gemini live in production (`/health` -> `gemini_status: live`; seeded pairs 0.84-0.97 with live extraction); structured Cloud Logging; Maps embed. | Gemini key is on the free tier (20 generate req/day/model), so heavy demo traffic degrades to the deterministic fallback. |

**Overall:** ~8.2 / 10

Live URL: https://lost-and-found-detective-820048097204.asia-south1.run.app (verified: `/health`, `/`, `/docs`, `/api/items` (12 seeded), `/api/stats`, and a live `POST /api/items` producing Orchestrator/Intake/Matcher AgentEvents, all without auth).

## Fixes applied in this pass

1. CORS: `allow_origins=*` with `allow_credentials=True` (invalid, unsafe) changed to credentials off and explicit methods/headers (`app/main.py`).
2. `/health` now reports `gemini_status` (`live` / `degraded` / `mock`) based on the last real call, instead of only the configured mode (`app/services/gemini.py`, `app/schemas.py`, `tests/test_health.py`).
3. Docker: no empty `GEMINI_API_KEY` baked into ENV; runtime-only `requirements.txt` (test deps moved to `requirements-dev.txt`); `seed.py --if-empty` replaces the inline Python CMD and can no longer block startup; `--proxy-headers` for Cloud Run.
4. `.dockerignore` / `.gitignore` now exclude `data/`, `raw_photos/`, `.claude/`, tool caches and docs/tests from the image.
5. Deploy uses `--max-instances 1` so every visitor sees the same SQLite data (documented in README).

## Recommended next steps

1. Put the Gemini key on a billed project (or reduce seed-time calls) so the live demo stays `live`.
2. Move persistence to Cloud SQL / Firestore to allow horizontal scaling.
3. Add axe-core/Playwright checks for keyboard and contrast on the JS-rendered views.
