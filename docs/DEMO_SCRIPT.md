# 3-Minute Live Demo Script — Backtrack

> **Prep:** Run `python seed.py && uvicorn app.main:app --port 8000`. This works in Mock Mode with no API key, or set `GEMINI_API_KEY` for live Gemini. `seed.py` should end with 7 `PASS` lines. Reseed before every run, because the demo uses up the claim attempts and the handoff code.

**Cheat sheet: the teal bottle's hidden details.** These are stored only in `private_attrs`, never on a public card.

| Question topic | Answer as Aarav Sharma |
|---|---|
| Stickers | A small round wave sticker on the base |
| Scratches / wear | A light scratch on the silver cap |
| Name / initials | Initials A.S. written inside the cap |

---

### 0:00 – 0:30 | The problem and the seeded campus feed
1. Open `http://localhost:8000` and go to **Case Files**.
2. Point out the **12 seeded S-VYASA / NIAT items**: 5 real lost/found pairs plus 2 decoys, all with real photos.
3. Open the **found** item *Teal Insulated Steel Bottle* (Library):
   - The photo is **blurred and watermarked** behind the "Verify to view" lock.
   - The card only says what a passer-by could see: teal steel bottle, silver cap, white lettering. The sticker, the scratch and the initials are **not shown anywhere public**.

### 0:30 – 1:15 | Report a lost item and watch it match live
1. Click **Report Lost**.
2. Enter:
   - Title: `Sage Green Steel Flask`
   - Description: `Matte sage green steel flask with a matching green lid. Left it on the bench at the Bus Stop.`
   - Location: `Bus Stop`
   - When: **5 days ago**. A found item only matches a loss that happened before it, and the seeded flask was handed in about 4.5 days ago.
   - Name / contact: `Demo Student` / `demo.student@svyasa.edu.in`
3. Submit and point to:
   - The **live match** with the unclaimed *Sage Green Matte Flask*, with its **4-part breakdown**: image, text, location and time.
   - The **decoys did their job**. The green flask was handed in *before* the teal bottle was lost, so the time gate scored that pair **0** and never offered it to the bottle's owner. The *Blue Umbrella* is the same colour as the bottle but also scores **0**, because the category gate rejects it.

### 1:15 – 2:10 | Ownership quiz for the teal bottle
1. Open **Inbox**, enter `aarav.sharma@svyasa.edu.in` and click **Load inbox**. Aarav reported the teal bottle lost, and their inbox already has **"Potential match found (97%)"**.
2. Open the teal bottle, click **This is mine — claim it**, enter `Aarav Sharma` / `aarav.sharma@svyasa.edu.in` and click **Start Verification (3 Questions)**.
3. Show the **3 generated questions** (stickers, scratches, initials). None of them reveals its answer.
4. *(Optional)* Submit wrong answers first (`A red sticker`, `No damage`, `My name`). The claim is **rejected** with **2 attempts left**.
5. Enter the cheat-sheet answers and click **Submit Answers for AI Grading**. The claim is **approved** (score 1.00 in Mock Mode; the threshold is 0.70). Then show:
   - The **unblurred photo** is now unlocked for Aarav only.
   - A **single-use QR pass** with a 6-character **handoff code** (for example `3QD795`).

### 2:10 – 2:45 | Security desk handoff and the agent timeline
1. Open **Security Desk** and enter the handoff code (or scan the QR).
2. Click **Confirm Handoff**. The teal bottle flips to **returned**.
3. Redeem the same code again. It's rejected (`409 Conflict`) because codes are single-use.
4. Open **Agent Activity** and walk the case log: `IntakeAgent` → `MatcherAgent` → `NotifierAgent` → `VerifierAgent` → `HandoffAgent`, each with its timing.

### 2:45 – 3:00 | Wrap-up and privacy proof
- Mention `pytest -v`, including `tests/test_privacy.py`, which checks that no public endpoint returns private details, contacts or raw found photos.
- Mention the one-command Cloud Run deploy (`gcloud run deploy --source .`).

> **With live Gemini:** questions may be worded differently and scores will differ from the Mock Mode numbers above. The hidden details are the same, so answer from the cheat sheet.
