import { expect, test, type Page } from "@playwright/test";
import { PHONE_VIEWPORT, snap } from "./helpers";

/** Sign in with a work email, from a clean front door. */
async function signInWithEmail(page: Page, email: string): Promise<void> {
  await page.goto("/login");
  await page.evaluate(() => window.sessionStorage.clear());
  await page.goto("/login");
  const another = page.getByRole("button", { name: "Use another account" });
  if (await another.isVisible()) await another.click();
  await page.getByLabel("Work email").fill(email);
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForURL((url) => url.pathname === "/");
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

async function addPerson(
  page: Page,
  person: { name: string; email: string; roles: RegExp[] },
): Promise<void> {
  await page.getByLabel("Name", { exact: true }).fill(person.name);
  await page.getByLabel("Work email").fill(person.email);
  for (const role of person.roles) {
    await page.getByRole("checkbox", { name: role }).check({ force: true });
  }
}

test("a new organization: the admin sets up a team, a client and a job, and the change posts", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  // Emails are unique across Accord, so every run makes its own organization.
  const run = Date.now().toString(36);
  const mail = (who: string) => `${who}.${run}@coolair.test`;

  // 1. Anyone can start an organization from the front door, and becomes its admin
  await page.goto("/login");
  await page.getByRole("link", { name: "Create an organization" }).click();
  await expect(
    page.getByRole("heading", { name: "Create your organization" }),
  ).toBeVisible();
  await page.getByLabel("Organization name").fill("Coolair Services");
  await page.getByLabel("Your name").fill("Asha Rao");
  await page.getByLabel("Your work email").fill(mail("asha"));
  await snap(page, "11-create-organization");
  await page.getByRole("button", { name: "Create organization" }).click();
  await page.waitForURL((url) => url.pathname === "/");
  await expect(
    page.getByRole("heading", { name: "Set up Coolair Services" }),
  ).toBeVisible();
  await expect(page.getByText("0 of 6 done")).toBeVisible();
  await expect(page.getByRole("link", { name: "Team" })).toBeVisible();
  await snap(page, "12-admin-setup-checklist");

  // 2. The checklist opens each step: a technician first
  await page.getByRole("link", { name: /Add a technician/ }).click();
  await expect(
    page.getByRole("checkbox", { name: /^Technician/ }),
  ).toBeChecked();
  await addPerson(page, { name: "Vikram", email: mail("vikram"), roles: [] });
  await page.getByRole("button", { name: "Add person" }).click();
  await expect(page.getByText(/Vikram/).first()).toBeVisible();

  // An approver who is also the refrigerant expert
  await page.getByRole("link", { name: "Add a person" }).click();
  await addPerson(page, {
    name: "Nadia",
    email: mail("nadia"),
    roles: [/^Approver/, /^Expert/],
  });
  // Smart defaults: a starting limit, and every topic until narrowed
  await expect(page.getByLabel("Can sign off up to (₹)")).toHaveValue("25,000");
  await expect(
    page.getByRole("button", { name: "Refrigerant swaps" }),
  ).toHaveAttribute("aria-pressed", "true");
  await snap(page, "13-admin-add-person");
  await page.getByRole("button", { name: "Add person" }).click();
  await expect(page.getByText("Approver & Expert").first()).toBeVisible();

  // 3. A client, on the HVAC plan
  await page.getByRole("tab", { name: "Clients" }).click();
  await page.getByRole("link", { name: "Add a client" }).click();
  await page.getByLabel("Client name").fill("Lakeview Mall");
  await page.getByLabel("Units covered").fill("8");
  await page.getByRole("button", { name: "Add client" }).click();
  await expect(page.getByText("HVAC maintenance · 8 units")).toBeVisible();

  // ... and the person who signs off for them
  await page.getByRole("tab", { name: "People" }).click();
  await page.getByRole("link", { name: "Add a person" }).click();
  await addPerson(page, {
    name: "Lakeview FM",
    email: mail("fm"),
    roles: [/^Client contact/],
  });
  await page
    .getByLabel("Signs off for")
    .selectOption({ label: "Lakeview Mall" });
  await page.getByRole("button", { name: "Add person" }).click();
  await expect(page.getByText("Lakeview FM").first()).toBeVisible();
  await snap(page, "14-admin-team");

  // 4. A job for the technician
  await page.getByRole("tab", { name: "Jobs" }).click();
  await page.getByRole("link", { name: "Book a job" }).click();
  await page.getByLabel("Client").selectOption({ label: "Lakeview Mall" });
  await page.getByLabel("Technician").selectOption({ label: "Vikram" });
  await page.getByRole("button", { name: "Book job" }).click();
  await expect(page.getByText(/Job WO-1001/)).toBeVisible();
  await snap(page, "15-admin-jobs");

  // Setup done: the checklist steps aside
  await page.getByRole("link", { name: "Home" }).click();
  await expect(
    page.getByRole("heading", { name: "Set up Coolair Services" }),
  ).toHaveCount(0);

  // 5. The technician sees only their job, and writes the change
  await signInWithEmail(page, mail("vikram"));
  await expect(page.getByRole("link", { name: "Team" })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Job WO-1001" }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("link", { name: "Write it instead" }).click();
  await page.locator("#qty-0").fill("4");
  await page.locator("#assets-0").fill("AC-B1, AC-B2, AC-B3, AC-B4");
  await page.getByRole("button", { name: "+ Add another item" }).click();
  await page.locator("#item-1").selectOption("gas_topup");
  await page.locator("#assets-1").fill("AC-07");
  await page.getByLabel("Needed by").fill("2026-12-10");
  await page.getByLabel("Replace part").fill("R-22");
  await page.getByLabel("With", { exact: true }).fill("R-410A");
  await page.getByRole("button", { name: "Save change" }).click();
  await page
    .getByRole("button", { name: "Check against the agreement" })
    .click();
  await expect(page.getByText(/11,500/).first()).toBeVisible();
  await page.getByRole("button", { name: /Choose expedited/i }).click();
  await page.getByRole("button", { name: /Yes, that.s right/i }).click();
  await expect(page.getByText(/With an expert/i).first()).toBeVisible();

  // 6. The expert accepts
  await signInWithEmail(page, mail("nadia"));
  await page.getByRole("link", { name: /hvac\.refrigerant/i }).click();
  await page.getByRole("button", { name: "Accept", exact: true }).click();
  await page.getByRole("button", { name: "Confirm decision" }).click();
  await expect(page.getByText(/Decision recorded/i)).toBeVisible();

  // 7. Sent for sign-off; the client and the approver sign
  await signInWithEmail(page, mail("vikram"));
  await page
    .getByRole("link", { name: /Open change: Send it for sign-off/ })
    .click();
  await page.getByRole("button", { name: "Send for sign-off" }).click();
  await expect(page.getByText(/Waiting for sign-off/i)).toBeVisible();

  await signInWithEmail(page, mail("fm"));
  await page.getByRole("link", { name: /Lakeview Mall/ }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Approved" })).toBeVisible();

  await signInWithEmail(page, mail("nadia"));
  await page.getByRole("link", { name: /Lakeview Mall/ }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText(/authorized/i)).toBeVisible();

  // 8. Posted to this organization's own systems
  await signInWithEmail(page, mail("vikram"));
  await page.getByRole("link", { name: /Open change: Post it/ }).click();
  await page.getByRole("button", { name: "Post change" }).click();
  await expect(page.getByText(/Posted and verified/i)).toBeVisible();
});

test("one tap fills a new organization, and the admin tries it as each person", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  const run = Date.now().toString(36);

  await page.goto("/create");
  await page.getByLabel("Organization name").fill("Brightfix Repairs");
  await page.getByLabel("Your name").fill("Meena Iyer");
  await page.getByLabel("Your work email").fill(`meena.${run}@brightfix.test`);
  await page.getByRole("button", { name: "Create organization" }).click();
  await page.waitForURL((url) => url.pathname === "/");

  await page.getByRole("button", { name: "Fill it in for me" }).click();
  await expect(
    page.getByRole("heading", { name: "Try it as your team" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Set up Brightfix Repairs" }),
  ).toHaveCount(0);
  await snap(page, "16-sample-team");

  // The technician has a job waiting
  await page.getByRole("button", { name: "Sign in as Yogesh" }).click();
  await expect(
    page.getByRole("button", { name: "Job WO-1001" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("link", { name: "Team" })).toHaveCount(0);

  // ... and the admin comes straight back
  await page.getByRole("link", { name: "Profile" }).click();
  await page.getByRole("button", { name: "Switch account" }).click();
  await page.getByRole("button", { name: /Continue as Meena Iyer/ }).click();
  await page.waitForURL((url) => url.pathname === "/");
  await expect(
    page.getByRole("heading", { name: "Try it as your team" }),
  ).toBeVisible();
});
