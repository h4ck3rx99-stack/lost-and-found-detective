# Rubric Audit: Backtrack

Pre-submission audit against the 7 PromptWars judging parameters (2026-12-10).
Scores are deliberately conservative; every claim points at a file or a command result.

**Live:** https://lost-and-found-detective-nine.vercel.app (Vercel frontend, proxying the API to Cloud Run at https://lost-and-found-detective-820048097204.asia-south1.run.app)

## Audit evidence

| Check | Result |
| :--- | :--- |
| `python -m pytest -v` | 34 passed (26 at audit start + health status, sign-in and required-photo tests) |
| `git branch -a` | only `main` (plus `origin/main`) |
| Repo size | ~1 MB tracked; largest file `seed_images/decoy1.jpg` (77 KB) |
| Secret scan (`AIza…`, `api_key=`, tracked `.env`) | clean; only a fake key in `tests/test_security.py` used for the leak test |
| Seed on Cloud Run (live Gemini) | 5/5 true pairs 0.84-0.97 (>= 0.65); both decoys 0.00 |
| Live checks via Vercel | `/health` -> `gemini_status: live`; `/`, `/docs`, `/api/items` (12), `/api/stats` 200; report/claim/inbox without a Google token -> 401; forged token -> 401; report without photo -> 422 |
| Agent workflow live | `POST /api/items` produced Orchestrator -> IntakeAgent -> MatcherAgent -> notify AgentEvents with timings |

## Parameter scores

| Parameter | Score | Evidence | Gap |
| :--- | :---: | :--- | :--- |
| **Code Quality** | 8 / 10 | Layered `models` / `schemas` / `services` / `agents` / `routes`; type hints and docstrings throughout; pinned deps; `docs/CONTRACT.md` kept in sync. | `app/services/gemini.py` (~1.1k lines) and `static/js/app.js` (~80 KB) are large single files. |
| **Security** | 8.5 / 10 | Google Sign-In verified server-side (`app/services/auth.py`: signature, audience, expiry, `email_verified`), identity taken only from the token, claim ownership enforced (403); private fields never public (sentinel leak test); blurred found photos; approval-gated originals; magic-byte/8 MB/EXIF checks; 429 rate limits; security + Permissions-Policy headers; key in Secret Manager; non-root container. | No CSP header; in-memory rate limiter. |
| **Efficiency** | 8 / 10 | Embeddings computed once and cached; capped list/event queries; client-side photo downscale before upload; server resize to 1024px; verified Google tokens cached until expiry; runtime image excludes test deps. | Matcher scans candidates in Python; SQLite pins the backend to one instance. |
| **Testing** | 9 / 10 | 34 deterministic offline tests: scoring/gates, privacy leaks, security, efficiency, verification, handoff, E2E workflow, a11y markup, health status, sign-in enforcement/forgery/ownership, required photo. | No coverage report; no browser/JS tests. |
| **Accessibility** | 7.5 / 10 | `lang`, skip link, single `<main>`, `aria-live` regions, labelled controls, focus-trapped modals (incl. camera), no positive `tabindex`. | No automated axe/contrast checks on JS-rendered views. |
| **Alignment** | 9 / 10 | Every clause covered: photo (required; upload or live camera), descriptions, timestamps, locations, autonomous matching, 3-question verification, notifications, QR handoff, orchestrated agent timeline. | Notifications are in-app only. |
| **Google Services** | 9 / 10 | Gemini (extraction, captions, `gemini-embedding-001`, grading, explanations), Cloud Run, Secret Manager, Cloud Build + Artifact Registry, Cloud Logging (structured JSON), Google Identity Services sign-in, Maps embed. | Gemini key still reports free-tier quota until the AI Studio project tier upgrade applies. |

**Overall:** ~8.4 / 10

## Changes in this pass

1. CORS fixed (no credentials with `*`; explicit methods/headers).
2. `/health` reports real Gemini status (`live` / `degraded` / `mock`).
3. Docker hardened: no secret in ENV, runtime-only deps, `seed.py --if-empty` that cannot block startup, proxy headers.
4. Photo required on every report; in-browser camera capture with fallback; client-side downscale.
5. Google Sign-In required for personal actions, verified server-side, with tests.
6. Vercel frontend proxying to a single Cloud Run backend (one database, key stays in Google Cloud).

## Recommended next steps

1. Confirm the Gemini key's project shows the paid tier in AI Studio so the demo never degrades.
2. Add a Content-Security-Policy and automated axe-core/Playwright checks.
3. Move persistence to Cloud SQL / Firestore to allow horizontal scaling.
