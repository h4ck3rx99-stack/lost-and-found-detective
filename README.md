# Lost & Found Detective

**Autonomous multi-agent Lost & Found platform that matches campus items across images, text, time, and location, verifies ownership with secret-attribute quizzes, and issues single-use QR handoff passes.**

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-4285F4?logo=google&logoColor=white)
![Google Antigravity](https://img.shields.io/badge/Built%20with-Google%20Antigravity-EA4335)
![Google Cloud Run](https://img.shields.io/badge/Deploy-Cloud%20Run-4285F4?logo=googlecloud&logoColor=white)

> **Live Demo:** _[Cloud Run URL Placeholder — deploy with `gcloud run deploy --source .`]_

### Screenshots

| Browse & Match Feed (Blurred Found Photos) | Ownership Quiz & QR Handoff Pass | Live Agent Activity Timeline |
| :---: | :---: | :---: |
| `![Browse Feed](docs/screenshots/browse_placeholder.png)` | `![Claim QR](docs/screenshots/claim_qr_placeholder.png)` | `![Agent Timeline](docs/screenshots/timeline_placeholder.png)` |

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
| **Images** | Uploads resized/compressed via Pillow (`max 1024px`, JPEG q80); `found` images blurred & watermarked for public display; Gemini generates visual captions & embeddings. | `app/services/images.py`, `app/services/gemini.py` |
| **Descriptions** | `IntakeAgent` extracts structured `public_attrs` vs. secret `private_attrs` and computes `text_emb` over title, description, and public attributes. | `app/agents/intake.py`, `app/services/gemini.py` |
| **Timestamps** | Hard gate rejects `found` items reported >2 hours before `lost`; `time_score` decays exponentially over days (`exp(-days / 7)`). | `app/agents/matcher.py` |
| **Locations** | 12 standardized S-VYASA / NIAT campus coordinates; `location_score` returns `1.0` for same spot or `exp(-distance_km / 0.5)` via Haversine distance. | `app/services/geo.py`, `app/routes/locations.py` |
| **Autonomously identify potential matches** | `MatcherAgent.find_matches` runs automatically on every new report, persists matches `>= 0.50`, and generates a one-sentence explanation. | `app/agents/matcher.py` |
| **Verify ownership through relevant questions** | `VerifierAgent` generates 3 non-leaking questions from `private_attrs` and grades claimant answers (`>= 0.70` to approve, max 3 attempts). | `app/agents/verifier.py`, `app/routes/claims.py` |
| **Notify users** | `NotifierAgent` creates persistent notifications (`match_found`, `claim_received`, `handoff_ready`, `verification_failed`, `item_returned`, `flagged`). | `app/agents/notifier.py`, `app/routes/notifications.py` |
| **Facilitate item recovery** | `HandoffAgent` issues unique single-use codes + QR PNGs on approval; `POST /api/handoff/verify` redeems the code and marks both items `returned`. | `app/agents/handoff.py`, `app/routes/handoff.py` |
| **Agentic workflow** | `Orchestrator` coordinates `Intake -> Matcher -> Notifier -> Verifier -> Handoff` and logs timed `AgentEvent` records at every step. | `app/orchestrator.py`, `app/services/events.py` |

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
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000` in your browser. No `GEMINI_API_KEY` is required—when unset, the app automatically runs in deterministic **Mock Mode**.

### Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | `""` | Google Gemini API key; if empty, `MOCK_MODE` auto-enables |
| `MOCK_MODE` | Auto (`true` if no key) | Force deterministic offline AI responses (`true` / `false`) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model used for vision, extraction, grading, and explanations |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Gemini embedding model for semantic similarity |
| `DATABASE_URL` | `sqlite:///data/app.db` | SQLAlchemy database connection URL |
| `MEDIA_DIR` | `data/media` | Directory for `private/` and `public/` uploaded images |
| `PORT` | `8000` | HTTP port (automatically injected by Google Cloud Run) |

### Running Tests & Seeding

```bash
pytest -v          # Runs all unit, privacy, verification, handoff, and workflow tests in Mock Mode
python seed.py     # Generates seed_images/, resets DB, seeds 12 campus items, prints match table
```

### Deploy to Google Cloud Run

```bash
gcloud run deploy lost-and-found-detective \
  --source . \
  --platform managed \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars MOCK_MODE=false,GEMINI_API_KEY=your_api_key_here
```

---

## Limitations & Future Work

- **Demo Identity:** Users are currently identified by `name` + `contact` without OAuth/SSO; campus Google Workspace SSO is planned for production.
- **In-App Notifications:** Notifications are persisted in SQLite and polled by the UI; future versions will integrate SMTP email and WhatsApp Business webhooks.
- **Native Multimodal Embeddings:** `image_emb` currently embeds Gemini's structured visual caption; future work can swap in direct image-text multimodal embeddings (e.g., CLIP / multimodal embedding API).
- **Multi-Campus Support:** Campus locations are currently scoped to S-VYASA / NIAT Bengaluru (`12` spots) and can be tenant-partitioned per university.
