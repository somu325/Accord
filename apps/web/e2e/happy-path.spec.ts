import { expect, test } from "@playwright/test";
import { PHONE_VIEWPORT, resetStack, signInAs, snap } from "./helpers";

test("happy path: write, correct 3->4, expert, two sign-offs, post", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  await resetStack(page);

  // 1. Yogesh lands on the voice home, on job WO-1001, and writes the change
  //    (the spoken path is covered in voice-and-ops)
  await signInAs(page, "Yogesh");
  await expect(
    page.getByRole("heading", { name: /What changed on site/i }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Job WO-1001" }),
  ).toHaveAttribute("aria-pressed", "true");
  await snap(page, "01-worker-talk");

  await page.getByRole("link", { name: "Write it instead" }).click();
  await expect(
    page.getByRole("heading", { name: "Write the change" }),
  ).toBeVisible();
  await page.locator("#qty-0").fill("3");
  await page.locator("#assets-0").fill("AC-B1, AC-B2, AC-B3");
  await page.getByRole("button", { name: "+ Add another item" }).click();
  await page.locator("#item-1").selectOption("gas_topup");
  await page.locator("#assets-1").fill("AC-07");
  await page.getByLabel("Needed by").fill("2026-12-10");
  await page.getByLabel("Replace part").fill("R-22");
  await page.getByLabel("With", { exact: true }).fill("R-410A");
  await page.getByRole("button", { name: "Save change" }).click();
  await expect(page.getByText("Version 1", { exact: true })).toBeVisible();

  // Correct 3 -> 4: a new version, earlier sign-offs no longer count
  await page.getByRole("button", { name: "Correct something" }).click();
  await page.locator("#qty-0").fill("4");
  await page.getByRole("button", { name: "Save correction" }).click();
  await expect(page.getByText(/no longer count/i)).toBeVisible();
  await snap(page, "02-worker-change-card");

  // Check -> choose expedited -> read back -> confirm -> with an expert
  await page
    .getByRole("button", { name: "Check against the agreement" })
    .click();
  await expect(page.getByText(/11,500/).first()).toBeVisible();
  await snap(page, "03-worker-options");

  await page.getByRole("button", { name: /Choose expedited/i }).click();
  await expect(
    page.getByRole("heading", { name: /Read it back/i }),
  ).toBeVisible();
  await snap(page, "04-worker-readback");
  await page.getByRole("button", { name: /Yes, that.s right/i }).click();
  await expect(page.getByText(/With an expert/i).first()).toBeVisible();

  // 2. Anil accepts
  await signInAs(page, "Anil Sharma");
  await expect(
    page.getByRole("heading", { name: /1 question needs you/i }),
  ).toBeVisible();
  await snap(page, "05-specialist-home");
  await page.getByRole("link", { name: /hvac\.refrigerant/i }).click();
  await expect(
    page.getByRole("heading", { name: /Can this go ahead/i }),
  ).toBeVisible();
  await snap(page, "05b-expert-question");
  await page.getByRole("button", { name: "Accept", exact: true }).click();
  await page.getByRole("button", { name: "Confirm decision" }).click();
  await expect(page.getByRole("heading", { name: "Accepted" })).toBeVisible();
  await expect(page.getByText(/Decision recorded/i)).toBeVisible();
  await snap(page, "05c-expert-done");

  // 3. Yogesh sends it for sign-off
  await signInAs(page, "Yogesh");
  await page
    .getByRole("link", { name: /Open change: Send it for sign-off/ })
    .click();
  await page.getByRole("button", { name: "Send for sign-off" }).click();
  await expect(page.getByText(/Waiting for sign-off/i)).toBeVisible();

  // 4. Customer approves
  await signInAs(page, "Sunrise Hotel FM");
  await expect(
    page.getByRole("heading", { name: /1 sign-off needs you/i }),
  ).toBeVisible();
  await snap(page, "06-customer-home");
  await page.getByRole("link", { name: /Sunrise Hotel/ }).click();
  await snap(page, "06b-sign-off");
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Approved" })).toBeVisible();
  await expect(page.getByText(/other sign-off is still needed/i)).toBeVisible();
  await snap(page, "06c-approved");

  // 5. Business approver approves -> authorized
  await signInAs(page, "Ibrahim");
  await page.getByRole("link", { name: /Sunrise Hotel/ }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText(/authorized/i)).toBeVisible();

  // 6. Yogesh posts -> verified
  await signInAs(page, "Yogesh");
  await page.getByRole("link", { name: /Open change: Post it/ }).click();
  await page.getByRole("button", { name: "Post change" }).click();
  await expect(page.getByText(/Posted and verified/i)).toBeVisible();
  await snap(page, "07-worker-posted");

  // 7. The money is on Yogesh's own ledger, and the customer's
  await page.getByRole("link", { name: "Back to home" }).click();
  await page.getByRole("link", { name: "Dashboard" }).click();
  await page.getByRole("tab", { name: "Money" }).click();
  await expect(page.getByText(/11,500/).first()).toBeVisible();
  await snap(page, "08-worker-ledger");
  await signInAs(page, "Sunrise Hotel FM");
  await page.getByRole("link", { name: "Dashboard" }).click();
  await page.getByRole("tab", { name: "Money" }).click();
  await expect(page.getByText(/11,500/).first()).toBeVisible();
});
