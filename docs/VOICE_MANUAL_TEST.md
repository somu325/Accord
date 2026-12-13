# Accord — Live Voice Manual Verification Checklist (BP-7.2 / CP-7.8)

Run this checklist on a laptop with a real Gemini API key in `.env` (never commit `.env`).

## Prerequisites

1. Set in `.env`:
   ```env
   GEMINI_MODE=live
   GEMINI_API_KEY=<your-api-key>
   GEMINI_LIVE_MODEL=gemini-2.5-flash-native-audio-preview-12-2025
   ```
2. Start the stack: `make up`
3. Open `http://localhost:5173`, sign in as **Yogesh** (`u_worker_ravi`), open **WO-1001**.

## Test Cases

- [ ] **Consent gate:** Verify browser never requests microphone access before clicking "Start Voice Session" and confirming the consent modal.
- [ ] **English (en-IN):** Say *"The banquet hall needs 3 extra AC units serviced on December 10."* Verify Accord asks *"Shall I open a change record?"* before creating anything.
- [ ] **Mid-session correction:** Say *"Yes"*, then say *"No, make it 4 units and one R-22 gas top-up."* Verify Revision 2 is created with quantity 4 and mandatory `hvac.refrigerant` review is flagged.
- [ ] **Hindi / Hinglish (hi-IN):** Switch language to `hi-IN` and ask *"Standard aur expedited option ka total kya hai?"* Verify Accord replies in Hindi/Hinglish quoting exact tool totals (₹9,700 / ₹11,500) without inventing prices.
- [ ] **Telugu (te-IN):** Switch language to `te-IN` (or sign in as `u_worker_lakshmi` on `WO-2001`) and ask to add 2 socket installations. Verify Telugu response and exact ₹1,800 total.
- [ ] **Barge-in interruption:** Speak over Accord while it reads back options. Verify audio playback flushes immediately and no premature write occurs.
- [ ] **Honest completion:** Ask Accord to execute BEFORE approvals are granted. Verify it clearly reports that authorization is required and never claims the change is posted.
- [ ] **Latency chip & Ops metrics:** Verify first-audio latency chip updates in the voice panel and p50/p95 appear under **Operations -> Performance**.
