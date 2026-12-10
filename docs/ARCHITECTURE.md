# Architecture — Lost & Found Detective

## 1. Design Goals

1. **Privacy-by-Design:** Found-item photos are blurred in public feeds, and identifying `private_attrs` (stickers, serial numbers, engravings, pocket contents) are never serialized into public API schemas.
2. **Autonomous Agentic Pipeline:** Every user action triggers an explicit multi-agent workflow (`Orchestrator`) that records timed `AgentEvent` rows for full observability.
3. **Zero-Key Determinism (Mock Mode):** Every Gemini vision, extraction, embedding, grading, and explanation call has a deterministic offline fallback when `GEMINI_API_KEY` is unset or `MOCK_MODE=true`.
4. **Zero-Build Deployment:** FastAPI serves both the REST API and the vanilla HTML/CSS/JS frontend from a single container on `$PORT`.

---

## 2. Data Model & Relationships

```
Item (lost | found)
 ├── lost_matches / found_matches -> Match (unique lost_item_id + found_item_id)
 ├── claims_as_found / claims_as_lost -> Claim (questions[3], answers[3], handoff_code)
 ├── notifications -> Notification (recipient_contact, kind, read)
 └── events -> AgentEvent (agent, action, detail, duration_ms)
```

Key invariants:
- `Match` enforces `UniqueConstraint("lost_item_id", "found_item_id")`.
- `Claim.handoff_code` is globally unique and single-use (`handoff_used: bool`).
- `ItemPublic` (`app/schemas.py`) is the **only** item serializer used on public routes; it explicitly copies safe fields and converts `public_image_path` to `/media/public/{filename}`.

---

## 3. Agentic Orchestration (`app/orchestrator.py`)

| Trigger | Pipeline | Side Effects |
| :--- | :--- | :--- |
| `on_item_reported(db, item)` | `IntakeAgent.process` → `MatcherAgent.find_matches` → `NotifierAgent.notify_matches` | Extracts `public_attrs`/`private_attrs`, computes embeddings, persists matches `>= 0.50`, notifies `>= 0.65`. |
| `on_claim_started(db, claim)` | `VerifierAgent.generate_questions` → `NotifierAgent` (`claim_received`) | Generates 3 non-leaking questions from `private_attrs`; flags item if `>= 2` active claimants exist. |
| `on_answers_submitted(db, claim, answers)` | `VerifierAgent.grade` → (`HandoffAgent.issue` + `NotifierAgent`) or (`NotifierAgent` failed/locked) | Approves `>= 0.70`, issues unique `LF-XXXXXX` code + QR PNG, or increments attempts and locks at `3`. |
| `on_handoff_verified(db, code)` | `HandoffAgent.redeem` → `NotifierAgent` (`item_returned`) | Marks `handoff_used=True` and sets both found item and linked lost item to `status="returned"`. |

---

## 4. Matching & Geo-Temporal Math

- **Category Gate:** Exact match on normalized `category`; mismatch forces `category_gate = False` and `total_score = 0.0`.
- **Temporal Gate:** `found.occurred_at >= lost.occurred_at - 2 hours`; otherwise `time_score = 0.0` and `total_score = 0.0`.
- **Location Score (`app/services/geo.py`):** `1.0` if `location_name` matches (case-insensitive), else `exp(-haversine_km / 0.5)`.
- **Time Score:** `exp(-days_between / 7.0)`.
- **Total Score:** `0.35 * image_score + 0.30 * text_score + 0.20 * location_score + 0.15 * time_score`.

---

## 5. Media & Privacy Boundary

- Uploaded images are resized to max `1024px` and saved as JPEG (`quality=80`) under `MEDIA_DIR/private/`.
- For `found` items, a Gaussian-blurred + watermarked copy is written to `MEDIA_DIR/public/` and served at `/media/public/{filename}`.
- The original unblurred photo is accessible **only** at `GET /api/claims/{id}/image` when `Claim.status == "approved"`.

---

## 6. Cloud Run Deployment

- `Dockerfile` uses `python:3.12-slim`, runs as a non-root `appuser`, binds `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`, and seeds the database automatically on startup if `items` is empty.
- For production multi-instance scaling, swap `DATABASE_URL` to Cloud SQL (PostgreSQL) and `MEDIA_DIR` to a mounted Cloud Storage bucket.
