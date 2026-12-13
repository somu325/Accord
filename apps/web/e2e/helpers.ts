import { expect, type Page } from "@playwright/test";

export const PHONE_VIEWPORT = { width: 390, height: 844 };

export async function resetStack(
  page: Page,
  { demoTasks = false }: { demoTasks?: boolean } = {},
): Promise<void> {
  const loginRes = await page.request.post("/api/v1/auth/dev-login", {
    data: { user_id: "u_admin" },
  });
  expect(loginRes.ok()).toBeTruthy();
  const body = (await loginRes.json()) as { data: { token: string } };
  const resetRes = await page.request.post("/api/v1/admin/test-reset", {
    params: { demo_tasks: demoTasks },
    headers: { Authorization: `Bearer ${body.data.token}` },
  });
  expect(resetRes.ok()).toBeTruthy();
}

/** Work emails of the seeded accounts; the app works out each person's roles from theirs. */
export const EMAILS: Record<string, string> = {
  Yogesh: "yogesh@gmail.com",
  "Sunrise Hotel FM": "sunrisehotel.fm@gmail.com",
  Ibrahim: "ibrahim@gmail.com",
  Somureddy: "somureddy@gmail.com",
  "Anil Sharma": "anil@gmail.com",
  "Arjun Rao": "arjun@gmail.com",
  "Priya Nair": "priya@gmail.com",
};

/**
 * Starts a fresh session at the front door. Someone who signed in on this browser before is
 * one tap away ("Continue as …"); anyone else signs in with their work email.
 */
export async function signInAs(page: Page, displayName: string): Promise<void> {
  await page.goto("/login");
  await page.evaluate(() => window.sessionStorage.clear());
  await page.goto("/login");
  await expect(
    page.getByRole("heading", { name: "Welcome to Accord" }),
  ).toBeVisible();
  const known = page.getByRole("button", {
    name: `Continue as ${displayName}`,
  });
  if (await known.isVisible()) {
    await known.click();
  } else {
    const another = page.getByRole("button", { name: "Use another account" });
    if (await another.isVisible()) await another.click();
    await page.getByLabel("Work email").fill(EMAILS[displayName] ?? "");
    await page.getByRole("button", { name: "Continue", exact: true }).click();
  }
  // Wait for their home, so the next assertion cannot match the previous page.
  await page.waitForURL((url) => url.pathname === "/");
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

/** Full-page screenshot once every loader is gone, taken from the top of the page. */
export async function snap(page: Page, name: string): Promise<void> {
  await page.waitForLoadState("networkidle");
  await expect(page.locator("[data-loading]")).toHaveCount(0);
  // Let screens finish sliding in (looping animations, like a pulse, never finish).
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (a) =>
          a.effect?.getComputedTiming().iterations === Infinity ||
          a.playState !== "running",
      ),
  );
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: `test-results/screens/${name}.png`,
    fullPage: true,
  });
}
