import { expect, test } from "@playwright/test";
import { PHONE_VIEWPORT, resetStack, signInAs, snap } from "./helpers";

test("starter tasks: each account opens to its own work, and a spoken approval needs one tap", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  await resetStack(page, { demoTasks: true });

  // Yogesh (worker): his job, with its three open changes as task cards
  await signInAs(page, "Yogesh");
  await expect(
    page.getByRole("button", { name: "Job WO-1001" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    page.getByRole("link", { name: /Open change: Client and approver/ }),
  ).toHaveCount(2);
  await expect(
    page.getByRole("link", { name: /Open change: The expert/ }),
  ).toBeVisible();
  await snap(page, "20-home-worker");

  // Sunrise (client): two sign-offs
  await signInAs(page, "Sunrise Hotel FM");
  await expect(
    page.getByRole("heading", { name: /2 sign-offs need you/i }),
  ).toBeVisible();
  await snap(page, "21-home-client");

  // Ibrahim (approver + expert): one sign-off and one question
  await signInAs(page, "Ibrahim");
  await expect(
    page.getByRole("heading", { name: /1 sign-off and 1 question need you/i }),
  ).toBeVisible();
  await snap(page, "22-home-approver");

  // She says "approve it": Accord puts the decision on screen, her tap records it
  await page.getByRole("button", { name: /Start talking/i }).click();
  await page.getByRole("button", { name: /I agree, start listening/i }).click();
  await page.getByLabel("Type to Accord").fill("approve it");
  await page.getByRole("button", { name: "Send" }).click();
  const sheet = page.getByRole("dialog", { name: /Approve this sign-off/i });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByText("₹10,800")).toBeVisible();
  await page.screenshot({ path: "test-results/screens/23-decision-popup.png" });
  await sheet.getByRole("button", { name: "Yes, approve" }).click();
  await expect(page.getByRole("heading", { name: "Approved" })).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(
    page.getByRole("heading", { name: /1 question needs you/i }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  await page.getByRole("button", { name: "Done" }).click();

  // Profile is the left tab: who you are comes from your account, not a menu of roles
  await page.getByRole("link", { name: "Profile" }).click();
  await expect(page.getByText("Approver & Expert")).toBeVisible();
  await expect(page.getByText("ibrahim@gmail.com")).toBeVisible();
  await snap(page, "24-profile");

  // Switching account goes back to the front door, where earlier accounts are one tap away
  await page.getByRole("button", { name: "Switch account" }).click();
  await expect(
    page.getByRole("button", { name: "Continue as Yogesh" }),
  ).toBeVisible();
  await snap(page, "24b-switch-account");
  await page.getByRole("button", { name: "Use another account" }).click();
  await page.getByLabel("Work email").fill("somureddy@gmail.com");
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);

  // Dashboard is the right tab
  await page.getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await snap(page, "25-dashboard");
});
