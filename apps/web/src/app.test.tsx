import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ErrorBanner, MoneyDisplay, StatusBadge } from "./components/ui";
import { EnvelopeError } from "./api/client";
import { AuthProvider } from "./auth/auth-context";
import { VoiceProvider } from "./features/voice/voice-context";
import { TalkButton } from "./features/voice/voice-screen";

describe("shared UI components", () => {
  it("renders MoneyDisplay strictly via formatMoney", () => {
    render(<MoneyDisplay amountMinor={1150000} currency="INR" />);
    expect(screen.getByText(/11,500/)).toBeTruthy();
  });

  it("renders StatusBadge and EnvelopeError with message and next action", () => {
    const err = new EnvelopeError({
      status: "denied",
      httpStatus: 403,
      code: "APPROVAL_LIMIT_EXCEEDED",
      message: "This change total exceeds your approval limit.",
      nextAction: "Escalate to an approver with a higher limit.",
      correlationId: "cid-1",
    });
    render(
      <>
        <StatusBadge status="awaiting_authorization" />
        <ErrorBanner error={err} />
      </>,
    );
    expect(screen.getByText(/awaiting sign-off/i)).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain(
      "exceeds your approval limit",
    );
    expect(screen.getByRole("alert").textContent).toContain("Escalate");
  });

  it("never accesses microphone before explicit consent (CP-7.1)", () => {
    const getUserMedia = vi.fn();
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia },
      configurable: true,
    });
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <AuthProvider>
            <VoiceProvider>
              <TalkButton />
            </VoiceProvider>
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(getUserMedia).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /start talking/i }));
    // Tapping the mic only asks for consent; the microphone stays closed.
    expect(screen.getByRole("dialog", { name: /before accord listens/i }));
    expect(getUserMedia).not.toHaveBeenCalled();
  });
});

describe("change journey", () => {
  it("marks earlier steps done and stops at the blocked step", async () => {
    const { journeySteps } = await import("./components/journey");
    const steps = journeySteps("partially_failed", { involvesExpert: true });
    expect(steps.map((s) => `${s.key}:${s.status}`)).toEqual([
      "heard:done",
      "checked:done",
      "expert:done",
      "signed:done",
      "posted:blocked",
      "settled:upcoming",
    ]);
  });

  it("skips the expert step when no review was needed", async () => {
    const { journeySteps } = await import("./components/journey");
    const keys = journeySteps("awaiting_authorization", {
      involvesExpert: false,
    }).map((s) => s.key);
    expect(keys).not.toContain("expert");
  });
});

describe("voice transcript", () => {
  it("merges streamed chunks from the same speaker into one turn", async () => {
    const { INITIAL_VOICE_STATE, voiceReducer } =
      await import("./features/voice/protocol");
    let state = INITIAL_VOICE_STATE;
    for (const text of ["Shall I", " open", " a **change", " record**?"]) {
      state = voiceReducer(state, {
        type: "transcript",
        role: "assistant",
        text,
        final: true,
      });
    }
    state = voiceReducer(state, {
      type: "transcript",
      role: "user",
      text: "yes",
      final: true,
    });
    expect(state.turns).toEqual([
      { role: "assistant", text: "Shall I open a change record?" },
      { role: "user", text: "yes" },
    ]);
  });
});

describe("expert questions", () => {
  it("splits joined review reasons into readable lines", async () => {
    const { splitReasons } = await import("./lib/labels");
    expect(
      splitReasons("Needs retrofit (oil + seals).; Asset uses R-22.; "),
    ).toEqual(["Needs retrofit (oil + seals)", "Asset uses R-22"]);
  });
});

describe("spoken decisions", () => {
  it("turns a propose_decision result into a popup, and ignores anything else", async () => {
    const { decisionPromptFrom } = await import("./features/voice/protocol");
    const popup = decisionPromptFrom({
      type: "tool_result",
      call_id: "c1",
      name: "propose_decision",
      result: {
        status: "awaiting_tap",
        data: {
          decision_prompt: {
            kind: "sign_off",
            item_id: "apr_1",
            decision: "approve",
            title: "Sunrise Hotel",
            amount: "₹10,800",
          },
        },
      },
    });
    expect(popup).toEqual({
      kind: "sign_off",
      itemId: "apr_1",
      decision: "approve",
      title: "Sunrise Hotel",
      amount: "₹10,800",
      reason: null,
    });
    expect(
      decisionPromptFrom({
        type: "tool_result",
        call_id: "c2",
        name: "propose_decision",
        result: { status: "not_found", data: null },
      }),
    ).toBeNull();
    expect(
      decisionPromptFrom({
        type: "tool_result",
        call_id: "c3",
        name: "list_my_queue",
        result: { status: "awaiting_tap", data: {} },
      }),
    ).toBeNull();
  });
});
