import { expect, test } from "@playwright/test";
import { PHONE_VIEWPORT, resetStack, signInAs, snap } from "./helpers";

test("voice (typed) 3->4 correction, stored transcript, then ops money and speed", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  await resetStack(page);

  // 1. Voice consent + 3->4 correction via the typed fallback on WO-1001
  await signInAs(page, "Yogesh");
  await page.getByRole("button", { name: /Start talking/i }).click();
  await page.getByRole("button", { name: /I agree, start listening/i }).click();

  const input = page.getByLabel("Type to Accord");
  await expect(input).toBeVisible();

  await input.fill("add 3 extra units on 10 December");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Shall I open a change record/i)).toBeVisible();

  await input.fill("yes");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Evaluated revision 1/i)).toBeVisible();

  await input.fill("no, make it 4");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Evaluated revision 2/i)).toBeVisible();
  await snap(page, "11-worker-voice");
  await expect(
    page.getByRole("link", { name: /Open the change/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Stop", exact: true }).click();

  // 2. Ending the session says what was kept; the transcript is one tap away
  const saved = page.getByRole("dialog", { name: "Conversation saved" });
  await expect(saved).toBeVisible();
  await snap(page, "12-session-saved");
  await saved.getByRole("link", { name: "Read the transcript" }).click();
  await expect(
    page.getByRole("list", { name: "Transcript" }).getByText(/make it 4/i),
  ).toBeVisible();
  await snap(page, "13-transcript");

  // 3. Operations sees everyone's conversations, the ledger and the speed numbers
  await signInAs(page, "Priya Nair");
  await page.getByRole("link", { name: "Dashboard" }).click();
  await page.getByRole("tab", { name: "Conversations" }).click();
  await expect(page.getByText(/by Yogesh/i).first()).toBeVisible();
  await page.getByRole("tab", { name: "Money" }).click();
  await expect(page.getByText(/First-audio latency/i)).toBeVisible();
  await snap(page, "14-ops-money");

  // 4. Profile: language and the way out
  await page.getByRole("link", { name: "Profile" }).click();
  await expect(page.getByRole("radio", { name: "हिन्दी" })).toBeVisible();
  await snap(page, "15-profile");
});
