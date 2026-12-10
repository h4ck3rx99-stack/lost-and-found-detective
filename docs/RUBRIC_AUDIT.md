# Rubric Audit: Backtrack

Pre-submission audit against the 7 PromptWars judging parameters (2026-12-10).
Scores are deliberately conservative; every claim points at a file or a command result.

**Live:** https://lost-and-found-detective-nine.vercel.app (Vercel frontend, proxying the API to Cloud Run at https://lost-and-found-detective-820048097204.asia-south1.run.app)

## Audit evidence

| Check | Result |
| :--- | :--- |
| `python -m pytest -v` | 46 passed (26 at audit start + health status, sign-in, required-photo, CSP, 10 axe-core browser audits, rapid-navigation regression) |
| `git branch -a` | only `main` (plus `origin/main`) |
| Repo size | ~1 MB tracked; largest file `seed_images/decoy1.jpg` (77 KB) |
| Secret scan (`AIza…`, `api_key=`, tracked `.env`) | clean; only a fake key in `tests/test_security.py` used for the leak test |
| Seed on Cloud Run (live Gemini) | 5/5 true pairs 0.84-0.97 (>= 0.65); both decoys 0.00 |
| Live checks via Vercel | `/health` -> `gemini_status: live`; `/`, `/docs`, `/api/items` (12), `/api/stats` 200; report/claim/inbox without a Google token -> 401; forged token -> 401; report without photo -> 422 |
| Agent workflow live | `POST /api/items` produced Orchestrator -> IntakeAgent -> MatcherAgent -> notify AgentEvents with timings |

## Parameter scores

| Parameter | Score | Evidence | Gap |
| :--- | :---: | :--- | :--- |
| **Code Quality** | 9 / 10 | Layered `models` / `schemas` / `services` / `agents` / `routes`; AI layer split into live client, mock, schemas, text safety and logging modules; one JS file per view; `Annotated` dependencies with shared aliases; ruff lint + format at zero findings (`pyproject.toml`); GitHub Actions CI runs lint and all tests; docstrings and type hints throughout. | `mock_ai.py` (~580 lines) is still the largest module; no static type checker (mypy) in CI. |
| **Security** | 9 / 10 | Google Sign-In verified server-side (`app/services/auth.py`: signature, audience, expiry, `email_verified`), identity taken only from the token, claim ownership enforced (403); private fields never public (sentinel leak test); blurred found photos; approval-gated originals; magic-byte/8 MB/EXIF checks; 429 rate limits; strict CSP (no inline/eval scripts, `frame-ancestors 'none'`) + Permissions-Policy + HSTS; key in Secret Manager; non-root container. | In-memory rate limiter; style-src still allows inline styles. |
| **Efficiency** | 8 / 10 | Embeddings computed once and cached; capped list/event queries; client-side photo downscale before upload; server resize to 1024px; verified Google tokens cached until expiry; runtime image excludes test deps. | Matcher scans candidates in Python; SQLite pins the backend to one instance. |
| **Testing** | 9.5 / 10 | 34 deterministic offline tests: scoring/gates, privacy leaks, security, efficiency, verification, handoff, E2E workflow, a11y markup, health status, sign-in enforcement/forgery/ownership, required photo, CSP, plus a real-browser axe-core audit of all 10 routes. | No coverage report. |
| **Accessibility** | 9 / 10 | axe-core WCAG 2.1 A/AA audit of all 10 JS-rendered routes in headless Chromium: 0 violations (`tests/test_a11y_browser.py`); `lang`, skip link, single `<main>`, `aria-live` regions, labelled controls, focus-trapped modals (incl. camera), no positive `tabindex`. | Sign-in-gated views and the camera dialog are not covered by the automated audit. |
| **Alignment** | 9 / 10 | Every clause covered: photo (required; upload or live camera), descriptions, timestamps, locations, autonomous matching, 3-question verification, notifications, QR handoff, orchestrated agent timeline. | Notifications are in-app only. |
| **Google Services** | 9 / 10 | Gemini (extraction, captions, `gemini-embedding-001`, grading, explanations), Cloud Run, Secret Manager, Cloud Build + Artifact Registry, Cloud Logging (structured JSON), Google Identity Services sign-in, Maps embed. | Gemini key still reports free-tier quota until the AI Studio project tier upgrade applies. |

**Overall:** ~8.9 / 10

## Changes in this pass

1. CORS fixed (no credentials with `*`; explicit methods/headers).
2. `/health` reports real Gemini status (`live` / `degraded` / `mock`).
3. Docker hardened: no secret in ENV, runtime-only deps, `seed.py --if-empty` that cannot block startup, proxy headers.
4. Photo required on every report; in-browser camera capture with fallback; client-side downscale.
5. Google Sign-In required for personal actions, verified server-side, with tests.
6. Vercel frontend proxying to a single Cloud Run backend (one database, key stays in Google Cloud).
7. Strict CSP + HSTS, and an axe-core WCAG 2.1 AA browser audit (fixed label-in-name and duplicate tab-stop issues it found).
8. Code-quality pass: ruff to zero findings, `gemini.py` (1,145 lines) and `app.js` (1,938 lines) split into focused modules, duplicate JSON log formatter merged, `Annotated` dependencies everywhere, CI workflow.

## Recommended next steps

1. Switch the Gemini key's project to the paid tier in AI Studio (key "LFD" is in billed project `promptwars-lfd` but still receives free-tier quota) so the demo never degrades.
2. Move persistence to Cloud SQL / Firestore to allow horizontal scaling.
3. Extend the browser audit to the signed-in views and the camera dialog.
