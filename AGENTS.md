\# PROJECT: Backtrack (campus lost \& found)

Hackathon: PromptWars x NIAT-SVYASA (Hack2skill). An AI ranks the submission by reading the public GitHub repo, so code clarity, README, tests and clear requirement coverage matter as much as features.



\## Problem statement (verbatim intent)

Develop an AI-powered Lost \& Found platform that intelligently matches lost and found items using images, descriptions, timestamps, and locations. The system should autonomously identify potential matches, verify ownership through relevant questions, notify users, and facilitate item recovery through an agentic workflow.



\## Setting

A college campus (S-VYASA / NIAT, Bengaluru). Students lose bottles, ID cards, earphones, chargers, calculators, bags, keys, umbrellas, phones, wallets. Today lost items sit in a WhatsApp group or a security-desk register and are rarely matched.



\## Hard constraints

\- NEVER run git commands (no commit, push, branch, checkout, reset). The human handles git.

\- Repo must stay < 10 MB: no node\_modules, no venv, no large images, no \*.db, no uploads/ committed.

\- Single branch only.

\- Never hardcode API keys. Read GEMINI\_API\_KEY from env. Keep .env.example up to date.

\- Only edit the files/folders your task OWNS. If you need a change elsewhere, write it in docs/HANDOFF\_NOTES.md instead of editing.

\- Python 3.11+, type hints everywhere, docstrings on every public function/class, no dead code, no TODO stubs left in owned files when you finish.

\- Everything must work in MOCK MODE (no API key): deterministic fallbacks so tests and demo never break.



\## Stack

\- Backend: FastAPI, SQLAlchemy 2.x, SQLite (file: data/app.db), Pydantic v2, uvicorn.

\- AI: google-genai SDK. Models configured in app/config.py via env: GEMINI\_MODEL (default: current Gemini Flash model), GEMINI\_EMBED\_MODEL (default: current Gemini text-embedding model). Verify model names against the google-genai docs.

\- Images: Pillow (resize to max 1024px, JPEG q80 on upload; generate a blurred public copy for FOUND items).

\- QR: qrcode\[pil].

\- Frontend: vanilla HTML/CSS/JS in static/, served by FastAPI. No frameworks, no build step.

\- Deploy target: Google Cloud Run (Dockerfile, port from $PORT).



\## Folder structure (owners in brackets)

app/

&#x20; main.py, config.py, db.py, models.py, schemas.py            \[Agent 0]

&#x20; services/gemini.py, services/geo.py, services/images.py      \[Agent A]

&#x20; agents/intake.py, agents/matcher.py                          \[Agent A]

&#x20; routes/items.py, routes/locations.py                         \[Agent A]

&#x20; agents/verifier.py, agents/notifier.py, agents/handoff.py    \[Agent B]

&#x20; orchestrator.py, services/events.py                          \[Agent B]

&#x20; routes/claims.py, routes/notifications.py, routes/handoff.py, routes/events.py, routes/stats.py \[Agent B]

static/  (index.html, css/, js/, pages)                         \[Agent C]

tests/, seed.py, seed\_images/, README.md, docs/ (except CONTRACT.md), Dockerfile, deploy notes \[Agent D]

docs/CONTRACT.md                                               \[Agent 0, read-only for others]



\## Data model (app/models.py)

Item: id, type ("lost"|"found"), title, description, category, public\_attrs (JSON), private\_attrs (JSON), visual\_caption (text), image\_path, public\_image\_path, image\_emb (JSON list\[float]), text\_emb (JSON list\[float]), location\_name, lat, lng, occurred\_at (datetime), reporter\_name, reporter\_contact, status ("open"|"matched"|"claim\_pending"|"returned"|"flagged"), created\_at

Match: id, lost\_item\_id, found\_item\_id, total\_score, image\_score, text\_score, location\_score, time\_score, category\_gate (bool), explanation, created\_at  (unique on lost+found pair)

Claim: id, found\_item\_id, lost\_item\_id (nullable), claimant\_name, claimant\_contact, questions (JSON list\[str]), answers (JSON list\[str]), score (float|null), reasoning, status ("pending"|"approved"|"rejected"|"locked"), attempts (int), handoff\_code (nullable, unique), handoff\_used (bool), created\_at

Notification: id, recipient\_contact, item\_id, kind ("match\_found"|"claim\_received"|"verification\_passed"|"verification\_failed"|"handoff\_ready"|"item\_returned"|"flagged"), title, body, read (bool), created\_at

AgentEvent: id, item\_id (nullable), claim\_id (nullable), agent ("IntakeAgent"|"MatcherAgent"|"VerifierAgent"|"NotifierAgent"|"HandoffAgent"|"Orchestrator"), action, detail (JSON), duration\_ms, created\_at



\## Privacy rule (tested)

private\_attrs, raw image\_path of FOUND items, reporter\_contact and claim answers are NEVER returned by any public/list endpoint. Public schemas simply don't contain those fields. The owner sees the full photo only after verification is approved.



\## Matching formula (MatcherAgent)

\- Hard gates: category must match (else score 0, category\_gate=false); found.occurred\_at must be >= lost.occurred\_at - 2h (else time\_score 0 and total 0).

\- image\_score = cosine(image\_emb)  (image\_emb = embedding of Gemini's detailed visual caption; if a native multimodal embedding is available, use it and say so in README)

\- text\_score = cosine(text\_emb of title+description+public\_attrs)

\- location\_score = 1.0 if same location\_name else exp(-distance\_km / 0.5)

\- time\_score = exp(-days\_between / 7)

\- total = 0.35\*image + 0.30\*text + 0.20\*location + 0.15\*time

\- Save matches with total >= 0.50; notify both parties when total >= 0.65.

\- explanation: one sentence from Gemini (mock: template string) citing the strongest factors.



\## Verification (VerifierAgent)

\- Generate exactly 3 questions from the FOUND item's private\_attrs (e.g. "What sticker is on the back?"). Questions must not leak the answer.

\- Grade answers with Gemini as a strict, fair judge: per-question score 0-1 and a short reason; total = mean. Approve >= 0.70.

\- Max 3 attempts per claimant per item, then status "locked" + notification + AgentEvent.

\- A reporter cannot claim their own found item.

\- If >= 2 different claimants have pending/approved claims on one item: item.status="flagged", require desk review, notify.



\## Agentic workflow (Orchestrator)

on\_item\_reported(item): IntakeAgent.process -> MatcherAgent.find\_matches -> NotifierAgent.notify\_matches

on\_claim\_started(claim): VerifierAgent.generate\_questions -> NotifierAgent(claim\_received to finder)

on\_answers\_submitted(claim): VerifierAgent.grade -> if approved: HandoffAgent.issue -> NotifierAgent(handoff\_ready to both) else NotifierAgent(verification\_failed)

on\_handoff\_verified(code): HandoffAgent.redeem -> item/lost item status "returned" -> NotifierAgent(item\_returned)

Every step logs an AgentEvent with timing so the UI can show a live agent timeline.



\## API contract (docs/CONTRACT.md is the source of truth; this is the summary)

GET  /health

GET  /api/locations                         -> \[{name, lat, lng}]  (12 campus spots)

POST /api/items  (multipart: type, title, description, location\_name, lat?, lng?, occurred\_at ISO, reporter\_name, reporter\_contact, image?) -> {item: ItemPublic, matches: \[MatchOut]}

GET  /api/items?type=\&category=\&location=\&status=\&q=   -> \[ItemPublic]

GET  /api/items/{id}                        -> ItemPublic

GET  /api/items/{id}/matches                -> \[MatchOut]

GET  /api/my/items?contact=                 -> \[ItemPublic] (reporter's own items)

POST /api/claims  {found\_item\_id, lost\_item\_id?, claimant\_name, claimant\_contact} -> {claim\_id, questions\[3]}

POST /api/claims/{id}/answers {answers\[3]}  -> {status, score, reasoning, attempts\_left, handoff?: {code, qr\_png\_base64}}

GET  /api/notifications?contact=            -> \[Notification]

POST /api/notifications/{id}/read           -> {ok}

POST /api/handoff/verify {code}             -> {ok, item: ItemPublic, message}

GET  /api/events?item\_id=\&claim\_id=\&limit=  -> \[AgentEvent]

GET  /api/events/recent?limit=50            -> \[AgentEvent]

GET  /api/stats                             -> {lost\_open, found\_open, matches, returned, avg\_match\_score, recovery\_rate}

Images served at /media/public/{file} (blurred for found items). Full images served only via /api/claims/{id}/image after approval.

Errors: JSON {detail: str} with proper status codes.

Identity for demo: users are identified by name + contact (email/phone). No auth; document this as a scoped demo decision.

