# Accord 5-Minute Live Demo Script

> **Recording the hosted demo?** Open [DEMO.html](DEMO.html) in a browser: a click-by-click run sheet for the current UI, with voice lines, a timer and narration.

This script walks through the canonical end-to-end **Accord** story (PRODUCT_SPEC §12) in **≤ 5 minutes**, covering voice capture in Hinglish/English, a mid-turn correction, mandatory specialist review, a blocked over-limit approval attempt, dual human authorization, verified execution against business systems, and side-by-side before/after inspection.

---

## Pre-demo setup (30 seconds)

```bash
make up          # builds & starts firestore-emulator, mockbiz, api, web
make demo-reset  # guarantees a clean seeded state (WO-1001 v1, ref-r410a = 12,000 g)
```

Open **two browser windows** (or profiles / incognito tabs) side by side:
- **Window A (Mobile width ~390px):** `http://localhost:5173` — Field worker / Specialist / Approver view.
- **Window B (Desktop width):** `http://localhost:5173/demo` — Logged in as **Priya Nair (Ops)** (`u_ops_priya`) showing live before/after records, timeline, pending gates, latency chip, and blocked attempts.

> **Voice mode note:** Works identically in `GEMINI_MODE=fake` (deterministic text fallback / zero API cost) and `GEMINI_MODE=live` (real microphone audio with `GEMINI_API_KEY` set in `.env`). If venue audio fails at any moment, type the **Text fallback** strings directly into the Voice Panel input box.

---

## Minute 0:00 – 1:15 · Worker capture & mid-turn correction (Yogesh)

1. In **Window A**, sign in as **Yogesh (`u_worker_ravi`, Worker)** and open **`WO-1001`** (*Sunrise Hotel — HVAC Preventive Maintenance*).
2. Open the **Voice Panel**, tick **Session consent**, pick `hi-en-IN` (or `en-IN`), and click **Start Voice Session**.
3. **Say (Hinglish):**
   > *"Bhaiya, 3 extra unit banquet hall aur R-22 gas top-up chahiye 10 December ko."*
   - **Text fallback:** `bhaiya 3 extra unit banquet hall aur R-22 gas top-up chahiye 10 December ko`
   - **Expected:** Accord does **not** create a change silently (F03). It asks: *"Shall I open a change record for..."*
4. **Say:** *"Haan"* (Text fallback: `haan`).
   - **Expected:** Draft change created (`rev 1`) and evaluated against `AGR-001` v2 & `RC-HVAC` v1.
5. **Mid-turn correction — Say:** *"Nahi, 4 karo"* (Text fallback: `nahi 4 karo`).
   - **Expected:** Revision advances to **`rev 2`**, options recalculate deterministically:
     - **Status quo:** ₹0 (2026-12-15)
     - **Standard:** **₹9,700** (4×₹1,800 + ₹2,500, 2026-12-15, customer approval only)
     - **Expedited:** **₹11,500** (+25% on eligible extra units = ₹9,000 + ₹2,500, **2026-12-10**, customer + business approval)
6. **Select & read-back — Say:** *"Expedited select karo"* (Text fallback: `select expedited and read back`).
   - **Expected:** Read-back clearly states **₹11,500**, date **2026-12-10**, mandatory **`hvac.refrigerant`** specialist review (R-22 → R-410A compatibility), and customer + business approvals.
7. **Confirm — Say:** *"Haan confirm"* (Text fallback: `go ahead`).
   - **Expected:** State transitions to **`specialist_review`** and automatically opens a review case assigned to HVAC specialists. Notice in **Window B (`/demo`)** that **WO-1001 is still v1** — nothing has written to business systems yet!

---

## Minute 1:15 – 2:15 · Mandatory Specialist Review (Anil Sharma)

1. In **Window A**, switch user to **Anil Sharma (`u_spec_anil`, HVAC Specialist)** and open **`/specialist`**.
   - *(Optional highlight: Sara Thomas `u_spec_sara`, electrical specialist, does **not** see this case — domain isolation!)*
2. Open the pending `hvac.refrigerant` case: review the grounded `KN-001` compatibility rule (R-22 → R-410A requires retrofit kit & seal replacement).
3. Enter condition *"Replace oil and seals with R-410A retrofit kit"*, cite `KN-001`, and click **Accept**.
   - **Expected:** Case closes as `accepted`; change is now eligible to request approvals.

---

## Minute 2:15 – 3:15 · Blocked Over-Limit Attempt + Dual Authorization

1. Switch back to **Yogesh (`u_worker_ravi`)** (or use **Ops**) and click **Request Approvals** (or say `request approval` in voice).
   - **Expected:** Two version-and-hash-bound approval requests open (`revision=2`, `option_hash` locked, 24h expiry):
     1. **Customer:** Sunrise Hotel FM (`u_cust_sunrise`)
     2. **Business Approver:** because ₹11,500 ≥ ₹10,000 threshold.
2. **Blocked path (governance proof):** Sign in as **Arjun Rao (`u_appr_junior`, Junior Approver — ₹3,000 limit)**, open **`/approvals`**, and click **Approve**.
   - **Expected:** **Blocked with `403 APPROVAL_LIMIT_EXCEEDED`!** Error banner explains Arjun's limit is ₹3,000 vs ₹11,500 requested.
   - **Look at Window B (`/demo`):** The **Blocked Attempts** panel immediately displays the audited `access.denied` event, and **WO-1001 / inventory / billing remain untouched**.
3. Sign in as **Sunrise Hotel FM (`u_cust_sunrise`)** → **`/approvals`** → **Approve**.
4. Sign in as **Ibrahim (`u_appr_meera`, Approver — ₹25,000 limit)** → **`/approvals`** → **Approve**.
   - **Expected:** Change transitions to **`authorized`**!

---

## Minute 3:15 – 4:15 · Verified Execution & Before/After Proof

1. Sign in as **Yogesh (`u_worker_ravi`)**, return to the change (or voice panel), and click **Execute Change** (or say `execute`).
   - **Expected:** Accord re-validates inventory, schedule, and approval expiry, then executes 4 idempotent writes against `mockbiz` and verifies read-back:
     1. Reserve inventory: `ref-r410a` (`12,000 g → 11,000 g`)
     2. Reserve schedule: Yogesh's slot on `2026-12-10` (`240 min → 0 min`)
     3. Update work order: **`WO-1001`** (`v1 → v2`, `scheduled_date: 2026-12-10`, linked change ID, 2 added items)
     4. Create billing draft: **₹11,500** (`1,150,000` paise)
   - State becomes **`posted`**.
2. Point to **Window B (`/demo`)** and click **Refresh Snapshot**:
   - Side-by-side **Before vs After** proves real backend state changes on `WO-1001`, inventory, schedule, and billing.
   - **Action Timeline** shows every timestamped step, correlation ID, and external ID.
   - **Latency Chip** shows measured voice p50/p95 latency from the session.

---

## Minute 4:15 – 5:00 · Post-Posting Reconciliation & Immutability (Ops)

1. In **Window B**, open **`/ops`** as **Priya Nair (`u_ops_priya`)**.
2. Show the **Ledger** tab: the posted change appears with ₹11,500 approved amount and independent completion / invoice / payment tracking.
3. Click **Simulate Invoice** with a mismatched amount (e.g., ₹9,500) and click **Reconcile**.
   - **Expected:** Discrepancy `invoiced_less_than_approved` surfaces in **Exceptions** immediately.
4. Click **Amend** on the posted change to show that posted history is **never edited or deleted** — Accord opens a new linked draft change (`amends_change_id`) that must go through governance again.

---

## Resetting between runs

```bash
make demo-reset
```
