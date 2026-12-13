import { useEffect } from "react";
import { Link } from "react-router";
import type { components } from "../../api/schema";
import { TaskRow } from "../../components/flow";
import {
  cx,
  EmptyState,
  IconArrowRight,
  IconCheck,
  IconClock,
  Loading,
  MoneyDisplay,
} from "../../components/ui";
import { LOCKED_STATES, nextStepFor, statusLabel } from "../../lib/labels";
import { useVoice } from "../voice/voice-context";
import { useChange, useChanges, useJobs } from "./api";

type Change = components["schemas"]["Change"];

/** The worker's jobs, sorted, with the first one chosen for the mic until they pick another. */
function useMyJobs() {
  const voice = useVoice();
  const jobsQuery = useJobs();
  const jobs = [...(jobsQuery.data?.jobs ?? [])].sort((a, b) =>
    a.job.job_id.localeCompare(b.job.job_id),
  );
  const firstJobId = jobs[0]?.job.job_id ?? null;
  const { jobId, setJobId } = voice;

  useEffect(() => {
    if (!jobId && firstJobId) setJobId(firstJobId);
  }, [jobId, firstJobId, setJobId]);

  return { jobs, jobsQuery, voice };
}

/** The worker's assigned jobs as task cards. Tap one and the mic talks about that job. */
export function JobCards() {
  const { jobs, jobsQuery, voice } = useMyJobs();
  if (jobsQuery.isPending) return <Loading label="Loading your jobs…" />;
  if (jobs.length === 0) {
    return (
      <EmptyState
        title="No jobs assigned"
        detail="When a work order is assigned to you it shows up here."
      />
    );
  }
  return (
    <ul className="divide-y divide-line overflow-hidden rounded-2xl card">
      {jobs.map(({ job, agreement }) => {
        const active = job.job_id === voice.jobId;
        return (
          <li key={job.job_id}>
            <button
              type="button"
              aria-pressed={active}
              aria-label={`Job ${job.job_id}`}
              disabled={voice.live || voice.connecting}
              onClick={() => voice.setJobId(job.job_id)}
              className="flex min-h-16 w-full items-center gap-3 px-4 py-3 text-left transition-colors active:bg-stone-50 disabled:opacity-70"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[16px] font-semibold text-ink">
                  {agreement?.title ?? job.job_id}
                </span>
                <span className="block text-[14px] text-ink-soft">
                  Job {job.job_id}
                  {job.scheduled_date ? ` · visit ${job.scheduled_date}` : ""}
                </span>
              </span>
              <span
                aria-hidden="true"
                className={cx(
                  "flex size-6 shrink-0 items-center justify-center rounded-full",
                  active ? "bg-accent text-white" : "ring-1 ring-stone-300",
                )}
              >
                {active && <IconCheck className="size-3.5" />}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** The open changes on the chosen job, one card each, showing the one next step. */
export function WorkerTasks() {
  const voice = useVoice();
  const jobId = voice.jobId ?? "";
  const changesQuery = useChanges({ jobId: jobId || undefined });
  const onJob = [...(changesQuery.data?.changes ?? [])]
    .filter((c) => c.job_id === jobId)
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  const open = onJob.filter((c) => !LOCKED_STATES.includes(c.state));
  const finished = onJob.length - open.length;

  if (!jobId) return null;
  if (changesQuery.isPending) return <Loading label="Loading the job…" />;

  return (
    <div className="space-y-2">
      {open.length === 0 ? (
        <EmptyState
          title="Nothing open on this job"
          detail="Tap Start talking and say what the customer wants. Accord turns it into a change and gets it signed off."
        >
          <Link
            to={`/jobs/${jobId}/new`}
            className="inline-flex min-h-11 items-center rounded-xl px-4 text-[15px] font-semibold text-accent-strong ring-1 ring-line ring-inset"
          >
            Write it instead
          </Link>
        </EmptyState>
      ) : (
        <ul className="space-y-2">
          {open.map((c, i) => (
            <li key={c.change_id}>
              <ChangeTask change={c} delay={i * 60} />
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-center justify-between px-1 pt-1 text-[15px]">
        {open.length > 0 ? (
          <Link
            to={`/jobs/${jobId}/new`}
            className="font-medium text-accent-strong"
          >
            Write a change instead
          </Link>
        ) : (
          <span />
        )}
        {finished > 0 && (
          <Link to="/dashboard" className="text-ink-soft">
            {finished} finished
          </Link>
        )}
      </div>
    </div>
  );
}

function ChangeTask({ change, delay }: { change: Change; delay: number }) {
  const detail = useChange(change.change_id).data;
  const selected = detail?.options.find(
    (o) => o.option_id === change.selected_option_id,
  );
  const latest = detail?.revisions.find(
    (r) => r.revision === change.current_revision,
  );
  const items = latest?.slots.items?.value ?? [];
  const step = nextStepFor(change.state, Boolean(selected));
  const status = statusLabel(change.state);
  return (
    <TaskRow
      to={`/changes/${change.change_id}`}
      label={`Open change: ${step.label}`}
      delay={delay}
      tone={
        step.yours ? "accent" : status.tone === "expert" ? "expert" : "waiting"
      }
      icon={
        step.yours ? (
          <IconArrowRight className="size-5" />
        ) : (
          <IconClock className="size-5" />
        )
      }
      eyebrow={step.yours ? "Your next step" : status.label}
      title={items[0]?.description ?? "Change"}
      detail={
        <>
          {selected && (
            <>
              <MoneyDisplay
                amountMinor={selected.total.amount_minor}
                currency={selected.total.currency}
                className="font-semibold text-ink"
              />{" "}
              ·{" "}
            </>
          )}
          {step.label}
        </>
      }
    />
  );
}
