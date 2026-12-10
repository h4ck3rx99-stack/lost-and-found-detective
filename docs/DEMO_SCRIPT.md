# 3-Minute Live Demo Script — Lost & Found Detective

> **Prep:** Start the server with `python seed.py && uvicorn app.main:app --port 8000` (works in Mock Mode without an API key, or set `GEMINI_API_KEY` for live Gemini).

---

### 0:00 – 0:30 | The Problem & Seeded Campus Feed
1. Open `http://localhost:8000`.
2. Point out the **12 seeded S-VYASA / NIAT campus items** (5 true pairs + 2 decoys).
3. Highlight a **Found** item (e.g., *Blue Steel Water Bottle*):
   - Notice the **blurred + watermarked photo** in the public feed.
   - Notice that secret details (the Pikachu sticker, dent, engraving) are **hidden** from the public card.

### 0:30 – 1:15 | Report a Lost Item & Watch Autonomous Matching
1. Click **Report Item** → select **Lost**.
2. Enter:
   - Title: `Blue Milton Thermosteel Bottle`
   - Description: `1L blue Milton bottle with a yellow Pikachu sticker, lost on 2nd floor`
   - Location: `Library` (or `Main Library`)
   - Contact: `demo.student@svyasa.edu.in`
3. Submit and immediately point to:
   - The **Match Score Breakdown** (`image`, `text`, `location`, `time`, and one-sentence explanation).
   - Notice the **2 decoys** (Blue Umbrella = wrong category; Old Bottle = found 5 days earlier) were **automatically rejected** by the hard gates!

### 1:15 – 2:10 | Ownership Verification Quiz (Anti-Fraud)
1. Click **Claim This Item** on the matched found bottle.
2. Show the **3 AI-generated challenge questions** derived from `private_attrs` (without leaking the answers).
3. *(Optional quick demo)* Submit a wrong answer first to show `attempts_left` decrementing (`2` left) and `status: rejected`.
4. Submit the correct details (`Pikachu sticker`, `dent near base`, etc.) → **Approved (`score >= 0.70`)**.
5. Show:
   - The **unblurred original photo** is now unlocked!
   - A **single-use QR pass + handoff code** (`LF-XXXXXX`) is issued.

### 2:10 – 2:45 | Security Desk Handoff & Live Agent Timeline
1. Open the **Security Desk / Handoff** tab and enter/scan the `LF-XXXXXX` code.
2. Click **Verify & Redeem** → both the found item and the linked lost item flip to **`returned`**.
3. Try redeeming the same code again → rejected (`409 Conflict`, single-use enforced).
4. Open the **Agent Timeline** (`GET /api/events/recent`) and show the chronological audit trail:
   `IntakeAgent` → `MatcherAgent` → `NotifierAgent` → `VerifierAgent` → `HandoffAgent`.

### 2:45 – 3:00 | Wrap-Up & Privacy Proof
- Mention `pytest -v` (including `tests/test_privacy.py`, which proves zero leaks across all public endpoints) and 1-command Cloud Run deploy (`gcloud run deploy --source .`).
