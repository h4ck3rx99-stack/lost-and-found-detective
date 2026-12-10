# Backtrack

**Autonomous multi-agent Lost & Found platform that matches campus items across images, text, time, and location, verifies ownership with secret-attribute quizzes, and issues single-use QR handoff passes.**

[![CI](https://github.com/h4ck3rx99-stack/lost-and-found-detective/actions/workflows/ci.yml/badge.svg)](https://github.com/h4ck3rx99-stack/lost-and-found-detective/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-4285F4?logo=google&logoColor=white)
![Google Antigravity](https://img.shields.io/badge/Built%20with-Google%20Antigravity-EA4335)
![Google Cloud Run](https://img.shields.io/badge/Deploy-Cloud%20Run-4285F4?logo=googlecloud&logoColor=white)

> **Live demo:** https://lost-and-found-detective-nine.vercel.app
> Frontend on **Vercel**, proxying `/api`, `/media`, `/health` and `/docs` to the backend on **Google Cloud Run** (https://lost-and-found-detective-820048097204.asia-south1.run.app).
> API docs at [`/docs`](https://lost-and-found-detective-nine.vercel.app/docs), health at [`/health`](https://lost-and-found-detective-nine.vercel.app/health). Walkthrough: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).
> Browsing is public; reporting, claiming and the inbox use **Sign in with Google**.

---

## The Problem

On a typical college campus like **S-VYASA / NIAT, Bengaluru**, students lose everyday essentials—water bottles, student ID cards, wireless earbuds, chargers, scientific calculators, backpacks, keys, umbrellas, phones, and wallets—every single week.

- **Fragmented reporting:** Reports are scattered across noisy WhatsApp groups and a manual security-desk register, with an estimated **60–75% of found items never reunited** with their owners.
- **Zero privacy protection:** Posting an unblurred photo or full description in a public group lets anyone claim an item by repeating visible details.
- **Manual matching bottleneck:** Security staff cannot cross-reference hundreds of text messages, photos, timestamps, and campus buildings by hand.

---

## Solution Overview

1. **Multimodal Intake (`IntakeAgent`):** Extracts structured public attributes, hidden private verification attributes, a visual caption, and semantic embeddings from each report and photo.
2. **Privacy-First Public Feed:** Automatically blurs and watermarks `found` item photos and strips all `private_attrs` and reporter contacts from public API responses.
3. **Explainable 4-Signal Matching (`MatcherAgent`):** Scores lost/found pairs using image caption embeddings (`0.35`), text embeddings (`0.30`), campus GPS proximity (`0.20`), and time decay (`0.15`), guarded by category and timestamp gates.
4. **Zero-Leak Ownership Verification (`VerifierAgent`):** Generates 3 challenge questions from hidden attributes, grades answers fairly via Gemini, enforces a 3-attempt lockout, and flags multi-claimant disputes.
5. **QR Handoff & Live Audit Trail (`HandoffAgent` & `Orchestrator`):** Issues a single-use handoff code + QR pass upon approval and logs every agent decision to a live `AgentEvent` timeline.

---

## Requirement Coverage Table

| Problem Statement Requirement | How It Is Implemented | Exact File Path |
| :--- | :--- | :--- |
| **Images** | Every report requires a photo, uploaded or taken live with the in-browser camera (`getUserMedia`, falling back to the phone camera picker) and downscaled client-side; the server re-validates, resizes and compresses via Pillow (`max 1024px`, JPEG q80); `found` images blurred & watermarked for public display; Gemini generates visual captions & embeddings. | `app/services/images.py`, `app/services/gemini.py` |
| **Descriptions** | `IntakeAgent` extracts structured `public_attrs` vs. secret `private_attrs` and computes `text_emb` over title, description, and public attributes. | `app/agents/intake.py`, `app/services/gemini.py` |
| **Timestamps** | Hard gate rejects `found` items reported >2 hours before `lost`; `time_score` decays exponentially over days (`exp(-days / 7)`). | `app/agents/matcher.py` |
| **Locations** | 12 standardized S-VYASA / NIAT campus coordinates; `location_score` returns `1.0` for same spot or `exp(-distance_km / 0.5)` via Haversine distance. | `app/services/geo.py`, `app/routes/locations.py` |
| **Autonomously identify potential matches** | `MatcherAgent.find_matches` runs automatically on every new report, persists matches `>= 0.50`, and generates a one-sentence explanation. | `app/agents/matcher.py` |
| **Verify ownership through relevant questions** | `VerifierAgent` generates 3 non-leaking questions from `private_attrs` and grades claimant answers (`>= 0.70` to approve, max 3 attempts). | `app/agents/verifier.py`, `app/routes/claims.py` |
| **Notify users** | `NotifierAgent` creates persistent notifications (`match_found`, `claim_received`, `handoff_ready`, `verification_failed`, `item_returned`, `flagged`). | `app/agents/notifier.py`, `app/routes/notifications.py` |
| **Facilitate item recovery** | `HandoffAgent` issues unique single-use codes + QR PNGs on approval; `POST /api/handoff/verify` redeems the code and marks both items `returned`. | `app/agents/handoff.py`, `app/routes/handoff.py` |
| **Agentic workflow** | `Orchestrator` coordinates `Intake -> Matcher -> Notifier -> Verifier -> Handoff` and logs timed `AgentEvent` records at every step. | `app/orchestrator.py`, `app/services/events.py` |

---

## How This Project Scores on Each Judging Parameter

### 1. Code Quality
- **Typed, modular architecture:** Strict separation of concerns across `app/models.py` (SQLAlchemy 2.x), `app/schemas.py` (Pydantic v2), `app/services/` (Gemini, Geo, Images, Events), `app/agents/` (Intake, Matcher, Verifier, Notifier, Handoff), and `app/routes/`.
- **Small, single-purpose modules:** the AI layer is split into `gemini.py` (live client: retries, caching, honest status), `mock_ai.py` (deterministic offline fallbacks), `ai_schemas.py` (shared response contracts and normalizers), `text_safety.py` (sanitizing and redaction) and `structured_logging.py` (one Cloud Logging JSON formatter). The frontend is one file per view in `static/js/views/`, with `static/js/app.js` reduced to the hash router.
- **Consistent FastAPI style:** every route declares dependencies with `Annotated` and the shared `DbSession` / `CurrentUser` aliases (`app/dependencies.py`).
- **Enforced, not just claimed:** `ruff check` (pycodestyle, pyflakes, isort, bugbear, pyupgrade, simplify) and `ruff format --check` report zero findings, configured in `pyproject.toml`; GitHub Actions (`.github/workflows/ci.yml`) runs lint, format check and the full test suite, including the browser accessibility audit, on every push.
- **Contract-driven design:** Single source of truth in `docs/CONTRACT.md` with type hints and docstrings on all public classes and functions.

### 2. Security
- **Strict Content-Security-Policy:** `app/main.py` (and `vercel.json` for the static frontend) sends a CSP with no inline or eval'd scripts, only the third parties the UI uses (Google Fonts, Google Identity Services, Maps embed, pinned jsQR), `object-src 'none'` and `frame-ancestors 'none'`, plus `Permissions-Policy` (camera only for this origin) and HSTS on Vercel. Tested in `tests/test_security.py` and enforced in the browser audit.
- **Google Sign-In (verified server-side):** `app/services/auth.py` verifies Google ID tokens (signature, audience, expiry, `email_verified`) with `google-auth`; the verified email is the only identity used to report, claim, answer, view the unblurred photo, or read an inbox, so nobody can act as someone else's contact. Browsing stays public.
- **Zero-leak privacy boundary:** `ItemPublic` (`app/schemas.py`) excludes `private_attrs`, `image_path`, `reporter_contact`, and embeddings; `app/services/images.py` blurs and watermarks `found` photos; `/api/claims/{id}/image` gates the original photo behind `Claim.status == "approved"` (`app/routes/claims.py`).
- **Upload & input hardening:** `app/services/images.py` validates true JPEG/PNG/WEBP magic bytes, enforces an `8 MB` cap, and strips all EXIF/GPS metadata; `app/routes/items.py` sanitizes HTML/script markup and enforces length bounds.
- **Anti-fraud & rate limiting:** `app/services/events.py` (`SlidingWindowRateLimiter`) enforces `429` rate limits on `POST /api/claims/{id}/answers` (`app/routes/claims.py`) and `POST /api/handoff/verify` (`app/routes/handoff.py`), while `VerifierAgent` (`app/agents/verifier.py`) enforces 3-attempt lockouts, self-claim blocks, and multi-claimant flagging.

### 3. Efficiency
- **Single-pass embedding:** `IntakeAgent` (`app/agents/intake.py`) computes `image_emb` and `text_emb` once on intake and stores them in SQLite; list, detail, and match queries never re-invoke `embed_text`.
- **Bounded queries & image compression:** `app/routes/items.py` caps pagination at `MAX_PAGE_LIMIT = 50`; `app/routes/events.py` caps event queries at `200`; `app/services/images.py` resizes uploads to `<= 1024px` JPEG q80.

### 4. Testing
- **46 automated pytest tests** (`tests/`) running deterministically in Mock Mode with isolated per-test SQLite databases (`tests/conftest.py`):
  - `tests/test_scoring.py` (6 tests): formula weights, gates, geo & time decay.
  - `tests/test_privacy.py` (1 thorough test): sentinel leak checks across all public endpoints.
  - `tests/test_security.py` (7 tests): magic bytes, 8 MB limit, EXIF/GPS stripping, `429` rate limits, handoff alphabet, XSS/length sanitization, zero-leak API key/contact checks.
  - `tests/test_efficiency.py` (3 tests): embedding call caching, item limit `<= 50`, event cap `<= 200`.
  - `tests/test_verification.py` (4 tests), `tests/test_handoff.py` (3 tests), `tests/test_workflow.py` (1 E2E test), `tests/test_accessibility.py` (1 HTML landmark/ARIA audit), `tests/test_health.py` (2 tests: honest `live`/`degraded`/`mock` Gemini status), `tests/test_auth.py` (6 tests: required photo, sign-in enforcement, forged/unverified tokens, identity override, claim ownership), `tests/test_a11y_browser.py` (11 tests: axe-core WCAG 2.1 A/AA audit of every rendered route in headless Chromium, which also fails on any CSP-blocked resource, plus a rapid-navigation regression test).

### 5. Accessibility
- **Automated WCAG 2.1 AA audit in a real browser:** `tests/test_a11y_browser.py` boots the app, seeds data, and runs axe-core (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) on all 10 JS-rendered routes (dashboard, browse, both report forms, item details, claim, inbox, security desk, agent activity): **0 violations**. The audit caught and we fixed label-in-name mismatches (WCAG 2.5.3) and a duplicate tab stop on every case card.
- **Camera & dialogs:** the camera viewfinder opens in the same focus-trapped, Escape-closable modal as the rest of the app, and stops the camera stream when closed.
- **Semantic HTML & ARIA:** `static/index.html` declares `<html lang="en">`, a skip link (`#main-content`), a single `<main>` landmark, `aria-live="polite"` regions (`#nav-unread-badge`, `#toast-root`), `aria-label` on icon-only buttons, and zero positive `tabindex` values—verified by `tests/test_accessibility.py`.
- **Frontend UX:** `static/css/style.css` and the view modules in `static/js/views/` provide keyboard-accessible navigation, focus-visible styles, and responsive layouts without build-tool overhead.

### 6. Alignment (Lost & Found Problem Statement)
- Covers every clause of the problem statement end-to-end: multimodal matching (images, descriptions, timestamps, campus locations), autonomous match identification, 3-question ownership verification, multi-channel in-app notifications, single-use QR handoff, and a live `AgentEvent` audit timeline (`app/orchestrator.py`).

### 7. Google Services

See [Google Cloud & AI services used](#google-cloud--ai-services-used) below.

---

## Google Cloud & AI services used

| Google Cloud / AI Service | Role in Architecture | Where Used |
| :--- | :--- | :--- |
| **Gemini API (`google-genai`)** | Vision captioning, structured `public_attrs`/`private_attrs` extraction, `gemini-embedding-001` vectors, answer grading, and match explanations; live status exposed as `gemini_status` on `/health` | `app/services/gemini.py`, `app/config.py` |
| **Google Cloud Run** | Hosts the live demo (`asia-south1`, non-root container on `$PORT`, always-warm single instance) | `Dockerfile`, `app/main.py` |
| **Google Secret Manager** | `GEMINI_API_KEY` injected at runtime with `--set-secrets`; never baked into the image or repo | `Dockerfile`, `app/config.py` |
| **Cloud Logging (Structured JSON)** | Single-line JSON logs with `severity`, `agent`, `action`, `item_id`, `claim_id`, parsed natively by Cloud Logging | `app/services/structured_logging.py` (`CloudRunJsonFormatter`, with secret/PII redaction) |
| **Cloud Build + Artifact Registry** | Source-based container builds via `gcloud run deploy --source .`; image stored in Artifact Registry | `Dockerfile`, `.dockerignore` |
| **Google Identity Services (Sign in with Google)** | Official Google button + ID tokens in the browser; tokens verified on the server with `google-auth` | `static/js/auth.js`, `app/services/auth.py`, `app/routes/auth.py` |
| **Google Maps Embed** | Interactive campus location map embed on item detail views | `static/js/views/item-detail.js` |
| **Google Antigravity** | Parallel multi-agent engineering workflow (`Agent 0` + `A/B/C/D` under `docs/CONTRACT.md`) | `AGENTS.md`, `docs/CONTRACT.md` |

---

## Agent Roster

| Agent | Responsibility | Inputs | Outputs | File |
| :--- | :--- | :--- | :--- | :--- |
| **Orchestrator** | Coordinates end-to-end lifecycle hooks (`on_item_reported`, `on_claim_started`, `on_answers_submitted`, `on_handoff_verified`). | DB session, `Item` / `Claim` / `code` | Updated DB state, `Match` list, `AgentEvent` logs | `app/orchestrator.py` |
| **IntakeAgent** | Classifies category, splits `public_attrs` vs. `private_attrs`, creates visual caption and embeddings. | `Item`, optional `image_bytes` | Enriched `Item` with embeddings & attributes | `app/agents/intake.py` |
| **MatcherAgent** | Evaluates opposite-type items with hard gates and 4-signal weighted scoring; explains top matches. | `Item` | Persisted `Match` rows (`>= 0.50`) | `app/agents/matcher.py` |
| **VerifierAgent** | Generates 3 secret-attribute quiz questions, grades answers (`0..1`), enforces 3-attempt lock & multi-claimant flagging. | `Claim`, `Item.private_attrs`, `answers` | Questions, score, reasoning, `Claim.status` | `app/agents/verifier.py` |
| **NotifierAgent** | Emits in-app notifications for matches, claims, verification outcomes, flags, and returns. | `recipient_contact`, `Item`, `kind` | Persisted `Notification` rows | `app/agents/notifier.py` |
| **HandoffAgent** | Issues unique `LF-XXXXXX` codes + QR PNG base64; redeems codes once and marks items `returned`. | Approved `Claim` or `code` | Handoff pass, updated `Item.status = "returned"` | `app/agents/handoff.py` |

---

## Architecture & Workflow Diagrams

### System Architecture

```mermaid
flowchart LR
    UI["Vanilla HTML/CSS/JS Frontend (static/)"] -->|REST + Multipart| API["FastAPI Routes (app/routes/)"]
    API --> ORCH["Orchestrator (app/orchestrator.py)"]
    ORCH --> INTAKE["IntakeAgent"]
    ORCH --> MATCHER["MatcherAgent"]
    ORCH --> VERIFIER["VerifierAgent"]
    ORCH --> NOTIFIER["NotifierAgent"]
    ORCH --> HANDOFF["HandoffAgent"]
    INTAKE --> GEMINI["Gemini / Mock Service"]
    INTAKE --> IMG["Pillow Image Service"]
    MATCHER --> GEO["Campus Geo Service"]
    ORCH --> EVENTS["AgentEvent Logger"]
    API --> DB["SQLite + SQLAlchemy 2.x (data/app.db)"]
```

### Full Recovery Sequence

```mermaid
sequenceDiagram
    actor Loser
    actor Finder
    participant API as FastAPI + Orchestrator
    participant Agents as Intake / Matcher / Verifier / Handoff
    participant Desk as Security Desk

    Loser->>API: POST /api/items (lost + photo)
    API->>Agents: IntakeAgent -> MatcherAgent
    Finder->>API: POST /api/items (found + photo + private details)
    API->>Agents: IntakeAgent (blur photo, split private_attrs) -> MatcherAgent
    Agents-->>Loser: NotifierAgent: match_found (>= 0.65)
    Loser->>API: POST /api/claims (found_item_id)
    API->>Agents: VerifierAgent generates 3 questions
    Agents-->>Finder: NotifierAgent: claim_received
    Loser->>API: POST /api/claims/{id}/answers (3 answers)
    API->>Agents: VerifierAgent grades (>= 0.70 approved) -> HandoffAgent issues QR + code
    Agents-->>Loser: Handoff pass (code + QR) + unblurred photo unlocked
    Loser->>Desk: Presents QR / handoff code
    Desk->>API: POST /api/handoff/verify {code}
    API->>Agents: HandoffAgent redeems code -> both items marked "returned"
```

---

## Matching Formula

`MatcherAgent.score_pair(lost, found)` applies **two hard gates** before computing a weighted sum:

1. **Category Gate:** `lost.category == found.category` (if false: `category_gate = False`, `total_score = 0.0`).
2. **Temporal Causality Gate:** `found.occurred_at >= lost.occurred_at - 2 hours` (if false: `time_score = 0.0`, `total_score = 0.0`).

When both gates pass:

$$\text{total\_score} = 0.35 \cdot S_{\text{image}} + 0.30 \cdot S_{\text{text}} + 0.20 \cdot S_{\text{location}} + 0.15 \cdot S_{\text{time}}$$

- **$S_{\text{image}}$ (`0.35`):** Cosine similarity between `image_emb` vectors (embeddings of Gemini's visual caption; deterministic hash-vector fallback in mock mode).
- **$S_{\text{text}}$ (`0.30`):** Cosine similarity between `text_emb` vectors of `title + description + public_attrs`.
- **$S_{\text{location}}$ (`0.20`):** `1.0` if `location_name` matches; otherwise `exp(-distance_km / 0.5)`.
- **$S_{\text{time}}$ (`0.15`):** `exp(-days_between / 7)`.
- **Action Thresholds:** Persist matches at `total_score >= 0.50`; notify both parties at `total_score >= 0.65`.

---

## Ownership Verification & Anti-Fraud

- **Hidden Details (`private_attrs`):** Serial numbers, stickers, engravings, and inside-pocket contents are extracted at intake and stored separately from `public_attrs`.
- **Blurred Found Photos:** Public feeds serve `/media/public/{file}` (Gaussian blur + watermark for `found` items). The original photo at `/api/claims/{id}/image` stays locked (`403 Forbidden`) until `Claim.status == "approved"`.
- **Attempt Limits:** Claimants get at most **3 attempts** (`MAX_CLAIM_ATTEMPTS = 3`). A 3rd failed grading locks the claim (`status = "locked"`) and blocks further submissions.
- **Self-Claim Prevention:** The reporter of a `found` item cannot open a claim on their own report.
- **Multi-Claimant Flagging:** If 2 or more distinct claimants open active claims on the same `found` item, `item.status` becomes `"flagged"` for security desk review.
- **Single-Use Handoff Codes:** Each approved claim receives one unique `handoff_code` (`handoff_used = False`). Redeeming it marks `handoff_used = True` and rejects any replay with `409 Conflict`.

---

## Privacy by Design

Public endpoints serialize items strictly through `ItemPublic` (`app/schemas.py`), which omits `private_attrs`, `image_path`, `reporter_contact`, `image_emb`, and `text_emb`. Claim answers are never returned by public endpoints.

This guarantee is verified end-to-end by **`tests/test_privacy.py`**, which plants sentinel secrets in `private_attrs`, `reporter_contact`, `image_path`, and `claim.answers`, then asserts that **zero** sentinel strings appear in `/api/items`, `/api/items/{id}`, `/api/items/{id}/matches`, `/api/my/items`, `/api/events`, `/api/events/recent`, `/api/stats`, or `/api/notifications`.

---

## Tech Stack & Built with Google Antigravity

| Layer | Choice | Why |
| :--- | :--- | :--- |
| **API** | FastAPI + Pydantic v2 | Async-ready, automatic OpenAPI docs, strict schema-level privacy filtering |
| **Database** | SQLAlchemy 2.x + SQLite | Zero-ops embedded persistence (`data/app.db`) with clean relational modeling |
| **AI** | `google-genai` SDK + Mock Mode | Gemini Flash for vision/extraction/grading and `gemini-embedding-001` for vectors, with deterministic offline fallback |
| **Media & QR** | Pillow + `qrcode[pil]` | Lightweight image resizing, blurring/watermarking, and QR code generation |
| **Frontend** | Vanilla HTML/CSS/JS (`static/`) | Zero build step, instant serving by FastAPI |
| **Deployment** | Docker + Google Cloud Run | Single-container deployment reading `$PORT` |

### Built with Google Antigravity

This repository was engineered using **Google Antigravity's parallel multi-agent workflow** governed by a shared single-source-of-truth contract (`docs/CONTRACT.md`) and strict file ownership (`AGENTS.md`):
- **Agent 0 (Architect):** Authored `docs/CONTRACT.md`, `app/config.py`, `app/db.py`, `app/models.py`, `app/schemas.py`, and `app/main.py`.
- **Agent A (Intake & Matching):** Built `app/services/` (`gemini.py`, `geo.py`, `images.py`), `app/agents/` (`intake.py`, `matcher.py`), and `app/routes/` (`items.py`, `locations.py`).
- **Agent B (Verification, Handoff & Orchestration):** Built `app/orchestrator.py`, `app/services/events.py`, `app/agents/` (`verifier.py`, `notifier.py`, `handoff.py`), and claim/notification/handoff/event/stats routes.
- **Agent C (Frontend):** Built the vanilla HTML/CSS/JS UI in `static/`.
- **Agent D (QA, Seeding, Docs & Infra):** Built `tests/`, `seed.py`, `seed_images/`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DEMO_SCRIPT.md`, `Dockerfile`, `.dockerignore`, and `Makefile`.

---

## Quickstart (3 Commands, Works Offline in Mock Mode)

```bash
pip install -r requirements-dev.txt
python seed.py
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000` in your browser. No `GEMINI_API_KEY` is required—when unset, the app automatically runs in deterministic **Mock Mode**.

### Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | `""` | Google Gemini API key; if empty, `MOCK_MODE` auto-enables |
| `GOOGLE_CLIENT_ID` | `""` | OAuth 2.0 Web client ID; when set, Google Sign-In is required to report, claim and read the inbox |
| `MOCK_MODE` | Auto (`true` if no key) | Force deterministic offline AI responses (`true` / `false`) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model used for vision, extraction, grading, and explanations |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Gemini embedding model for semantic similarity |
| `DATABASE_URL` | `sqlite:///data/app.db` | SQLAlchemy database connection URL |
| `MEDIA_DIR` | `data/media` | Directory for `private/` and `public/` uploaded images |
| `PORT` | `8080` | HTTP port (automatically injected by Google Cloud Run) |

### Running Tests & Seeding

```bash
ruff check . && ruff format --check .  # lint + formatting (zero findings)
python -m playwright install chromium   # once, for the browser accessibility audit
pytest -v          # Runs all unit, privacy, security, auth, workflow and axe-core accessibility tests in Mock Mode
python seed.py     # Resets DB, seeds 12 campus items from seed_images/, prints match table + pair/decoy checks
```

**Photo credits:** the seed photos are free Unsplash photos; photographers and links are listed in [docs/CREDITS.md](docs/CREDITS.md).

### Deploy to Google Cloud Run (with Secret Manager)

```bash
# Store GEMINI_API_KEY once in Secret Manager
printf '%s' "your_api_key_here" | gcloud secrets create gemini-api-key --data-file=-

# Build via Cloud Build and deploy to Cloud Run
gcloud run deploy lost-and-found-detective \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest \
  --min-instances 1 --max-instances 1 \
  --memory 1Gi
```

- The container runs as a non-root user, listens on `$PORT`, and runs `python seed.py --if-empty` on boot so a fresh instance always has the demo campus data.
- `--max-instances 1` is deliberate: SQLite lives on the instance, so a single always-warm instance keeps every visitor on the same data. Swapping `DATABASE_URL` to Cloud SQL lifts this limit.
- Add `--set-env-vars GOOGLE_CLIENT_ID=<client-id>.apps.googleusercontent.com` to turn on Google Sign-In (the client ID is public; list the Vercel, Cloud Run and `http://localhost:8000` origins as Authorized JavaScript origins).
- `GET /health` reports `gemini_status`: `live` (Gemini calls succeeding), `degraded` (key set but the last call fell back, e.g. quota exhausted), or `mock` (no key).

### Deploy the frontend to Vercel

`vercel.json` serves `static/` and rewrites `/api/*`, `/media/*`, `/health`, `/docs` and `/openapi.json` to the Cloud Run service, so the browser sees a single origin (no CORS) and the Gemini key never leaves Google Cloud. Photos are downscaled in the browser before upload to stay under proxy body limits.

```bash
vercel deploy --prod
```

---

## Limitations & Future Work

- **Identity:** Google Sign-In is required in production. When `GOOGLE_CLIENT_ID` is unset (local dev, offline Mock Mode, tests) the app falls back to typed name + contact so it still runs end to end without Google. Restricting sign-in to the campus Google Workspace domain is a one-line `hd` check.
- **Hosting split:** Vercel serves the static frontend and proxies the API to a single Cloud Run instance, so data lives in one SQLite database; Cloud SQL would allow horizontal scaling.
- **In-App Notifications:** Notifications are persisted in SQLite and polled by the UI; future versions will integrate SMTP email and WhatsApp Business webhooks.
- **Native Multimodal Embeddings:** `image_emb` currently embeds Gemini's structured visual caption; future work can swap in direct image-text multimodal embeddings (e.g., CLIP / multimodal embedding API).
- **Multi-Campus Support:** Campus locations are currently scoped to S-VYASA / NIAT Bengaluru (`12` spots) and can be tenant-partitioned per university.
