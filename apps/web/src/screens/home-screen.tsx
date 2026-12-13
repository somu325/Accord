import type { ReactNode } from "react";
import { useCurrentUser } from "../auth/auth-context";
import { TaskRow } from "../components/flow";
import {
  EmptyState,
  IconPen,
  IconQuestion,
  Loading,
  MoneyDisplay,
} from "../components/ui";
import { splitReasons } from "../lib/labels";
import { useApproval, useApprovals } from "../features/approvals/api";
import { OpsPulse, useOpsAttentionCount } from "../features/ops/ops-pulse";
import { SampleTeam } from "../features/org/sample-team";
import { SetupChecklist } from "../features/org/setup-checklist";
import { useReviews } from "../features/specialist/api";
import { TalkButton } from "../features/voice/voice-screen";
import { JobCards, WorkerTasks } from "../features/worker/worker-desk";

/**
 * Home, the same for everyone: one line on what needs you, the Start talking button, then
 * your tasks. Tapping a task opens its own screen; saying "approve it" shows the decision
 * first and only a tap records it. What you see comes from the roles on your account.
 *
 *   worker    → your jobs (the mic talks about the one you pick) + open changes on it
 *   client,
 *   approver  → sign-offs waiting for you        → /sign-offs/:id
 *   expert    → questions waiting for you        → /questions/:id
 *   admin     → setting up a new organization    → /team/…
 *               then what needs attention        → /changes/:id, /dashboard
 */
export function HomeScreen() {
  const { user } = useCurrentUser();
  if (!user) return null;
  const roles = user.roles;
  const isWorker = roles.includes("worker");
  const isSigner = roles.includes("customer") || roles.includes("approver");
  const isExpert = roles.includes("specialist");
  const isOps = roles.includes("ops") || roles.includes("admin");
  const isAdmin = roles.includes("admin");
  const firstName = user.display_name.split(" ")[0] ?? "";

  return (
    <div className="space-y-8 px-4 pt-12">
      <header className="animate-fade-up space-y-1 px-1">
        <p className="text-[15px] text-ink-soft">
          {greeting(new Date())}, {firstName}
        </p>
        <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight">
          {isWorker ? (
            <>What changed on site?</>
          ) : isSigner || isExpert ? (
            <WaitingCount signer={isSigner} expert={isExpert} />
          ) : isOps ? (
            <OpsCount />
          ) : (
            <>How can I help?</>
          )}
        </h1>
      </header>

      {isAdmin && <SetupChecklist />}
      {isAdmin && <SampleTeam />}

      <TalkButton />

      {isWorker && (
        <>
          <Tasks title="Talking about">
            <JobCards />
          </Tasks>
          <Tasks title="Open on this job">
            <WorkerTasks />
          </Tasks>
        </>
      )}
      {(isSigner || isExpert) && (
        <Tasks title="Needs you">
          <DecisionTasks signer={isSigner} expert={isExpert} />
        </Tasks>
      )}
      {isOps && (
        <Tasks title="Across the business">
          <OpsPulse />
        </Tasks>
      )}
    </div>
  );
}

function greeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

function Tasks({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="px-1 text-[15px] font-semibold text-ink">{title}</h2>
      {children}
    </section>
  );
}

/** Sign-offs and expert questions are both "a decision waiting for you". */
function WaitingCount({
  signer,
  expert,
}: {
  signer: boolean;
  expert: boolean;
}) {
  const signOffs = useApprovals("pending").data?.approvals.length;
  const questions = useReviews("open").data?.reviews.length;
  const parts: string[] = [];
  if (signer && signOffs) {
    parts.push(plural(signOffs, "sign-off", "sign-offs"));
  }
  if (expert && questions) {
    parts.push(plural(questions, "question", "questions"));
  }
  if ((signer && signOffs === undefined) || (expert && questions === undefined))
    return <>Checking what needs you…</>;
  if (parts.length === 0) return <>You&rsquo;re all caught up.</>;
  const total =
    (signer ? (signOffs ?? 0) : 0) + (expert ? (questions ?? 0) : 0);
  return (
    <>
      {parts.join(" and ")} {total === 1 ? "needs" : "need"} you.
    </>
  );
}

function OpsCount() {
  const n = useOpsAttentionCount();
  if (n === 0) return <>Everything is moving.</>;
  return <>{plural(n, "thing needs", "things need")} attention.</>;
}

function DecisionTasks({
  signer,
  expert,
}: {
  signer: boolean;
  expert: boolean;
}) {
  const approvals = useApprovals("pending");
  const reviews = useReviews("open");
  const signOffs = signer ? (approvals.data?.approvals ?? []) : [];
  const questions = expert ? (reviews.data?.reviews ?? []) : [];
  const loading =
    (signer && approvals.isPending) || (expert && reviews.isPending);

  if (loading) return <Loading label="Loading what's waiting on you…" />;
  if (signOffs.length === 0 && questions.length === 0) {
    return (
      <EmptyState
        title="Nothing waiting on you"
        detail="When a change needs your decision it appears here, and Accord tells you when you tap the mic."
      />
    );
  }
  return (
    <ul className="space-y-2">
      {questions.map((c, i) => (
        <li key={c.case_id}>
          <TaskRow
            to={`/questions/${c.case_id}`}
            delay={i * 60}
            tone="expert"
            icon={<IconQuestion className="size-5" />}
            eyebrow={`Expert question · ${c.topic}`}
            title={splitReasons(c.question)[0] ?? c.question}
            detail="Open it, or say “accept it”"
          />
        </li>
      ))}
      {signOffs.map((apr, i) => (
        <li key={apr.approval_id}>
          <SignOffCard
            approvalId={apr.approval_id}
            delay={(questions.length + i) * 60}
          />
        </li>
      ))}
    </ul>
  );
}

function SignOffCard({
  approvalId,
  delay,
}: {
  approvalId: string;
  delay: number;
}) {
  const detail = useApproval(approvalId).data;
  return (
    <TaskRow
      to={`/sign-offs/${approvalId}`}
      delay={delay}
      tone="waiting"
      icon={<IconPen className="size-5" />}
      eyebrow="Sign-off"
      title={detail?.agreement.title ?? "Loading…"}
      detail={
        detail ? (
          <>
            <MoneyDisplay
              amountMinor={detail.financial_impact.amount_minor}
              currency={detail.financial_impact.currency}
              className="font-semibold text-ink"
            />{" "}
            · or say “approve it”
          </>
        ) : undefined
      }
    />
  );
}
