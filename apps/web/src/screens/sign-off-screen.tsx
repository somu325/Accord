import { useState } from "react";
import { Link, useParams } from "react-router";
import { SuccessPanel } from "../components/flow";
import {
  Button,
  ErrorBanner,
  inputClass,
  Loading,
  MoneyDisplay,
  Pill,
  Screen,
  StatusBadge,
} from "../components/ui";
import { formatDuration } from "../lib/dates";
import { CHANGE_TYPE_COPY, OPTION_COPY } from "../lib/labels";
import {
  useApproval,
  useApprovals,
  useDecideApproval,
} from "../features/approvals/api";

type Decision = "approve" | "reject" | "clarify";

interface Outcome {
  decision: Decision;
  authorized: boolean;
}

const homeLinkClass =
  "flex min-h-12 w-full items-center justify-center rounded-full text-base font-semibold";

/** One sign-off, full screen: the exact version, the price, and the decision under the thumb. */
export function SignOffScreen() {
  const { approvalId = "" } = useParams();
  // A fresh screen per sign-off, so "Next sign-off" never shows the previous outcome.
  return <SignOffFlow key={approvalId} approvalId={approvalId} />;
}

function SignOffFlow({ approvalId }: { approvalId: string }) {
  const detailQuery = useApproval(approvalId);
  const pending = useApprovals("pending");
  const decide = useDecideApproval();
  const [comment, setComment] = useState("");
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const detail = detailQuery.data;

  const handleDecision = async (decision: Decision) => {
    if (!detail) return;
    try {
      const res = await decide.mutateAsync({
        approvalId: detail.approval.approval_id,
        decision,
        optionHash: detail.approval.option_hash,
        comment: comment.trim() || undefined,
      });
      setOutcome({ decision, authorized: res.change.state === "authorized" });
    } catch {
      // Shown by ErrorBanner, e.g. over the approver's limit.
    }
  };

  if (outcome) {
    const nextId = pending.data?.approvals.find(
      (a) => a.approval_id !== approvalId,
    )?.approval_id;
    return (
      <Screen title="Sign-off">
        <OutcomeView outcome={outcome} nextApprovalId={nextId} />
      </Screen>
    );
  }

  const isPending = detail?.approval.status === "pending";
  const items = detail?.revision.slots.items?.value ?? [];
  const changeType = detail?.revision.slots.change_type?.value;

  return (
    <Screen
      back="/"
      title="Sign-off"
      footer={
        detail && isPending ? (
          <div className="space-y-2">
            <ErrorBanner error={decide.error} />
            <label htmlFor="approval-note" className="sr-only">
              Note for the team (optional)
            </label>
            <input
              id="approval-note"
              type="text"
              value={comment}
              placeholder="Add a note (optional)"
              onChange={(e) => setComment(e.target.value)}
              className={inputClass}
            />
            <Button
              size="lg"
              className="w-full"
              disabled={decide.isPending}
              onClick={() => void handleDecision("approve")}
            >
              Approve
            </Button>
            <div className="grid grid-cols-2 gap-2">
              <Button
                variant="warn"
                disabled={decide.isPending}
                onClick={() => void handleDecision("clarify")}
              >
                Ask a question
              </Button>
              <Button
                variant="danger"
                disabled={decide.isPending}
                onClick={() => void handleDecision("reject")}
              >
                Decline
              </Button>
            </div>
          </div>
        ) : undefined
      }
    >
      <ErrorBanner error={detailQuery.error} />
      {detailQuery.isPending && <Loading label="Loading the sign-off…" />}
      {detail && (
        <>
          <header className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              {isPending ? (
                <>
                  <Pill tone="waiting">
                    {detail.approval.required_role === "customer"
                      ? "Your sign-off as customer"
                      : "Your sign-off as approver"}
                  </Pill>
                  <span className="text-xs text-ink-soft">
                    Expires in {formatDuration(detail.remaining_seconds)}
                  </span>
                </>
              ) : (
                <StatusBadge status={detail.approval.status} />
              )}
            </div>
            <p className="text-sm text-ink-soft">{detail.agreement.title}</p>
            <h2 className="text-[1.65rem] font-semibold leading-snug tracking-tight">
              Approve{" "}
              <MoneyDisplay
                amountMinor={detail.financial_impact.amount_minor}
                currency={detail.financial_impact.currency}
                className="text-accent"
              />{" "}
              for the {OPTION_COPY[detail.option.kind].title.toLowerCase()}{" "}
              option
              {detail.schedule_impact
                ? `, done by ${detail.schedule_impact}`
                : ""}
              ?
            </h2>
          </header>

          <section className="space-y-1.5 rounded-2xl card p-4">
            <p className="text-[13px] font-semibold text-ink-soft">
              What changed
              {changeType ? ` · ${CHANGE_TYPE_COPY[changeType] ?? ""}` : ""}
            </p>
            <ul className="space-y-1 text-sm">
              {items.map((it, idx) => (
                <li key={idx}>
                  <strong className="tabular-nums">
                    {it.quantity.value} ×
                  </strong>{" "}
                  {it.description}
                </li>
              ))}
              {detail.revision.slots.substitution?.value && (
                <li>
                  Replace {detail.revision.slots.substitution.value.from_item}{" "}
                  with {detail.revision.slots.substitution.value.to_item}
                </li>
              )}
            </ul>
          </section>

          <section className="space-y-1.5 rounded-2xl card p-4">
            <p className="text-[13px] font-semibold text-ink-soft">Price</p>
            <ul className="space-y-1 text-sm">
              {detail.option.lines.map((line, i) => (
                <li key={i} className="flex justify-between gap-3">
                  <span>
                    {line.quantity.value} × {line.description}
                  </span>
                  <MoneyDisplay
                    amountMinor={line.amount.amount_minor}
                    currency={line.amount.currency}
                  />
                </li>
              ))}
              <li className="flex justify-between gap-3 border-t border-line pt-1 font-semibold">
                <span>Total</span>
                <MoneyDisplay
                  amountMinor={detail.option.total.amount_minor}
                  currency={detail.option.total.currency}
                />
              </li>
            </ul>
          </section>

          {(detail.specialist_reviews.length > 0 ||
            detail.specialist_conditions.length > 0) && (
            <section className="space-y-1 rounded-2xl bg-violet-50 p-4 text-sm text-violet-950">
              <p className="font-semibold">The expert said</p>
              {detail.specialist_reviews.map((r) => (
                <p key={r.case_id}>
                  {r.topic}: {r.decision?.recommendation ?? "pending"}
                </p>
              ))}
              {detail.specialist_conditions.length > 0 && (
                <ul className="list-disc pl-5">
                  {detail.specialist_conditions.map((c, i) => (
                    <li key={i}>Condition: {c}</li>
                  ))}
                </ul>
              )}
            </section>
          )}

          <p
            className="px-1 text-[13px] leading-snug text-ink-soft"
            title={`${detail.change.change_id} · option ${detail.approval.option_hash.slice(0, 12)}`}
          >
            Your sign-off covers version {detail.approval.revision} exactly as
            shown. If anything is corrected later, it is cancelled and you are
            asked again.
          </p>
        </>
      )}
    </Screen>
  );
}

function OutcomeView({
  outcome,
  nextApprovalId,
}: {
  outcome: Outcome;
  nextApprovalId: string | undefined;
}) {
  const copy =
    outcome.decision === "approve"
      ? {
          title: "Approved",
          tone: "accent" as const,
          detail: "Decision recorded under your name.",
          next: outcome.authorized
            ? "Every sign-off is in, so the change is authorized. The technician can post it to the work order, schedule and billing."
            : "The other sign-off is still needed. You'll both see the result in the Dashboard.",
        }
      : outcome.decision === "reject"
        ? {
            title: "Declined",
            tone: "blocked" as const,
            detail: "Decision recorded under your name.",
            next: "Nothing will be posted. The technician sees that you declined, and the history is kept.",
          }
        : {
            title: "Question sent",
            tone: "waiting" as const,
            detail: "Decision recorded under your name.",
            next: "The technician answers and sends a corrected version for a fresh sign-off.",
          };
  return (
    <SuccessPanel
      title={copy.title}
      tone={copy.tone}
      detail={copy.detail}
      next={copy.next}
    >
      {nextApprovalId && (
        <Link
          to={`/sign-offs/${nextApprovalId}`}
          className={`${homeLinkClass} bg-accent text-white`}
        >
          Next sign-off
        </Link>
      )}
      <Link
        to="/"
        className={`${homeLinkClass} ${nextApprovalId ? "bg-white text-ink ring-1 ring-line" : "bg-accent text-white"}`}
      >
        Back to home
      </Link>
    </SuccessPanel>
  );
}
