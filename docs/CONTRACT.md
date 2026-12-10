# Backtrack — API & Agent Contract

> **Single Source of Truth** for Agents A, B, C, and D.
> All payloads are JSON unless explicitly noted (`multipart/form-data` for `POST /api/items`, binary image stream for `/media/public/{file}` and `/api/claims/{id}/image`).
> All errors return `{ "detail": "<message>" }` with standard HTTP status codes.

---

## 1. System Rules & Conventions

### Identity (Google Sign-In)
- When `GOOGLE_CLIENT_ID` is configured, personal endpoints require `Authorization: Bearer <Google ID token>`: `POST /api/items`, `GET /api/my/items`, `POST /api/claims`, `POST /api/claims/{id}/answers`, `GET /api/claims/{id}/image`, `GET /api/notifications`, `POST /api/notifications/{id}/read`. Missing/invalid tokens get `401`; acting on another account's claim gets `403`.
- The verified Google email and name replace any `reporter_*` / `claimant_*` / `contact` values sent by the client.
- When `GOOGLE_CLIENT_ID` is unset (local dev, Mock Mode, tests), the typed `name` + `contact` are used instead.
- `GET /api/auth/config` -> `{google_sign_in: bool, google_client_id: str | null}`; `GET /api/auth/me` -> `{email, name, picture}` for the bearer token.

### Privacy Rules (Enforced & Tested)
- `private_attrs`, raw `image_path` of items, `reporter_contact`, `claimant_contact` (outside personal views), raw embedding vectors (`image_emb`, `text_emb`), and `claim.answers` are **NEVER** returned by any public or list endpoint (`GET /api/items`, `GET /api/items/{id}`, `GET /api/items/{id}/matches`, `POST /api/items`, `POST /api/handoff/verify`).
- Public endpoints always serialize items using `ItemPublic`, which exposes `public_image_url` (`/media/public/{filename}`) — **blurred + watermarked** for `found` items and unblurred for `lost` items.
- The original unblurred photo of a `found` item is served **only** via `GET /api/claims/{id}/image` after `Claim.status == "approved"`.

### Allowed Enumerations
- **Item `type`**: `"lost"`, `"found"`
- **Item `category`**: `"bottle"`, `"id_card"`, `"earphones"`, `"charger"`, `"calculator"`, `"bag"`, `"keys"`, `"umbrella"`, `"phone"`, `"wallet"`, `"laptop"`, `"stationery"`, `"clothing"`, `"jewellery"`, `"other"`
- **Item `status`**: `"open"`, `"matched"`, `"claim_pending"`, `"returned"`, `"flagged"`
- **Claim `status`**: `"pending"`, `"approved"`, `"rejected"`, `"locked"`
- **Notification `kind`**: `"match_found"`, `"claim_received"`, `"verification_passed"`, `"verification_failed"`, `"handoff_ready"`, `"item_returned"`, `"flagged"`
- **AgentEvent `agent`**: `"IntakeAgent"`, `"MatcherAgent"`, `"VerifierAgent"`, `"NotifierAgent"`, `"HandoffAgent"`, `"Orchestrator"`

### Thresholds & Scoring Constants (`app/config.py`)
- `MATCH_SAVE_THRESHOLD = 0.50`
- `MATCH_NOTIFY_THRESHOLD = 0.65`
- `VERIFY_THRESHOLD = 0.70`
- `MAX_CLAIM_ATTEMPTS = 3`

---

## 2. Endpoints

### `GET /health`
Service liveness and configuration check.

- **Response `200 OK`**:
```json
{
  "status": "ok",
  "mock_mode": true,
  "gemini_status": "mock",
  "app_name": "Backtrack",
  "version": "0.1.0"
}
```

---

### `GET /api/locations`
Return the 12 standardized S-VYASA / NIAT campus spots.

- **Response `200 OK`**:
```json
[
  { "name": "Main Gate", "lat": 12.9792, "lng": 77.6584 },
  { "name": "Library", "lat": 12.9804, "lng": 77.6601 }
]
```

---

### `POST /api/items`
Report a new lost or found item. Saves the required photo, runs intake extraction & embeddings, runs matching, and notifies high-confidence matches.

- **Content-Type**: `multipart/form-data`
- **Form Fields**:
  - `type` (string, required): `"lost"` or `"found"`
  - `title` (string, required): short item title
  - `description` (string, required): free-text description (for found items, may include unique markings; intake separates safe public attrs from secret private attrs)
  - `location_name` (string, required): campus spot name (or custom label if `lat`/`lng` supplied)
  - `lat` (float, optional): defaults from `CAMPUS_LOCATIONS` lookup when omitted
  - `lng` (float, optional): defaults from `CAMPUS_LOCATIONS` lookup when omitted
  - `occurred_at` (string, required): ISO-8601 datetime (e.g. `"2026-12-10T09:30:00Z"` or `"2026-12-10T09:30:00+05:30"`)
  - `reporter_name` (string): required unless signed in with Google (then taken from the token)
  - `reporter_contact` (string): email or phone; required unless signed in with Google
  - `image` (file, **required**): JPEG, PNG, or WEBP up to 8 MB; missing image -> `422`
- **Response `201 Created`**:
```json
{
  "item": {
    "id": 2,
    "type": "found",
    "title": "Blue Steel Water Bottle",
    "description": "Found near reading room table 4.",
    "category": "bottle",
    "public_attrs": {
      "color": "blue",
      "brand": "Milton",
      "material": "stainless steel",
      "size": "1L",
      "condition": "good",
      "distinguishing_summary_safe": "Blue insulated stainless steel bottle"
    },
    "visual_caption": "A blue stainless steel bottle photographed on a wooden desk.",
    "public_image_url": "/media/public/7c9e6679-7425-40de-944b-e07fc1f90ae7.jpg",
    "location_name": "Library",
    "lat": 12.9804,
    "lng": 77.6601,
    "occurred_at": "2026-12-10T05:30:00Z",
    "reporter_name": "Aarav",
    "status": "matched",
    "created_at": "2026-12-10T05:35:00Z"
  },
  "matches": [
    {
      "id": 1,
      "lost_item_id": 1,
      "found_item_id": 2,
      "total_score": 0.84,
      "image_score": 0.79,
      "text_score": 0.86,
      "location_score": 1.0,
      "time_score": 0.98,
      "category_gate": true,
      "explanation": "Strong match driven by campus location proximity and matching item description.",
      "created_at": "2026-12-10T05:35:00Z",
      "lost_item": { "...": "ItemPublic" },
      "found_item": { "...": "ItemPublic" }
    }
  ]
}
```
- **Error Responses**:
  - `400 Bad Request`: invalid `type`, invalid `occurred_at`, unknown location without `lat`/`lng`, unsupported/corrupt image, or image > 8 MB.
  - `422 Unprocessable Entity`: missing required form fields.

---

### `GET /api/items`
List public items sorted by `created_at DESC`.

- **Query Params** (all optional):
  - `type`: `"lost"` | `"found"`
  - `category`: category enum value
  - `location`: exact or substring match on `location_name`
  - `status`: `"open"` | `"matched"` | `"claim_pending"` | `"returned"` | `"flagged"`
  - `q`: case-insensitive substring query searched across `title`, `description`, and serialized `public_attrs`
- **Response `200 OK`**: `ItemPublic[]`

---

### `GET /api/items/{id}`
Retrieve a single public item record.

- **Response `200 OK`**: `ItemPublic`
- **Error Responses**: `404 Not Found` (`{ "detail": "Item not found" }`)

---

### `GET /api/items/{id}/matches`
Retrieve persisted matches for an item ordered by `total_score DESC`.

- **Response `200 OK`**: `MatchOut[]` (each containing nested `lost_item` and `found_item` `ItemPublic` objects)
- **Error Responses**: `404 Not Found` (`{ "detail": "Item not found" }`)

---

### `GET /api/my/items`
List items reported by a specific contact (for user dashboard). Still returns `ItemPublic[]` to preserve privacy boundaries across endpoints.

- **Query Params**:
  - `contact` (string, required)
- **Response `200 OK`**: `ItemPublic[]`
- **Error Responses**: `400 Bad Request` / `422 Unprocessable Entity` if `contact` is empty/missing.

---

### `POST /api/claims`
Initiate an ownership verification claim against a `found` item.

- **Request Body (`application/json`)**:
```json
{
  "found_item_id": 2,
  "lost_item_id": 1,
  "claimant_name": "Diya",
  "claimant_contact": "diya@svyasa.edu.in"
}
```
- **Business Rules**:
  - Target item must exist (`404`) and have `type == "found"` (`400`).
  - Target item cannot already be `"returned"` (`409`).
  - Reporter cannot claim their own found item (`claimant_contact == found_item.reporter_contact` -> `403` or `400`).
  - Existing locked claim for same claimant + item -> `423` / `403`.
  - If `>= 2` distinct claimants have `pending` or `approved` claims on the same item, mark item `status = "flagged"`, notify finder/security desk, and log `AgentEvent`.
- **Response `201 Created`**:
```json
{
  "claim_id": 1,
  "found_item_id": 2,
  "status": "pending",
  "questions": [
    "Are there any stickers on the item, and what do they depict?",
    "Is there a name or initials written or engraved anywhere?",
    "Describe any scratches, dents, or unique marks."
  ]
}
```
- **Error Responses**: `400`, `403`, `404`, `409`, `423`.

---

### `POST /api/claims/{id}/answers`
Submit 3 answers for an active claim.

- **Request Body (`application/json`)**:
```json
{
  "answers": [
    "A round NASA sticker near the base",
    "Initials D.K. scratched on the cap",
    "Small dent on the bottom rim"
  ]
}
```
- **Business Rules**:
  - Exactly 3 answers required (`422` otherwise).
  - Locked or already approved claims reject further submissions (`409` / `423`).
  - Increments `attempts`. Mean score `>= 0.70` -> `status = "approved"`, generates unique `handoff_code` + QR PNG base64, sets item status appropriately, notifies both parties.
  - If `score < 0.70` and `attempts >= MAX_CLAIM_ATTEMPTS (3)` -> `status = "locked"`, notifies claimant, logs `AgentEvent`.
  - Otherwise `status = "rejected"` (can retry until `attempts_left == 0`).
- **Response `200 OK`** (approved):
```json
{
  "claim_id": 1,
  "status": "approved",
  "score": 0.91,
  "reasoning": "All three identifying details match the recorded private attributes.",
  "attempts_left": 2,
  "handoff": {
    "code": "LF-849201",
    "qr_png_base64": "iVBORw0KGgoAAAANSUhEUgAA..."
  }
}
```
- **Response `200 OK`** (rejected/locked):
```json
{
  "claim_id": 1,
  "status": "rejected",
  "score": 0.35,
  "reasoning": "Sticker and engraving details did not match.",
  "attempts_left": 2,
  "handoff": null
}
```
- **Error Responses**: `404`, `409`, `422`, `423`.

---

### `GET /api/claims/{id}/image`
Serve the original unblurred private photo of the claimed found item **only after** `Claim.status == "approved"`.

- **Response `200 OK`**: `image/jpeg` binary file response.
- **Error Responses**:
  - `403 Forbidden`: claim not approved.
  - `404 Not Found`: claim or original image not found.

---

### `GET /api/notifications`
Fetch notifications for a contact, ordered newest first.

- **Query Params**:
  - `contact` (string, required)
- **Response `200 OK`**:
```json
[
  {
    "id": 1,
    "recipient_contact": "diya@svyasa.edu.in",
    "item_id": 2,
    "kind": "match_found",
    "title": "Potential match found (84%)",
    "body": "A blue bottle found at Library matches your lost report.",
    "read": false,
    "created_at": "2026-12-10T05:35:00Z"
  }
]
```

---

### `POST /api/notifications/{id}/read`
Mark a notification as read.

- **Response `200 OK`**: `{ "ok": true }`
- **Error Responses**: `404 Not Found`

---

### `POST /api/handoff/verify`
Verify and redeem a handoff code at the security desk, marking the found item (and linked lost item, if any) as `"returned"`.

- **Request Body (`application/json`)**:
```json
{
  "code": "LF-849201"
}
```
- **Response `200 OK`**:
```json
{
  "ok": true,
  "item": { "...": "ItemPublic with status='returned'" },
  "message": "Handoff verified. Item marked as returned."
}
```
- **Error Responses**:
  - `404 Not Found`: unknown handoff code.
  - `409 Conflict`: handoff code already redeemed (`handoff_used == true`) or claim not approved.

---

### `GET /api/events`
Query agent timeline events filtered by `item_id` and/or `claim_id`.

- **Query Params**:
  - `item_id` (int, optional)
  - `claim_id` (int, optional)
  - `limit` (int, optional, default `50`, `1..200`)
- **Response `200 OK`**: `AgentEventOut[]` (ordered newest first).

---

### `GET /api/events/recent`
Return the most recent agent events globally.

- **Query Params**:
  - `limit` (int, optional, default `50`, `1..200`)
- **Response `200 OK`**: `AgentEventOut[]`

---

### `GET /api/stats`
Aggregate platform metrics.

- **Response `200 OK`**:
```json
{
  "lost_open": 4,
  "found_open": 3,
  "matches": 5,
  "returned": 2,
  "avg_match_score": 0.78,
  "recovery_rate": 0.22
}
```

---

### Static & Public Media Mounts
- `GET /` -> `static/index.html`
- `GET /static/{path}` -> frontend CSS/JS/assets
- `GET /media/public/{file}` -> public item image (blurred + watermarked for `found` items)

---

## 3. Inter-Agent Python Interfaces

### Agent A Exports (used by Agent B & tests)
- `app.services.gemini.gemini_service`:
  - `extract_attributes(image_bytes: bytes | None, title: str, description: str) -> dict`
  - `embed_text(text: str) -> list[float]`
  - `generate_questions(private_attrs: dict, category: str) -> list[str]`
  - `grade_answers(questions: list[str], answers: list[str], private_attrs: dict) -> dict`
  - `explain_match(lost_summary: str, found_summary: str, scores: dict) -> str`
- `app.agents.intake.IntakeAgent.process(db: Session, item: Item, image_bytes: bytes | None = None) -> Item`
- `app.agents.matcher.MatcherAgent.find_matches(db: Session, item: Item) -> list[Match]`
- `app.agents.matcher.score_pair(lost: Item, found: Item) -> ScoreBreakdown`

### Agent B Exports (called by Agent A)
- `app.services.events.log_event(db: Session, agent: str, action: str, detail: dict, item_id: int | None = None, claim_id: int | None = None, duration_ms: int | None = None) -> AgentEvent`
- `app.orchestrator.Orchestrator.on_item_reported(db: Session, item: Item) -> list[Match]`
