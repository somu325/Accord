import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import {
  type APIRequestContext,
  type Browser,
  type BrowserContext,
  type Locator,
  type Page,
} from "playwright";

export const APP_URL =
  process.env.ACCORD_DEMO_URL ?? "https://accord-web-s26dta2zia-el.a.run.app";

export const CLIPS_DIR = path.resolve(import.meta.dirname, "../clips");

export interface WaitInterval {
  startMs: number;
  endMs: number;
}

export interface ZoomMarker {
  atMs: number;
  label: string;
}

export interface SceneSegment {
  startMs: number;
  endMs: number;
  persona: string;
  role: string;
}

export interface SceneManifestEntry {
  id: string;
  title: string;
  file: string;
  targetDurationSec: number;
  actualDurationSec?: number;
  segments: SceneSegment[];
  waits: WaitInterval[];
  zooms: ZoomMarker[];
  usedFallback?: boolean;
}

export interface CaptureManifest {
  capturedAt: string;
  appUrl: string;
  viewport: { width: number; height: number };
  scenes: SceneManifestEntry[];
}

export class SceneRecorder {
  readonly id: string;
  readonly title: string;
  readonly file: string;
  readonly targetDurationSec: number;
  readonly startedAt: number;
  readonly segments: SceneSegment[] = [];
  readonly waits: WaitInterval[] = [];
  readonly zooms: ZoomMarker[] = [];
  private activeSegment: { startMs: number; persona: string; role: string } | null =
    null;

  constructor(params: {
    id: string;
    title: string;
    file: string;
    targetDurationSec: number;
  }) {
    this.id = params.id;
    this.title = params.title;
    this.file = params.file;
    this.targetDurationSec = params.targetDurationSec;
    this.startedAt = Date.now();
  }

  nowMs(): number {
    return Date.now() - this.startedAt;
  }

  beginSegment(persona: string, role: string): void {
    this.endSegment();
    this.activeSegment = { startMs: this.nowMs(), persona, role };
  }

  endSegment(): void {
    if (this.activeSegment) {
      const endMs = this.nowMs();
      if (endMs > this.activeSegment.startMs + 200) {
        this.segments.push({
          startMs: this.activeSegment.startMs,
          endMs,
          persona: this.activeSegment.persona,
          role: this.activeSegment.role,
        });
      }
      this.activeSegment = null;
    }
  }

  markZoom(label: string): void {
    this.zooms.push({ atMs: this.nowMs(), label });
  }

  addWait(startMs: number, endMs: number): void {
    if (endMs - startMs > 3000) {
      this.waits.push({ startMs, endMs });
    }
  }

  toManifestEntry(
    usedFallback = false,
    actualDurationSec?: number,
  ): SceneManifestEntry {
    this.endSegment();
    return {
      id: this.id,
      title: this.title,
      file: this.file,
      targetDurationSec: this.targetDurationSec,
      actualDurationSec,
      segments: this.segments,
      waits: this.waits,
      zooms: this.zooms,
      usedFallback,
    };
  }
}

export function probeDurationSec(filePath: string): number | undefined {
  try {
    const out = execFileSync(
      "ffprobe",
      [
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        filePath,
      ],
      { encoding: "utf8" },
    ).trim();
    const parsed = Number.parseFloat(out);
    if (Number.isFinite(parsed) && parsed > 0) {
      return Number(parsed.toFixed(3));
    }
  } catch {
    // ffprobe optional if not installed
  }
  return undefined;
}

export async function resetDemoData(api: APIRequestContext): Promise<void> {
  const loginRes = await api.post(`${APP_URL}/api/v1/auth/dev-login`, {
    headers: { "content-type": "application/json" },
    data: JSON.stringify({ user_id: "u_admin" }),
  });
  if (!loginRes.ok()) {
    throw new Error(
      `Admin dev-login failed: ${loginRes.status()} ${await loginRes.text()}`,
    );
  }
  const body = (await loginRes.json()) as { data?: { token?: string } };
  const token = body.data?.token;
  if (!token) {
    throw new Error("Admin dev-login did not return a token");
  }

  const resetRes = await api.post(`${APP_URL}/api/v1/admin/test-reset`, {
    headers: {
      Authorization: `Bearer ${token}`,
      "content-type": "application/json",
    },
    data: "",
  });
  if (!resetRes.ok()) {
    throw new Error(
      `Demo test-reset failed: ${resetRes.status()} ${await resetRes.text()}`,
    );
  }
  console.log("  [reset] Demo data reset cleanly.");
}

export async function openSceneContext(
  browser: Browser,
): Promise<{ context: BrowserContext; page: Page }> {
  fs.mkdirSync(CLIPS_DIR, { recursive: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2,
    recordVideo: {
      dir: CLIPS_DIR,
      size: { width: 1440, height: 900 },
    },
    reducedMotion: "no-preference",
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
    permissions: [],
  });
  const page = await context.newPage();
  return { context, page };
}

export async function saveSceneVideo(
  context: BrowserContext,
  page: Page,
  targetFileName: string,
): Promise<{ destPath: string; durationSec?: number }> {
  const video = page.video();
  await context.close();
  if (!video) {
    throw new Error(`No video recorded for ${targetFileName}`);
  }
  const rawPath = await video.path();
  const destPath = path.join(CLIPS_DIR, targetFileName);
  if (fs.existsSync(destPath)) {
    fs.unlinkSync(destPath);
  }
  fs.renameSync(rawPath, destPath);
  const durationSec = probeDurationSec(destPath);
  return { destPath, durationSec };
}

export async function holdSettle(page: Page, ms = 1500): Promise<void> {
  await page.waitForTimeout(ms);
}

export async function holdResult(page: Page, ms = 2500): Promise<void> {
  await page.waitForTimeout(ms);
}

export async function humanClick(page: Page, locator: Locator): Promise<void> {
  await locator.waitFor({ state: "visible", timeout: 20_000 });
  await locator.scrollIntoViewIfNeeded();
  await locator.hover();
  await page.waitForTimeout(300);
  await locator.click();
}

export async function smoothScroll(
  page: Page,
  deltaY: number,
  steps = 12,
  stepDelayMs = 80,
): Promise<void> {
  const perStep = deltaY / steps;
  for (let i = 0; i < steps; i++) {
    await page.mouse.wheel(0, perStep);
    await page.waitForTimeout(stepDelayMs);
  }
}

/** Work emails of the demo accounts: the app reads each person's roles from their account. */
const EMAILS: Record<string, string> = {
  "Yogesh": "yogesh@gmail.com",
  "Sunrise Hotel FM": "sunrisehotel.fm@gmail.com",
  "Ibrahim": "ibrahim@gmail.com",
  Somureddy: "somureddy@gmail.com",
  "Arjun Rao": "arjun@gmail.com",
};

export async function signInAs(
  page: Page,
  name: string,
  _options?: { underMorePeople?: boolean },
): Promise<void> {
  if (page.url().startsWith(APP_URL)) {
    await page.evaluate(() => {
      window.sessionStorage.clear();
      window.localStorage.clear();
    });
  }
  await page.goto(`${APP_URL}/login`, { waitUntil: "networkidle" });
  const email = page.getByLabel("Work email");
  await email.waitFor({ state: "visible", timeout: 15_000 });
  await humanClick(page, email);
  await email.pressSequentially(EMAILS[name] ?? "", { delay: 35 });
  await humanClick(page, page.getByRole("button", { name: "Continue", exact: true }));
  await page.waitForURL((url) => url.pathname === "/", { timeout: 20_000 });
  await page.waitForLoadState("networkidle");
}

export async function startVoiceSession(page: Page): Promise<void> {
  await humanClick(page, page.getByRole("button", { name: /Start talking/i }));
  const agreeBtn = page.getByRole("button", {
    name: /I agree, start listening/i,
  });
  await agreeBtn.waitFor({ state: "visible", timeout: 15_000 });
  await page.waitForTimeout(500);
  await humanClick(page, agreeBtn);
  await page.getByLabel("Type to Accord").waitFor({
    state: "visible",
    timeout: 30_000,
  });
  await page.waitForTimeout(600);
}

export async function sendVoiceLine(
  page: Page,
  recorder: SceneRecorder,
  line: string,
  options?: { expectDialog?: boolean; timeoutMs?: number },
): Promise<{ conversationText: string; dialogVisible: boolean }> {
  const timeoutMs = options?.timeoutMs ?? 60_000;
  const convo = page.getByLabel("Conversation");
  const prevAssistantCount = await convo
    .locator("div.items-end p")
    .count()
    .catch(() => 0);
  const prevText = ((await convo.textContent()) ?? "").trim();

  const input = page.getByLabel("Type to Accord");
  await input.waitFor({ state: "visible", timeout: 15_000 });
  await input.hover();
  await page.waitForTimeout(200);
  await input.fill(line);
  await page.waitForTimeout(250);
  await humanClick(page, page.getByRole("button", { name: "Send" }));

  const waitStartMs = recorder.nowMs();
  const deadline = Date.now() + timeoutMs;

  let sawNewReply = false;
  let lastText = prevText;
  let stableSince = Date.now();
  let dialogVisible = false;

  while (Date.now() < deadline) {
    const dialog = page.locator('[role="dialog"]');
    if (options?.expectDialog && (await dialog.isVisible().catch(() => false))) {
      const title = ((await dialog.textContent()) ?? "").trim();
      if (/Accept this|Approve this/i.test(title)) {
        dialogVisible = true;
        break;
      }
    }

    const curAssistantCount = await convo
      .locator("div.items-end p")
      .count()
      .catch(() => 0);
    const curText = ((await convo.textContent()) ?? "").trim();

    if (
      curAssistantCount > prevAssistantCount ||
      (curText !== prevText &&
        curText.length > prevText.length + line.length + 3)
    ) {
      sawNewReply = true;
    }

    if (curText !== lastText) {
      lastText = curText;
      stableSince = Date.now();
    } else if (sawNewReply && Date.now() - stableSince >= 2000) {
      break;
    }

    await page.waitForTimeout(250);
  }

  const waitEndMs = recorder.nowMs();
  // Exclude the 2s post-reply stability check when recording wait speedup intervals
  const effectiveEnd = dialogVisible ? waitEndMs : Math.max(waitStartMs, waitEndMs - 2000);
  recorder.addWait(waitStartMs, effectiveEnd);

  if (!sawNewReply && !dialogVisible) {
    throw new Error(`Timed out waiting for Accord reply to: "${line}"`);
  }

  return { conversationText: lastText, dialogVisible };
}
