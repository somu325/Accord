import { Link } from "react-router";
import { ChangeRow } from "../changes/change-row";
import {
  Button,
  ErrorBanner,
  IconChevron,
  Loading,
  Pill,
  Stat,
  StatusBadge,
} from "../../components/ui";
import { formatDuration } from "../../lib/dates";
import { useResumeChange } from "../changes/api";
import { useChanges } from "../worker/api";
import { useOpsExceptions, useOpsSummary } from "./api";

export function useOpsAttentionCount(): number {
  const exceptions = useOpsExceptions();
  return exceptions.data?.exceptions.length ?? 0;
}

/** Operations at a glance: counts, what is stuck, and the latest changes. */
export function OpsPulse() {
  const summary = useOpsSummary();
  const exceptions = useOpsExceptions();
  const changes = useChanges();
  const resume = useResumeChange();

  const latest = [...(changes.data?.changes ?? [])]
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, 4);

  return (
    <div className="space-y-5">
      <ErrorBanner
        error={
          summary.error ?? exceptions.error ?? changes.error ?? resume.error
        }
      />
      {summary.isPending && <Loading label="Loading operations…" />}
      {summary.data && (
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl bg-line card">
          <Stat label="Changes" value={summary.data.total_changes} />
          <Stat
            label="With an expert"
            value={summary.data.open_reviews}
            tone="expert"
          />
          <Stat
            label="Sign-offs pending"
            value={summary.data.pending_approvals}
            tone="waiting"
          />
          <Stat
            label="Money mismatches"
            value={summary.data.discrepancy_count}
            tone="blocked"
          />
        </div>
      )}

      {exceptions.data && exceptions.data.exceptions.length > 0 && (
        <section className="space-y-2">
          <h2 className="px-1 text-[15px] font-semibold text-ink">
            Needs attention
          </h2>
          <ul className="space-y-2">
            {exceptions.data.exceptions.map((ex, idx) => (
              <li
                key={`${ex.change_id}-${ex.kind}-${idx}`}
                className="space-y-2 rounded-2xl card p-4"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/changes/${ex.change_id}`}
                    aria-label={`Open change ${ex.change_id}`}
                    className="text-sm font-semibold text-accent-strong underline-offset-4 hover:underline"
                  >
                    Open change
                  </Link>
                  <StatusBadge status={ex.state} />
                  {ex.code && ex.code !== ex.state && (
                    <Pill tone="blocked">{ex.code}</Pill>
                  )}
                </div>
                <p className="text-[15px]">{ex.summary}</p>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs text-ink-soft">
                    {ex.age_seconds > 0
                      ? `Waiting ${formatDuration(ex.age_seconds)}`
                      : ""}
                  </span>
                  {ex.state === "partially_failed" && (
                    <Button
                      variant="warn"
                      disabled={resume.isPending}
                      onClick={() => void resume.mutateAsync(ex.change_id)}
                    >
                      Resume
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {latest.length > 0 && (
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="px-1 text-[15px] font-semibold text-ink">
              Latest changes
            </h2>
            <Link
              to="/dashboard"
              className="text-sm font-medium text-accent-strong"
            >
              See all
            </Link>
          </div>
          <ul className="space-y-2">
            {latest.map((chg) => (
              <li key={chg.change_id}>
                <ChangeRow change={chg} />
              </li>
            ))}
          </ul>
        </section>
      )}

      <Link
        to="/systems"
        className="card flex items-center justify-between gap-3 rounded-2xl px-4 py-3.5"
      >
        <span>
          <span className="block text-[16px] font-semibold">
            Live business systems
          </span>
          <span className="block text-[14px] text-ink-soft">
            Work orders, stock and billing Accord writes to
          </span>
        </span>
        <IconChevron className="size-4 text-stone-300" />
      </Link>
    </div>
  );
}
