import fs from "node:fs";
import path from "node:path";
import { chromium, request, type APIRequestContext, type Browser } from "playwright";
import {
  APP_URL,
  CLIPS_DIR,
  type CaptureManifest,
  type SceneManifestEntry,
  SceneRecorder,
  holdResult,
  holdSettle,
  humanClick,
  openSceneContext,
  resetDemoData,
  saveSceneVideo,
  sendVoiceLine,
  signInAs,
  smoothScroll,
  startVoiceSession,
} from "./helpers";

/** S01 · The idea (8 s). */
async function recordS01(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S01 · The idea...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S01",
    title: "The idea",
    file: "s01-welcome.webm",
    targetDurationSec: 8,
  });

  await page.goto(`${APP_URL}/`, { waitUntil: "networkidle" });
  await page
    .getByRole("heading", { name: /Welcome to Accord/i })
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Accord", "Voice-first change management");
  await holdSettle(page, 2200);
  await smoothScroll(page, 260, 14, 100);
  await holdSettle(page, 1800);
  await smoothScroll(page, -140, 10, 80);
  await holdSettle(page, 1400);
  rec.endSegment();

  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(false, durationSec);
}

/** S02 · Yogesh just says it (45 s, live voice with documented fallback after 2 failures). */
async function recordS02(
  browser: Browser,
  api: APIRequestContext,
): Promise<SceneManifestEntry> {
  const attemptVoice = async (attempt: number): Promise<SceneManifestEntry> => {
    console.log(`Recording S02 · Yogesh just says it (voice attempt ${attempt})...`);
    if (attempt > 1) {
      await resetDemoData(api);
    }
    const { context, page } = await openSceneContext(browser);
    const rec = new SceneRecorder({
      id: "S02",
      title: "Yogesh just says it",
      file: "s02-ravi-talks.webm",
      targetDurationSec: 45,
    });

    try {
      await signInAs(page, "Yogesh");
      await page
        .getByText(/What changed on site/i)
        .waitFor({ state: "visible", timeout: 20_000 });
      await holdSettle(page, 600);
      rec.beginSegment("Yogesh", "Worker");
      await holdSettle(page, 1500);

      await startVoiceSession(page);

      // Line 1: 3 units + gas top-up R-22 -> R-410A
      const r1 = await sendVoiceLine(
        page,
        rec,
        "Customer wants three more units serviced in the banquet hall by the 10th, AC-B1, B2 and B3. Also the R-22 gas top-up on AC-07, swap it for R-410A.",
      );
      if (/how much gas|how many gas|quantity.*gas/i.test(r1.conversationText)) {
        await sendVoiceLine(page, rec, "Just one gas top-up.");
      }
      await holdResult(page, 1800);

      // Line 2: confirm opening the change
      const r2 = await sendVoiceLine(page, rec, "Yes, open it.");
      if (/how much gas|how many gas|quantity.*gas/i.test(r2.conversationText)) {
        await sendVoiceLine(page, rec, "Just one gas top-up.");
      }
      const openChangePill = page.getByText(/Open the change/i).first();
      if (!(await openChangePill.isVisible().catch(() => false))) {
        await page.waitForTimeout(2500);
      }
      if (!(await openChangePill.isVisible().catch(() => false))) {
        await sendVoiceLine(page, rec, "Yes, please go ahead and open the change.");
      }
      await openChangePill.waitFor({ state: "visible", timeout: 25_000 });
      await holdResult(page, 1800);

      // Line 3: correct 3 -> 4 units (expect ₹9,700 and ₹11,500)
      const r3 = await sendVoiceLine(
        page,
        rec,
        "No wait, make it four units. AC-B4 as well.",
      );
      if (/how much gas|how many gas|quantity.*gas/i.test(r3.conversationText)) {
        await sendVoiceLine(page, rec, "Just one gas top-up.");
      }
      rec.markZoom("₹11,500 expedited price reply");
      await holdResult(page, 3000);

      // Line 4: pick expedited + read-back
      await sendVoiceLine(
        page,
        rec,
        "Go with expedited and read it back to me.",
      );
      await holdResult(page, 2000);

      // Line 5: confirm -> With an expert
      await sendVoiceLine(page, rec, "Yes, that's right, go ahead.");
      const expertPill = page.getByText(/With an expert/i).first();
      if (!(await expertPill.isVisible().catch(() => false))) {
        await page.waitForTimeout(2500);
      }
      if (!(await expertPill.isVisible().catch(() => false))) {
        await sendVoiceLine(
          page,
          rec,
          "Yes, confirmed. Go ahead with the expedited option.",
        );
      }
      await expertPill.waitFor({ state: "visible", timeout: 25_000 });
      await holdResult(page, 2500);

      // Stop voice -> Conversation saved sheet -> Open the change
      await humanClick(page, page.getByRole("button", { name: /^Stop$/i }));
      await page
        .getByText(/Conversation saved/i)
        .waitFor({ state: "visible", timeout: 15_000 });
      await holdResult(page, 2000);

      await humanClick(
        page,
        page.locator('[role="dialog"]').getByRole("link", {
          name: /Open the change/i,
        }),
      );
      await page
        .getByText(/What we heard/i)
        .waitFor({ state: "visible", timeout: 20_000 });

      // Verify exact story items before accepting this voice take
      const pageBody = (await page.locator("main, section").first().textContent()) ?? "";
      if (!/4\s*[×x]/i.test(pageBody) || !/R-410A/i.test(pageBody)) {
        throw new Error(
          `S02 story items incomplete on Change screen (expected 4 units + R-410A): ${pageBody.slice(0, 240)}`,
        );
      }
      await holdResult(page, 2500);

      // Click History tab -> hold on "version 1 (superseded)"
      await humanClick(page, page.getByRole("tab", { name: /^History$/i }));
      await page
        .getByText(/superseded/i)
        .first()
        .waitFor({ state: "visible", timeout: 15_000 });
      await holdResult(page, 2500);

      rec.endSegment();
      const { durationSec } = await saveSceneVideo(context, page, rec.file);
      return rec.toManifestEntry(false, durationSec);
    } catch (err) {
      await context.close();
      throw err;
    }
  };

  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      return await attemptVoice(attempt);
    } catch (err) {
      console.warn(
        `  [S02] Voice attempt ${attempt} failed: ${err instanceof Error ? err.message : String(err)}`,
      );
    }
  }

  // Documented fallback if voice fails twice
  console.log("  [S02] Using documented manual fallback...");
  await resetDemoData(api);
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S02",
    title: "Yogesh records the change (fallback)",
    file: "s02-ravi-talks.webm",
    targetDurationSec: 45,
  });

  await signInAs(page, "Yogesh");
  rec.beginSegment("Yogesh", "Worker");
  await holdSettle(page, 1500);

  await humanClick(page, page.getByRole("link", { name: /Write it instead/i }));
  await page
    .getByLabel("Write the change")
    .waitFor({ state: "visible", timeout: 15_000 });

  // Item 1: Service extra unit x 4, AC-B1..AC-B4
  await page.locator("#item-0").selectOption("svc_extra_unit");
  await page.locator("#qty-0").fill("4");
  await page.locator("#assets-0").fill("AC-B1, AC-B2, AC-B3, AC-B4");

  await humanClick(
    page,
    page.getByRole("button", { name: /\+ Add another item/i }),
  );
  await page.locator("#item-1").selectOption("gas_topup");
  await page.locator("#qty-1").fill("1");
  await page.locator("#assets-1").fill("AC-07");

  await page.locator("#needed-by").fill("2026-12-10");
  await page.locator("#swap-from").fill("R-22");
  await page.locator("#swap-to").fill("R-410A");

  await humanClick(page, page.getByRole("button", { name: /Save change/i }));
  await holdSettle(page, 1500);

  await humanClick(
    page,
    page.getByRole("button", { name: /Check against the agreement/i }),
  );
  await page.getByText(/11,500/).first().waitFor({ state: "visible", timeout: 20_000 });
  rec.markZoom("₹11,500 expedited price option");
  await holdResult(page, 3000);

  await humanClick(
    page,
    page.getByRole("button", { name: /Choose expedited/i }),
  );
  await holdSettle(page, 1500);

  await humanClick(page, page.getByRole("button", { name: /Yes, that/i }));
  await page
    .getByText(/With an expert/i)
    .first()
    .waitFor({ state: "visible", timeout: 20_000 });
  await holdResult(page, 2500);

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(true, durationSec);
}

/** S03 · The expert decides, by voice (15 s). */
async function recordS03(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S03 · The expert decides, by voice...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S03",
    title: "The expert decides, by voice",
    file: "s03-meera-expert.webm",
    targetDurationSec: 15,
  });

  await signInAs(page, "Ibrahim");
  await page
    .getByText(/1 question needs you/i)
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Ibrahim", "Approver & expert");
  await holdSettle(page, 1500);

  await startVoiceSession(page);

  let dialogOpened = false;
  for (let attempt = 1; attempt <= 2; attempt++) {
    const res = await sendVoiceLine(
      page,
      rec,
      attempt === 1 ? "Accept it." : "Accept the expert question.",
      { expectDialog: true },
    );
    if (res.dialogVisible) {
      dialogOpened = true;
      break;
    }
  }

  if (dialogOpened) {
    rec.markZoom("Accept this expert question? popup");
    await holdSettle(page, 1800);
    await humanClick(page, page.getByRole("button", { name: /^Yes, / }));
    await page
      .getByRole("heading", { name: /^Accepted$/i })
      .waitFor({ state: "visible", timeout: 15_000 });
    await holdResult(page, 2500);

    await humanClick(page, page.getByRole("button", { name: /^Done$/i }));
    await page.waitForTimeout(500);
    await humanClick(page, page.getByRole("button", { name: /^Stop$/i }));
    await page
      .getByText(/Conversation saved/i)
      .waitFor({ state: "visible", timeout: 15_000 });
    await holdSettle(page, 1000);
    await humanClick(page, page.getByRole("button", { name: /^Done$/i }));
    await holdSettle(page, 1000);
  } else {
    // Fallback if voice popup didn't open after 2 attempts: open card and accept directly
    await humanClick(page, page.getByRole("button", { name: /^Stop$/i }));
    await humanClick(page, page.getByRole("button", { name: /^Done$/i }));
    await humanClick(page, page.getByText(/Expert question/i).first());
    await holdSettle(page, 1200);
    await humanClick(page, page.getByRole("button", { name: /^Accept$/i }));
    rec.markZoom("Confirm · Accept expert decision");
    await holdSettle(page, 1500);
    await humanClick(page, page.getByRole("button", { name: /Confirm/i }));
    await holdResult(page, 2500);
  }

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(!dialogOpened, durationSec);
}

/** S04 · Send for sign-off (8 s). */
async function recordS04(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S04 · Send for sign-off...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S04",
    title: "Send for sign-off",
    file: "s04-send-signoff.webm",
    targetDurationSec: 8,
  });

  await signInAs(page, "Yogesh");
  await page
    .getByText(/Send it for sign-off/i)
    .first()
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Yogesh", "Worker");
  await holdSettle(page, 1500);

  await humanClick(
    page,
    page.getByRole("link", { name: /Send it for sign-off/i }).first(),
  );
  await page
    .getByRole("button", { name: /Send for sign-off/i })
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1200);

  await humanClick(
    page,
    page.getByRole("button", { name: /Send for sign-off/i }),
  );
  await page
    .getByText(/Waiting for sign-off/i)
    .first()
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdResult(page, 2500);

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(false, durationSec);
}

/** S05 · Ask, and be stopped (18 s). */
async function recordS05(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S05 · Ask, and be stopped...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S05",
    title: "Ask, and be stopped",
    file: "s05-arjun-blocked.webm",
    targetDurationSec: 18,
  });

  await signInAs(page, "Arjun Rao", { underMorePeople: true });
  await page
    .getByText(/sign-off needs you/i)
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Arjun Rao", "Junior approver · ₹3,000 limit");
  await holdSettle(page, 1500);

  await startVoiceSession(page);
  await sendVoiceLine(page, rec, "What needs me today?");
  await holdResult(page, 2500);

  await humanClick(page, page.getByRole("button", { name: /^Stop$/i }));
  await page
    .getByText(/Conversation saved/i)
    .waitFor({ state: "visible", timeout: 15_000 });
  await page.waitForTimeout(700);
  await humanClick(page, page.getByRole("button", { name: /^Done$/i }));
  await page.waitForTimeout(700);

  await humanClick(page, page.locator('a[href^="/sign-offs/"]').first());
  await page
    .getByRole("button", { name: /^Approve$/i })
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1200);

  await humanClick(page, page.getByRole("button", { name: /^Approve$/i }));
  await page
    .getByText(/approval limit/i)
    .first()
    .waitFor({ state: "visible", timeout: 15_000 });
  rec.markZoom("Over approval limit red banner");
  await holdResult(page, 3200);

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(false, durationSec);
}

/** S06 · Two sign-offs (18 s). */
async function recordS06(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S06 · Two sign-offs...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S06",
    title: "Two sign-offs",
    file: "s06-two-signoffs.webm",
    targetDurationSec: 18,
  });

  // Part 1: Sunrise Hotel FM (Client)
  await signInAs(page, "Sunrise Hotel FM");
  await page
    .getByText(/1 sign-off needs you/i)
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Sunrise Hotel FM", "Client");
  await holdSettle(page, 1300);

  await humanClick(page, page.locator('a[href^="/sign-offs/"]').first());
  await page
    .getByText(/11,500/)
    .first()
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1200);
  await smoothScroll(page, 260, 12, 90);
  await holdSettle(page, 1200);

  await humanClick(page, page.getByRole("button", { name: /^Approve$/i }));
  await page
    .getByText(/other sign-off is still needed/i)
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdResult(page, 2500);
  rec.endSegment();

  // Part 2: Ibrahim (Approver) by voice + one tap
  await signInAs(page, "Ibrahim");
  await page
    .getByText(/1 sign-off needs you/i)
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Ibrahim", "Approver & expert");
  await holdSettle(page, 1200);

  await startVoiceSession(page);
  let dialogOpened = false;
  for (let attempt = 1; attempt <= 2; attempt++) {
    const res = await sendVoiceLine(
      page,
      rec,
      attempt === 1 ? "Approve it." : "Approve the Sunrise Hotel sign-off.",
      { expectDialog: true },
    );
    if (res.dialogVisible) {
      dialogOpened = true;
      break;
    }
  }

  if (dialogOpened) {
    rec.markZoom("Approve this sign-off? ₹11,500 popup");
    await holdSettle(page, 2000);
    await humanClick(page, page.getByRole("button", { name: /^Yes, / }));
    await page
      .getByRole("heading", { name: /^Approved$/i })
      .waitFor({ state: "visible", timeout: 15_000 });
    await holdResult(page, 2800);
  } else {
    // Fallback if voice dialog didn't trigger
    await humanClick(page, page.getByRole("button", { name: /^Stop$/i }));
    await humanClick(page, page.getByRole("button", { name: /^Done$/i }));
    await humanClick(page, page.locator('a[href^="/sign-offs/"]').first());
    rec.markZoom("Approve ₹11,500 sign-off");
    await holdSettle(page, 1500);
    await humanClick(page, page.getByRole("button", { name: /^Approve$/i }));
    await holdResult(page, 2500);
  }

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(!dialogOpened, durationSec);
}

/** S07 · Post it (10 s). */
async function recordS07(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S07 · Post it...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S07",
    title: "Post it",
    file: "s07-post-it.webm",
    targetDurationSec: 10,
  });

  await signInAs(page, "Yogesh");
  await page
    .getByText(/Post it to the systems/i)
    .first()
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Yogesh", "Worker");
  await holdSettle(page, 1500);

  await humanClick(
    page,
    page.getByRole("link", { name: /Post it to the systems/i }).first(),
  );
  await page
    .getByRole("button", { name: /Post change/i })
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1200);

  await humanClick(page, page.getByRole("button", { name: /Post change/i }));
  await page
    .getByText(/Posted and verified/i)
    .first()
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.markZoom("Posted and verified + external references");
  await holdResult(page, 3200);

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(false, durationSec);
}

/** S08 · Proof for operations (20 s). */
async function recordS08(browser: Browser): Promise<SceneManifestEntry> {
  console.log("Recording S08 · Proof for operations...");
  const { context, page } = await openSceneContext(browser);
  const rec = new SceneRecorder({
    id: "S08",
    title: "Proof for operations",
    file: "s08-ops-proof.webm",
    targetDurationSec: 20,
  });

  await signInAs(page, "Somureddy");
  await page
    .getByText(/Live business systems/i)
    .first()
    .waitFor({ state: "visible", timeout: 20_000 });
  rec.beginSegment("Somureddy", "Administrator");
  await holdSettle(page, 1800);

  // 1. Live business systems
  await humanClick(page, page.getByRole("link", { name: /Live business systems/i }));
  await page
    .getByText(/WO-1001/i)
    .first()
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1500);
  await smoothScroll(page, 360, 12, 90);
  await holdResult(page, 2500);

  // 2. Back -> Dashboard -> Conversations -> Yogesh's transcript
  await humanClick(page, page.getByLabel("Back"));
  await page.waitForTimeout(600);
  await humanClick(
    page,
    page.getByRole("navigation", { name: "Main" }).getByRole("link", {
      name: /Dashboard/i,
    }),
  );
  await holdSettle(page, 1000);

  await humanClick(page, page.getByRole("tab", { name: /^Conversations$/i }));
  await page
    .getByRole("link", { name: /by Yogesh/i })
    .first()
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1000);

  await humanClick(
    page,
    page.getByRole("link", { name: /by Yogesh/i }).first(),
  );
  await page
    .getByLabel("Transcript")
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1000);
  await smoothScroll(page, 380, 14, 80);
  await holdResult(page, 2000);

  // 3. Back -> Money tab (Approved ₹11,500 + Speed numbers)
  await humanClick(page, page.getByLabel("Back"));
  await page.waitForTimeout(600);
  await humanClick(page, page.getByRole("tab", { name: /^Money$/i }));
  await page
    .getByText(/11,500/)
    .first()
    .waitFor({ state: "visible", timeout: 15_000 });
  await holdSettle(page, 1500);
  await smoothScroll(page, 260, 10, 80);
  await holdResult(page, 2800);

  rec.endSegment();
  const { durationSec } = await saveSceneVideo(context, page, rec.file);
  return rec.toManifestEntry(false, durationSec);
}

function cleanStaleTempClips(): void {
  if (!fs.existsSync(CLIPS_DIR)) return;
  for (const name of fs.readdirSync(CLIPS_DIR)) {
    if (name.startsWith("page@") && name.endsWith(".webm")) {
      fs.rmSync(path.join(CLIPS_DIR, name), { force: true });
    }
  }
}

async function main(): Promise<void> {
  console.log(`Accord video capture starting against ${APP_URL}`);
  cleanStaleTempClips();
  const api = await request.newContext();
  await resetDemoData(api);

  const browser = await chromium.launch({
    headless: true,
    slowMo: 120,
  });

  const scenes: SceneManifestEntry[] = [];
  try {
    scenes.push(await recordS01(browser));
    scenes.push(await recordS02(browser, api));
    scenes.push(await recordS03(browser));
    scenes.push(await recordS04(browser));
    scenes.push(await recordS05(browser));
    scenes.push(await recordS06(browser));
    scenes.push(await recordS07(browser));
    scenes.push(await recordS08(browser));
  } finally {
    await browser.close();
    await api.dispose();
    cleanStaleTempClips();
  }

  const manifest: CaptureManifest = {
    capturedAt: new Date().toISOString(),
    appUrl: APP_URL,
    viewport: { width: 1440, height: 900 },
    scenes,
  };
  const manifestPath = path.join(CLIPS_DIR, "manifest.json");
  fs.writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, "utf8");
  console.log(`\nCapture complete! Saved ${scenes.length} clips and ${manifestPath}.`);
}

main().catch((err) => {
  console.error("Capture failed:", err);
  process.exit(1);
});
