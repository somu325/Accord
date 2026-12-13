import type { components } from "../api/schema";
import { cx, IconCheck } from "./ui";

type ChangeState = components["schemas"]["ChangeState"];

type StepStatus = "done" | "current" | "upcoming" | "blocked";
export type StepKey =
  "heard" | "checked" | "expert" | "signed" | "posted" | "settled";

const STEP_LABEL: Record<StepKey, string> = {
  heard: "Heard",
  checked: "Checked",
  expert: "Expert",
  signed: "Signed off",
  posted: "Posted",
  settled: "Settled",
};

/** Where each state sits on the journey: the step being worked on, and whether it is stuck. */
const POSITION: Record<ChangeState, { at: StepKey; blocked?: boolean }> = {
  draft: { at: "checked" },
  clarification: { at: "checked" },
  evaluated: { at: "signed" },
  specialist_review: { at: "expert" },
  awaiting_authorization: { at: "signed" },
  authorized: { at: "posted" },
  executing: { at: "posted" },
  partially_failed: { at: "posted", blocked: true },
  failed: { at: "posted", blocked: true },
  posted: { at: "settled" },
  completed: { at: "settled" },
  invoiced: { at: "settled" },
  reconciled: { at: "settled" },
  expired: { at: "signed", blocked: true },
  rejected: { at: "signed", blocked: true },
  cancelled: { at: "checked", blocked: true },
};

export function journeySteps(
  state: ChangeState,
  options: { involvesExpert: boolean; rejectedByExpert?: boolean },
): { key: StepKey; label: string; status: StepStatus }[] {
  const keys: StepKey[] = [
    "heard",
    "checked",
    ...(options.involvesExpert || state === "specialist_review"
      ? (["expert"] as StepKey[])
      : []),
    "signed",
    "posted",
    "settled",
  ];
  const position =
    state === "rejected" && options.rejectedByExpert
      ? { at: "expert" as StepKey, blocked: true }
      : POSITION[state];
  const currentIndex = Math.max(0, keys.indexOf(position.at));
  return keys.map((key, index) => {
    let status: StepStatus = "upcoming";
    if (state === "reconciled" || index < currentIndex) status = "done";
    else if (index === currentIndex)
      status = position.blocked ? "blocked" : "current";
    return { key, label: STEP_LABEL[key], status };
  });
}

export function Journey({
  state,
  involvesExpert,
  rejectedByExpert = false,
  compact = false,
}: {
  state: ChangeState;
  involvesExpert: boolean;
  rejectedByExpert?: boolean;
  compact?: boolean;
}) {
  const steps = journeySteps(state, { involvesExpert, rejectedByExpert });
  return (
    <ol
      aria-label="Change progress"
      className={cx("flex w-full items-start", compact ? "gap-1" : "gap-0")}
    >
      {steps.map((step, index) => (
        <li
          key={step.key}
          className={cx(
            "relative flex flex-1 flex-col items-center text-center",
            compact && "items-start",
          )}
        >
          {!compact && index > 0 && (
            <span
              aria-hidden="true"
              className={cx(
                "absolute top-3.5 right-1/2 h-0.5 w-full -translate-y-1/2",
                step.status === "done" || step.status === "current"
                  ? "bg-accent"
                  : "bg-line",
              )}
            />
          )}
          {compact ? (
            <span
              aria-hidden="true"
              className={cx(
                "h-1.5 w-full rounded-full",
                step.status === "done" && "bg-accent",
                step.status === "current" && "bg-accent/40",
                step.status === "blocked" && "bg-rose-400",
                step.status === "upcoming" && "bg-line",
              )}
            />
          ) : (
            <span
              aria-hidden="true"
              className={cx(
                "relative z-10 flex size-7 items-center justify-center rounded-full text-xs font-semibold",
                step.status === "done" && "bg-accent text-white",
                step.status === "current" &&
                  "bg-white text-accent ring-2 ring-accent",
                step.status === "blocked" &&
                  "bg-white text-rose-600 ring-2 ring-rose-400",
                step.status === "upcoming" &&
                  "bg-white text-stone-400 ring-1 ring-line",
              )}
            >
              {step.status === "done" ? (
                <IconCheck className="size-3.5" />
              ) : step.status === "blocked" ? (
                "!"
              ) : (
                index + 1
              )}
            </span>
          )}
          <span
            className={cx(
              compact ? "sr-only" : "mt-1.5 text-[11px] font-medium",
              step.status === "upcoming" ? "text-stone-400" : "text-ink",
              step.status === "blocked" && "text-rose-700",
            )}
          >
            {step.label}
            <span className="sr-only">
              {step.status === "done"
                ? " (done)"
                : step.status === "current"
                  ? " (in progress)"
                  : step.status === "blocked"
                    ? " (stopped)"
                    : " (not yet)"}
            </span>
          </span>
        </li>
      ))}
    </ol>
  );
}
