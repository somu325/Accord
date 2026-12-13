import { expect, test } from "@playwright/test";
import { PHONE_VIEWPORT, resetStack, signInAs } from "./helpers";

test("stale sign-off: correcting after approval cancels it and hides posting", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  await resetStack(page);

  await signInAs(page, "Yogesh");
  await page.getByRole("link", { name: "Write it instead" }).click();
  await page.locator("#qty-0").fill("3");
  await page.locator("#assets-0").fill("AC-B1, AC-B2, AC-B3");
  await page.getByLabel("Needed by").fill("2026-12-10");
  await page.getByRole("button", { name: "Save change" }).click();
  await page
    .getByRole("button", { name: "Check against the agreement" })
    .click();
  await page.getByRole("button", { name: /Choose standard/i }).click();
  await page.getByRole("button", { name: /Yes, that.s right/i }).click();
  await page.getByRole("button", { name: "Send for sign-off" }).click();

  // Customer approves -> authorized (below the business threshold)
  await signInAs(page, "Sunrise Hotel FM");
  await page.getByRole("link", { name: /Sunrise Hotel/ }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText(/authorized/i)).toBeVisible();

  // Yogesh corrects the quantity -> sign-off cancelled, posting not offered
  await signInAs(page, "Yogesh");
  await page.getByRole("link", { name: /Open change: Post it/ }).click();
  await page.getByRole("button", { name: "Correct something" }).click();
  await page.locator("#qty-0").fill("4");
  await page.getByRole("button", { name: "Save correction" }).click();
  await expect(page.getByText(/no longer count/i)).toBeVisible();
  await expect(page.getByRole("button", { name: "Post change" })).toHaveCount(
    0,
  );

  await page.getByRole("tab", { name: "History" }).click();
  await expect(page.getByText(/superseded/i).first()).toBeVisible();
});
