import { useState } from "react";
import { Link, useParams } from "react-router";
import { SuccessPanel } from "../components/flow";
import {
  Button,
  cx,
  ErrorBanner,
  inputClass,
  Loading,
  MoneyDisplay,
  Notice,
  Pill,
  Screen,
  StatusBadge,
} from "../components/ui";
import { OPTION_COPY, splitReasons } from "../lib/labels";
import {
  useDecideReview,
  useReview,
  useReviews,
} from "../features/specialist/api";

type Decision = "accepted" | "rejected" | "more_info";

const DECISION_COPY: Record<Decision, string> = {
  accepted: "accept it",
  more_info: "ask for more information",
  rejected: "reject the change",
};

const linkClass =
  "flex min-h-12 w-full items-center justify-center rounded-full text-base font-semibold";

/** One expert question, full screen. Every decision is confirmed before it is recorded. */
export function QuestionScreen() {
  const { caseId = "" } = useParams();
  return <ExpertFlow key={caseId} caseId={caseId} />;
}

function ExpertFlow({ caseId }: { caseId: string }) {
  const detailQuery = useReview(caseId);
  const open = useReviews("open");
  const decide = useDecideReview();
  const [recommendation, setRecommendation] = useState("");
  const [conditionsText, setConditionsText] = useState("");
  const [pending, setPending] = useState<Decision | null>(null);
  const [outcome, setOutcome] = useState<Decision | null>(null);
  const detail = detailQuery.data;

  const confirm = async () => {
    if (!pending || !detail) return;
    try {
      await decide.mutateAsync({
        caseId,
        status: pending,
        recommendation: recommendation.trim() || "Reviewed by specialist.",
        conditions: conditionsText
          .split("\n")
          .map((c) => c.trim())
          .filter(Boolean),
        evidenceRefs: detail.case.evidence,
      });
      setOutcome(pending);
      setPending(null);
    } catch {
      // Shown by ErrorBanner.
    }
  };

  if (outcome) {
    const nextId = open.data?.reviews.find(
      (r) => r.case_id !== caseId,
    )?.case_id;
    const copy = {
      accepted: {
        title: "Accepted",
        tone: "accent" as const,
        next: "The technician can now send this exact version to the customer and the approver for sign-off.",
      },
      rejected: {
        title: "Rejected",
        tone: "blocked" as const,
        next: "The change is stopped. Nothing is posted, and the history is kept.",
      },
      more_info: {
        title: "Asked for more",
        tone: "waiting" as const,
        next: "The technician adds what you asked for and the question comes back to you.",
      },
    }[outcome];
    return (
      <Screen title="Expert question">
        <SuccessPanel
          title={copy.title}
          tone={copy.tone}
          detail="Decision recorded under your name."
          next={copy.next}
        >
          {nextId && (
            <Link
              to={`/questions/${nextId}`}
              className={`${linkClass} bg-accent text-white`}
            >
              Next question
            </Link>
          )}
          <Link
            to="/"
            className={cx(
              linkClass,
              nextId
                ? "bg-white text-ink ring-1 ring-line"
                : "bg-accent text-white",
            )}
          >
            Back to home
          </Link>
        </SuccessPanel>
      </Screen>
    );
  }

  const isOpen = detail?.case.status === "open";
  const clauses =
    detail?.agreement_version.clauses.filter(
      (cl) =>
        detail.case.clause_refs.length === 0 ||
        detail.case.clause_refs.some((r) => r.clause_id === cl.clause_id),
    ) ?? [];

  return (
    <Screen
      back="/"
      title="Expert question"
      footer={
        detail && isOpen ? (
          pending ? (
            <div
              role="dialog"
              aria-label="Confirm your decision"
              className="space-y-3"
            >
              <ErrorBanner error={decide.error} />
              <p className="text-sm font-semibold">
                You&rsquo;re about to {DECISION_COPY[pending]}. This is recorded
                under your name.
              </p>
              <div className="grid grid-cols-2 gap-2">
                <Button variant="secondary" onClick={() => setPending(null)}>
                  Go back
                </Button>
                <Button
                  disabled={decide.isPending}
                  onClick={() => void confirm()}
                >
                  Confirm decision
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              <Button
                size="lg"
                className="w-full"
                onClick={() => setPending("accepted")}
              >
                Accept
              </Button>
              <div className="grid grid-cols-2 gap-2">
                <Button variant="warn" onClick={() => setPending("more_info")}>
                  Ask for more
                </Button>
                <Button variant="danger" onClick={() => setPending("rejected")}>
                  Reject change
                </Button>
              </div>
            </div>
          )
        ) : undefined
      }
    >
      <ErrorBanner error={detailQuery.error} />
      {detailQuery.isPending && <Loading label="Loading the question…" />}
      {detail && (
        <>
          <header className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Pill tone="expert">{detail.case.topic}</Pill>
              {!isOpen && <StatusBadge status={detail.case.status} />}
              <Link
                to={`/changes/${detail.case.change_id}`}
                className="font-mono text-xs text-ink-soft underline-offset-4 hover:underline"
              >
                {detail.case.change_id} · v{detail.case.revision}
              </Link>
            </div>
            <h2 className="text-[1.65rem] font-semibold leading-snug tracking-tight">
              Can this go ahead as asked?
            </h2>
            <ul className="list-disc space-y-1 pl-5 text-sm text-ink">
              {splitReasons(detail.case.question).map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          </header>

          {detail.case.missing_facts.length > 0 && (
            <Notice tone="waiting" title="Not known yet">
              {detail.case.missing_facts.join(", ")}
            </Notice>
          )}

          <section className="space-y-1.5 rounded-2xl card p-4">
            <p className="text-[13px] font-semibold text-ink-soft">
              What the agreement says
            </p>
            <ul className="space-y-1.5 text-sm">
              {clauses.map((cl) => (
                <li key={cl.clause_id}>
                  <span className="font-mono text-xs text-ink-soft">
                    {cl.clause_id}
                  </span>{" "}
                  {cl.text}
                </li>
              ))}
            </ul>
          </section>

          <section className="space-y-1.5 rounded-2xl card p-4">
            <p className="text-[13px] font-semibold text-ink-soft">
              Options on the table
            </p>
            <ul className="space-y-1.5 text-sm">
              {detail.options.map((opt) => (
                <li key={opt.option_id} className="flex justify-between gap-3">
                  <span>
                    {OPTION_COPY[opt.kind].title}
                    {opt.scheduled_date ? ` · ${opt.scheduled_date}` : ""}
                  </span>
                  <MoneyDisplay
                    amountMinor={opt.total.amount_minor}
                    currency={opt.total.currency}
                  />
                </li>
              ))}
            </ul>
          </section>

          {isOpen && (
            <section className="space-y-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="spec-recommendation"
                  className="block text-sm font-medium"
                >
                  Your recommendation
                </label>
                <textarea
                  id="spec-recommendation"
                  rows={2}
                  placeholder="e.g. Feasible with a certified retrofit procedure"
                  value={recommendation}
                  onChange={(e) => setRecommendation(e.target.value)}
                  className={cx(inputClass, "py-2.5")}
                />
              </div>
              <div className="space-y-1.5">
                <label
                  htmlFor="spec-conditions"
                  className="block text-sm font-medium"
                >
                  Conditions
                </label>
                <textarea
                  id="spec-conditions"
                  rows={2}
                  placeholder="One per line, e.g. Replace oil and seals first"
                  value={conditionsText}
                  onChange={(e) => setConditionsText(e.target.value)}
                  className={cx(inputClass, "py-2.5")}
                />
              </div>
            </section>
          )}
        </>
      )}
    </Screen>
  );
}
