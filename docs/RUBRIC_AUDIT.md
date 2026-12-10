# Rubric Audit — Lost & Found Detective

Audit performed against the 7 official PromptWars judging parameters.

## Parameter Scores

| Parameter | Score | Rationale (Grounded in Codebase) |
| :--- | :---: | :--- |
| **Code Quality** | **9 / 10** | Clean separation across `app/models.py`, `app/schemas.py`, `app/services/`, `app/agents/`, and `app/routes/`. Type hints and docstrings are consistent, `requirements.txt` is pinned, and `docs/CONTRACT.md` governs inter-agent interfaces. Minor deduction for in-memory rate-limit state vs. Redis in multi-worker deployments. |
| **Security** | **9 / 10** | Strong privacy-by-design (`ItemPublic`, blurred `found` photos, `/api/claims/{id}/image` gated behind approval), magic-byte + 8 MB upload validation + EXIF/GPS stripping (`app/services/images.py`), HTML/length sanitization (`app/routes/items.py`), and sliding-window `429` rate limits (`app/routes/claims.py`, `app/routes/handoff.py`). |
| **Efficiency** | **8.5 / 10** | Embeddings computed once at intake (`app/agents/intake.py`) and persisted in SQLite; item list capped at `50` (`app/routes/items.py`), events capped at `200` (`app/routes/events.py`), and uploads resized to `<= 1024px` JPEG q80. Candidate matching scans open opposite-type items linearly in Python (fine for campus scale; vector index needed at >10k items). |
| **Testing** | **9.5 / 10** | 26 passing `pytest` tests across scoring, privacy leak detection, security hardening, efficiency, verification, handoff, workflow E2E, and HTML accessibility—all running deterministically in Mock Mode with isolated per-test SQLite DBs (`tests/`). |
| **Accessibility** | **8.5 / 10** | `static/index.html` has `<html lang="en">`, skip link (`#main-content`), single `<main>`, `aria-live="polite"` regions, `aria-label` on icon buttons, and zero positive `tabindex`. Dynamic JS-rendered views (`static/js/app.js`, `components.js`) could benefit from automated Playwright/axe-core contrast & focus-trap checks. |
| **Alignment** | **9.5 / 10** | Every requirement in the problem statement is directly implemented: multimodal matching (images, text, time, location), autonomous match scoring, 3-question ownership quiz, notifications, single-use QR handoff, and live `AgentEvent` timeline. |
| **Google Services** | **9 / 10** | Uses `google-genai` (Gemini Flash + `gemini-embedding-001`), Cloud Run (`Dockerfile` reading `$PORT`), Secret Manager (`GEMINI_API_KEY` env injection), Cloud Logging (`_CloudJsonFormatter` in `app/services/events.py`), Cloud Build (`gcloud run deploy --source .`), Google Maps embed (`static/js/app.js`), and Google Antigravity multi-agent workflow. Live Cloud Run URL still needs to be deployed and pasted into `README.md`. |

**Overall Weighted Readiness:** **9.0 / 10**

---

## Top 10 Fixes Ranked by Impact

| Rank | Fix | Impact | Owner | Est. Time |
| :---: | :--- | :--- | :---: | :---: |
| **1** | Deploy to Cloud Run with Secret Manager (`gcloud run deploy --source . --set-secrets GEMINI_API_KEY=gemini-api-key:latest`) and replace the live demo URL placeholder in `README.md`. | **Critical** — required for live URL submission & judging. | **D** | 10 min |
| **2** | Capture and commit 3 real UI screenshots into `docs/screenshots/` and update the screenshot placeholders in `README.md`. | **High** — gives AI/human repo reviewers immediate visual proof. | **C / D** | 10 min |
| **3** | Add a dedicated `handoff_expires_at` column on `Claim` (`app/models.py`) instead of inferring expiry from `created_at` so approval-to-handoff TTL is explicit. | **Medium** — cleaner domain modeling for expiring codes. | **B** | 15 min |
| **4** | Add `pytest-cov` coverage report badge/output and run a quick `axe-core` / Playwright keyboard-navigation check on dynamically rendered modals in `static/js/app.js`. | **Medium** — verifies SPA modal focus trapping & contrast. | **C / D** | 20 min |
| **5** | Add HTTP security headers middleware (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) in `app/main.py`. | **Medium** — hardens FastAPI responses against clickjacking/MIME sniffing. | **A / B** | 10 min |
| **6** | Add `offset` / cursor pagination metadata (`X-Total-Count` or paginated envelope) on `GET /api/items` for large campuses. | **Low-Medium** — improves scalability beyond 50 items. | **A** | 15 min |
| **7** | Pre-filter candidate items in SQL by `category` and `occurred_at >= lost.occurred_at - 2h` inside `MatcherAgent.find_matches` (`app/agents/matcher.py`) before Python cosine loops. | **Low-Medium** — reduces memory/CPU on large item tables. | **A** | 15 min |
| **8** | Add a `.env.example` file (if missing) listing all 7 env vars (`GEMINI_API_KEY`, `MOCK_MODE`, `GEMINI_MODEL`, `GEMINI_EMBED_MODEL`, `DATABASE_URL`, `MEDIA_DIR`, `PORT`). | **Low** — improves developer onboarding & `AGENTS.md` compliance. | **D** | 5 min |
| **9** | Persist rate-limiter state or add Cloud Armor / reverse-proxy rate limiting for multi-instance Cloud Run scaling. | **Low** — in-memory limiter is per-container instance. | **B** | 25 min |
| **10** | Add a `GET /api/items/{id}/matches` empty-state UI hint in `static/js/app.js` explaining why decoys were filtered by category/time gates. | **Low** — improves judge clarity during live demo. | **C** | 10 min |
