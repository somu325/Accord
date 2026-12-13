import { useEffect, useRef, useState } from "react";
import { Button, ErrorBanner, IconCheck, Sheet } from "../../components/ui";
import { useApproval, useDecideApproval } from "../approvals/api";
import { useDecideReview, useReview } from "../specialist/api";
import type { DecisionPrompt } from "./protocol";

const VERB: Record<DecisionPrompt["decision"], string> = {
  approve: "Approve",
  reject: "Reject",
  accept: "Accept",
  more_info: "Ask for more",
};

const DONE: Record<DecisionPrompt["decision"], string> = {
  approve: "Approved",
  reject: "Rejected",
  accept: "Accepted",
  more_info: "Asked for more",
};

const REVIEW_STATUS = {
  accept: "accepted",
  reject: "rejected",
  more_info: "more_info",
} as const;

/**
 * What the person said, waiting for their tap. Accord heard "approve it"; this sheet shows
 * exactly what would be approved, and only the Confirm tap records it, through the same
 * endpoint (and the same limit, binding and audit) as the full sign-off screen.
 */
export function DecisionSheet({
  prompt,
  onClose,
  onDecided,
}: {
  prompt: DecisionPrompt;
  onClose: () => void;
  onDecided: () => void;
}) {
  const isSignOff = prompt.kind === "sign_off";
  const approval = useApproval(isSignOff ? prompt.itemId : null);
  const review = useReview(isSignOff ? null : prompt.itemId);
  const decideApproval = useDecideApproval();
  const decideReview = useDecideReview();
  const [done, setDone] = useState(false);
  const confirmRef = useRef<HTMLButtonElement | null>(null);

  const ready = isSignOff ? Boolean(approval.data) : Boolean(review.data);
  const pending = decideApproval.isPending || decideReview.isPending;
  const error = decideApproval.error ?? decideReview.error;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    if (ready) confirmRef.current?.focus();
  }, [ready]);

  const confirm = async () => {
    try {
      if (isSignOff) {
        const detail = approval.data;
        if (
          !detail ||
          (prompt.decision !== "approve" && prompt.decision !== "reject")
        ) {
          return;
        }
        await decideApproval.mutateAsync({
          approvalId: prompt.itemId,
          decision: prompt.decision,
          optionHash: detail.approval.option_hash,
        });
      } else {
        const detail = review.data;
        if (!detail || prompt.decision === "approve") return;
        await decideReview.mutateAsync({
          caseId: prompt.itemId,
          status: REVIEW_STATUS[prompt.decision],
          recommendation: "Decided by voice and confirmed on screen.",
          conditions: [],
          evidenceRefs: detail.case.evidence,
        });
      }
      setDone(true);
      onDecided();
    } catch {
      // Shown by ErrorBanner, e.g. over the approver's limit.
    }
  };

  return (
    <Sheet labelledBy="decision-title">
      {done ? (
        <div
          role="status"
          className="flex flex-col items-center gap-3 py-4 text-center"
        >
          <span className="flex size-16 animate-pop items-center justify-center rounded-full bg-accent text-white">
            <IconCheck className="size-8" />
          </span>
          <h2 id="decision-title" className="text-[22px] font-bold">
            {DONE[prompt.decision]}
          </h2>
          <p className="text-[15px] text-ink-soft">
            Recorded under your name. Accord will tell you what&rsquo;s next.
          </p>
          <Button className="mt-2 w-full" size="lg" onClick={onClose}>
            Done
          </Button>
        </div>
      ) : (
        <>
          <p className="text-[13px] font-medium text-ink-soft">
            You asked Accord to {VERB[prompt.decision].toLowerCase()}
          </p>
          <h2 id="decision-title" className="mt-0.5 text-[22px] font-bold">
            {VERB[prompt.decision]} this{" "}
            {isSignOff ? "sign-off" : "expert question"}?
          </h2>
          <div className="mt-4 space-y-1 rounded-2xl bg-paper p-4">
            <p className="text-[15px] font-semibold">{prompt.title}</p>
            {prompt.amount && (
              <p className="text-[34px] leading-tight font-bold tracking-tight tabular-nums">
                {prompt.amount}
              </p>
            )}
            {prompt.reason && (
              <p className="text-[15px] text-ink-soft">{prompt.reason}</p>
            )}
          </div>
          <div className="mt-4">
            <ErrorBanner error={error} />
          </div>
          <div className="mt-4 flex flex-col gap-2">
            <Button
              ref={confirmRef}
              size="lg"
              disabled={!ready || pending}
              onClick={() => void confirm()}
            >
              {pending
                ? "Recording…"
                : `Yes, ${VERB[prompt.decision].toLowerCase()}`}
            </Button>
            <Button variant="ghost" onClick={onClose}>
              Not now
            </Button>
          </div>
        </>
      )}
    </Sheet>
  );
}
