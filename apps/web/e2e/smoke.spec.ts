import { expect, test } from "@playwright/test";
import { snap } from "./helpers";

test("the front door asks only for a work email, and an unknown one is turned away", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  const health = await page.request.get("/api/v1/health");
  expect(((await health.json()) as { status: string }).status).toBe("ok");

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Welcome to Accord" }),
  ).toBeVisible();
  // No list of people or roles: what you see comes from your own account.
  await expect(page.getByText(/Ibrahim|Yogesh|Approver/)).toHaveCount(0);
  await snap(page, "00-desktop-welcome");

  await page.getByLabel("Work email").fill("nobody.accord@gmail.com");
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "We couldn't find an account with that email.",
  );
});
