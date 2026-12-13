# Prompt: build the Accord product video (for Google Antigravity)

Copy everything below the line into Antigravity as one task. It is self-contained.

---

## Your task

Make a **2½-minute product video** for **Accord**: a voice-first phone app that turns
a change said out loud on a job site into an agreed, priced, signed-off and posted change.
The video is a screen recording of the real, live app, cut into scenes, with title cards,
captions and a short voiceover script.

**Deliverables** (all inside a new folder `accord-video/`, next to the Accord repository, not inside it):

1. `accord-video/capture/`: a Playwright (TypeScript) script that drives the live app and records one clip per scene.
2. `accord-video/clips/*.webm`: the recorded clips.
3. `accord-video/film/`: a Remotion project that assembles the clips, title cards, captions and lower-thirds.
4. `accord-video/out/accord-demo.mp4`: 1920×1080, 30 fps, H.264, about 150 s.
5. `accord-video/out/voiceover.md`: the narration with timestamps, so a person can record it later.
6. `accord-video/README.md`: how to re-run capture and render in two commands.

**Ground rules**

- Do **not** edit the Accord repository or its code. Treat the live app as a black box.
- Use only the public demo URL below. It contains sample data only. Do not add API keys, tokens or personal data to any file.
- The only people in the video are the demo personas listed below. Do not invent others.
- Music: none, or a royalty-free track you generate. No copyrighted music.
- If a step fails twice, use the documented fallback for that scene. Do not improvise new UI paths.

## The app

- URL: `https://accord-web-s26dta2zia-el.a.run.app`
- It is a phone app: one phone-width column of plain white cards on a warm grey background, in the system font,
  centred on a wide window. Nothing else is on screen. Screens slide in and sheets rise from the bottom; keep that
  motion in the recording.
- **Tab bar** along the bottom of the three main screens: **Profile** (left), **Home** (centre), **Dashboard** (right).
  Home is the same for everyone: a one-line "what needs you", a wide teal **Start talking** button, then that
  person's tasks. Talking opens a full-screen conversation with a round **Stop** button at the bottom.
  Detail screens (a sign-off, an expert question, a change, a transcript) slide in with a back arrow and no tab bar.
- Sign-in asks only for a **Work email** (then **Continue**); the app shows what that account's roles need.
  Accounts used before in the same browser appear as buttons named `Continue as <name>`.
  To change person: **Profile → Switch account**.
- **Deciding by voice:** when Ibrahim says "Accept it" or "Approve it", Accord shows a popup
  (**Accept this expert question?** / **Approve this sign-off?**) with the exact item and amount. Nothing is recorded
  until Ibrahim clicks **Yes, accept** / **Yes, approve**. Then a green tick and **Done**.
- Voice: tapping **Start talking** opens a consent sheet (`I agree, start listening`). When live, a text box
  labelled **Type to Accord** and a **Send** button appear. We drive the conversation by **typing**: the
  replies come from the live Gemini model, show as chat bubbles, and are the same as when spoken.
  Do **not** grant microphone permission (so no stray audio reaches the model). The status line then
  reads "Mic is off. Type instead.", which is expected.

### Personas (demo data)

| Person | Role | In the story |
|---|---|---|
| Yogesh | Worker | Says what changed, sends for sign-off, posts |
| Sunrise Hotel FM | Client | Signs off ₹11,500 |
| Ibrahim | Approver (limit ₹25,000), also the expert | Accepts the refrigerant swap by voice; approves the spend by voice + one tap |
| Somureddy | Admin | Sees business systems, transcripts, money |
| Arjun Rao | Junior approver (limit ₹3,000) | Hears a voice briefing, is blocked by the approval limit |

### The story numbers (they do not change between takes)

Job **WO-1001**, Sunrise Hotel, HVAC Annual Maintenance:
- 4 extra units (AC-B1…AC-B4)
- one gas top-up on AC-07
- R-22 swapped for R-410A
- needed by 10 December

Options:
- **Standard ₹9,700**
- **Expedited ₹11,500**: the one chosen. It needs an expert (refrigerant) plus client and approver sign-off, because it is over ₹10,000.

## Step 1: reset the demo data (before every full capture)

```bash
TOKEN=$(curl -s -X POST "$URL/api/v1/auth/dev-login" -H 'content-type: application/json' \
  -d '{"user_id":"u_admin"}' | jq -r .data.token)
curl -s -X POST "$URL/api/v1/admin/test-reset" -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d ''
```

Do the same from the capture script, with `request.post` before scene 1. Use this empty reset for the video (not `?demo_tasks=true`), so the counts on screen match the story. The empty body plus the content-type header is required; without it the server answers 411.

## Step 2: capture (Playwright)

Setup:
- Chromium, viewport **1440×900**, `deviceScaleFactor: 2`, `recordVideo: { dir, size: { width: 1440, height: 900 } }`.
- `reducedMotion: "no-preference"` (we want the app's motion), `locale: "en-IN"`, `timezoneId: "Asia/Kolkata"`.
- **One browser context per scene** so each scene is its own clip. Name the clips `s01-welcome.webm`, `s02-ravi-talks.webm`, and so on.
- Signing in as a person: clear `sessionStorage` and `localStorage`, `goto(URL + "/login")`, type their email into `getByLabel("Work email")`
  (yogesh@gmail.com, sunrisehotel.fm@gmail.com, ibrahim@gmail.com, arjun@gmail.com, somureddy@gmail.com)
  → click `getByRole("button", { name: "Continue", exact: true })` → wait for the URL path `/`.
- Pace it for humans:
  - Use `slowMo: 120`.
  - Hold **1.5 s** after each screen settles and **2.5 s** on every "result" moment (a success screen, a price, a caption reply).
  - Move the mouse to each target before clicking (`locator.hover()` then wait 300 ms) so viewers can follow the cursor.
- To type a voice line:
  - fill `getByLabel("Type to Accord")`, click `getByRole("button", { name: "Send" })`;
  - then wait until a new assistant caption has appeared **and** stopped changing for 2 s (poll the text of `getByLabel("Conversation")`). Timeout 60 s.

### Scenes

**S01 · The idea (8 s).** Open `/`. Hold on "Welcome to Accord", then type `yogesh@gmail.com` slowly into **Work email**.

**S02 · Yogesh just says it (45 s, live voice).**
1. Sign in as **Yogesh**. Home shows "What changed on site?", the **Start talking** button, and under **Talking about** the ticked row **Sunrise Hotel — HVAC Annual Maintenance · Job WO-1001**.
2. Click **Start talking**, then **I agree, start listening**. Wait for **Type to Accord**.
3. Type these lines one at a time, waiting for each reply:
   1. "Customer wants three more units serviced in the banquet hall by the 10th, AC-B1, B2 and B3. Also the R-22 gas top-up on AC-07, swap it for R-410A."
   2. "Yes, open it." After this, a card **Open the change** appears above the text box.
   3. "No wait, make it four units. AC-B4 as well." The reply mentions ₹9,700 and ₹11,500.
   4. "Go with expedited and read it back to me."
   5. "Yes, that's right, go ahead." Wait until the bar reads **With an expert**.
   - If Accord asks how much gas, type "Just one gas top-up."
4. Click the big **Stop** button. The **Conversation saved** sheet slides up. Hold 2 s, then click **Open the change**.
5. On the change screen, hold on the progress line (Heard ✓ Checked ✓ Expert…) and "What we heard". Click the **History** tab and hold on "version 1 (superseded)".
- **Fallback if voice fails twice:**
  - Close the sheet, go home, then click **Write it instead**.
  - Fill item 1 = "Service extra unit" × 4 with assets "AC-B1, AC-B2, AC-B3, AC-B4".
  - Click **+ Add another item**. Item 2 = "Refrigerant gas top-up" × 1 with asset "AC-07".
  - Set Needed by = 2026-12-10, Replace part = R-22, With = R-410A, then click **Save change**.
  - Then click **Check against the agreement** → **Choose expedited** → **Yes, that's right**.

**S03 · The expert decides, by voice (15 s).**
1. Sign in as **Ibrahim**. Home reads "1 question needs you."
2. Click **Start talking**, then **I agree, start listening**. Type "Accept it."
3. A popup slides up: **Accept this expert question?** with the hvac.refrigerant reason. Hold 1.5 s, then click **Yes, accept**. Hold on the green tick, **Accepted**, then **Done**, then **Stop** and **Done**.

**S04 · Send for sign-off (8 s).**
1. Sign in as **Yogesh**. Under **Open on this job**, the card reads **Your next step** · "Send it for sign-off". Click it.
2. Click **Send for sign-off**. Hold on "Waiting for sign-off".

**S05 · Ask, and be stopped (18 s).**
1. Sign in as **Arjun Rao**. Click **Start talking**, then **I agree, start listening**.
2. Type "What needs me today?". The reply reads the ₹11,500 sign-off aloud as a caption.
3. Click **Stop**, then **Done**.
4. Click the **Sunrise Hotel** sign-off card, then **Approve**. Hold on the red banner: over the **approval limit**.

**S06 · Two sign-offs (18 s).**
1. Sign in as **Sunrise Hotel FM**. Home: "1 sign-off needs you."
2. Click the card. Slowly scroll the sign-off screen: "Approve ₹11,500 for the expedited option, done by 2026-12-10?", what changed, and the price lines.
3. Click **Approve**. Hold on **Approved · The other sign-off is still needed.**
4. Sign in as **Ibrahim**. Click **Start talking** → **I agree, start listening**, type "Approve it." The popup shows **Approve this sign-off? ₹11,500**. Click **Yes, approve** and hold on **Approved**.

**S07 · Post it (10 s).**
1. Sign in as **Yogesh**. Click the card that reads **Your next step** · "Post it to the systems", then **Post change**.
2. Hold on **Posted and verified** and the system references.

**S08 · Proof for operations (20 s).**
1. Sign in as **Somureddy**. Hold on the counts on home.
2. Click **Live business systems** and hold on work order WO-1001, the stock and the ₹11,500 billing draft.
3. Go back, then click **Dashboard** → **Conversations**. Open Yogesh's conversation (it says "by Yogesh") and scroll the transcript.
4. Go back, then click **Money**. Hold on Approved ₹11,500 and the **Speed** numbers.

## Step 3: assemble (Remotion, 1920×1080, 30 fps)

Layout:
- Each clip is placed centred on a soft gradient background (teal `#99f6e4` top-left, sky `#bae6fd` right, amber `#fde68a` bottom, over `#eef3f4`), scaled to fit 1920×1080 with 40 px margin, 24 px rounded corners and a soft shadow.
- Trim each clip's dead time (page loads, sign-in clicks) so scenes match the durations above.
- Speed up any wait longer than 3 s to 4×, with a small "⏩" badge top-right.

On-screen text (font: Inter, or the system sans):
- **Opening title card (4 s)**: "Accord" (teal `#0f766e`), subtitle "Say what changed. Accord gets it agreed."
- **Lower-third per scene** (bottom-left, 3 s, ink `#16181d` pill with white text): the persona and role, e.g. "Yogesh · Worker", "Ibrahim · Approver & expert".
- **Captions**: one line per narration sentence (from the script below), bottom-centre, white on 70% ink, max 2 lines.
- **Zoom moments**: a 1.0→1.35 ease-in-out zoom onto the phone for 3 s at each of these:
  - the ₹11,500 reply in S02;
  - the Yes-to-accept popup in S03;
  - the limit banner in S05;
  - the **Approve this sign-off? ₹11,500** popup in S06;
  - "Posted and verified" in S07.
- **Closing card (6 s)**: "Say it. Accord prepares it. One tap agrees it." Then "Accord".

Render with `npx remotion render` to `out/accord-demo.mp4`.

## Step 4: voiceover script (write to `out/voiceover.md`, and use it for the captions)

| Time | Line |
|---|---|
| 0:00 | On a job site, plans change in a hallway conversation, and by billing day nobody agrees what was promised. |
| 0:08 | Accord is one voice app for everyone in that change. |
| 0:12 | Yogesh, the technician, just says what the customer wants. |
| 0:20 | Accord asks before it opens anything, checks the agreement, and prices it from the rate card, never from the AI. |
| 0:35 | Yogesh corrects the count, three units become four, and Accord keeps both versions. |
| 0:48 | Swapping refrigerant is a safety call, so it goes to a human expert. |
| 0:57 | The conversation is saved as a transcript, and the change opens with one tap. |
| 1:05 | Ibrahim, who is also the expert, sees only what the rules can't settle, says "accept it", and one tap records it. |
| 1:20 | Arjun asks Accord what's waiting, and it reads it out. |
| 1:30 | Arjun's limit is three thousand rupees, so the system stops the approval. Authority is checked, not trusted. |
| 1:38 | The client signs off this exact version and price. Ibrahim just says "approve it", checks the popup, and taps once. |
| 1:55 | Only now does Yogesh post it, and every write to the work order, stock and billing is verified. |
| 2:05 | Operations sees the systems change, every conversation, and the money from approved to paid. |
| 2:20 | One sentence on site, to a posted, agreed change in minutes. That's Accord. |

## Done when

- `out/accord-demo.mp4` plays end to end, 140–160 s, with no blank or loading frames longer than 1 s.
- Every scene shows the persona lower-third, and the numbers on screen match the story numbers above.
- `README.md` re-creates everything with: `npm run capture` then `npm run render`.
- Nothing was changed in the Accord repository.
