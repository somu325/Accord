import { expect, test } from "@playwright/test";
import { PHONE_VIEWPORT, resetStack, signInAs, snap } from "./helpers";

test("blocked path: Arjun over-limit approval is denied and change remains awaiting authorization", async ({
  page,
}) => {
  await page.setViewportSize(PHONE_VIEWPORT);
  await resetStack(page);

  // Create & advance demo change to awaiting_authorization via API for fast setup
  const login = async (userId: string) => {
    const r = await page.request.post("/api/v1/auth/dev-login", {
      data: { user_id: userId },
    });
    return ((await r.json()) as { data: { token: string } }).data.token;
  };
  const raviToken = await login("u_worker_ravi");
  const anilToken = await login("u_spec_anil");

  const chgRes = await page.request.post("/api/v1/changes", {
    headers: { Authorization: `Bearer ${raviToken}` },
    data: {
      job_id: "WO-1001",
      slots: {
        change_type: {
          value: "addition",
          status: "proposed",
          source: "manual",
        },
        items: {
          value: [
            {
              rate_code: "svc_extra_unit",
              description: "Banquet extra units",
              quantity: { value: 4, unit: "unit" },
              asset_ids: ["AC-B1", "AC-B2", "AC-B3", "AC-B4"],
            },
            {
              rate_code: "gas_topup",
              description: "Gas top-up",
              quantity: { value: 1, unit: "unit" },
              asset_ids: ["AC-07"],
            },
          ],
          status: "proposed",
          source: "manual",
        },
        requested_date: {
          value: "2026-12-10",
          status: "proposed",
          source: "manual",
        },
        substitution: {
          value: { from_item: "R-22", to_item: "R-410A" },
          status: "proposed",
          source: "manual",
        },
      },
    },
  });
  const chgId = (
    (await chgRes.json()) as { data: { change: { change_id: string } } }
  ).data.change.change_id;

  const evRes = await page.request.post(`/api/v1/changes/${chgId}/evaluate`, {
    headers: { Authorization: `Bearer ${raviToken}` },
    data: { revision: 1 },
  });
  const opts = (
    (await evRes.json()) as {
      data: { options: { kind: string; option_id: string }[] };
    }
  ).data.options;
  const expId = opts.find((o) => o.kind === "expedited")?.option_id ?? "";

  const selRes = await page.request.post(
    `/api/v1/changes/${chgId}/select-option`,
    {
      headers: { Authorization: `Bearer ${raviToken}` },
      data: { revision: 1, option_id: expId, confirmed: true },
    },
  );
  const caseId = (
    (await selRes.json()) as { data: { created_review: { case_id: string } } }
  ).data.created_review.case_id;

  await page.request.post(`/api/v1/reviews/${caseId}/decision`, {
    headers: { Authorization: `Bearer ${anilToken}` },
    data: {
      status: "accepted",
      recommendation: "OK",
      conditions: [],
      evidence_refs: ["KN-001"],
    },
  });

  await page.request.post("/api/v1/approvals", {
    headers: { Authorization: `Bearer ${raviToken}` },
    data: { change_id: chgId, revision: 1, option_id: expId },
  });

  // Arjun asks Accord what needs him: a read-only spoken briefing (typed here)
  await signInAs(page, "Arjun Rao");
  await page.getByRole("button", { name: /Start talking/i }).click();
  await page.getByRole("button", { name: /I agree, start listening/i }).click();
  const input = page.getByLabel("Type to Accord");
  await input.fill("what needs me today?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/1 thing needs you/i)).toBeVisible();
  await snap(page, "09-approver-briefing");
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Conversation saved" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();

  // Arjun tries to approve ₹11,500 above his limit -> denied banner shown
  await page.getByRole("link", { name: /Sunrise Hotel/ }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(/approval limit/i);

  // Operations home confirms the change is still waiting for sign-off
  await signInAs(page, "Priya Nair");
  await expect(page.getByText(/awaiting sign-off/i).first()).toBeVisible();
  await snap(page, "10-ops-home");
});
