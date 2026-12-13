import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import { Journey } from "../components/journey";
import {
  Button,
  cx,
  DateTimeDisplay,
  ErrorBanner,
  Loading,
  MoneyDisplay,
  Notice,
  Screen,
  Segmented,
  StatusBadge,
} from "../components/ui";
import { CHANGE_TYPE_COPY, OPTION_COPY } from "../lib/labels";
import { ChangeCard } from "../features/worker/change-card";
import { useChange, useJob } from "../features/worker/api";
import {
  useAmendChange,
  useChangeTimeline,
  useResumeChange,
} from "../features/changes/api";

const REASON_COPY: Record<string, string> = {
  initial: "First heard",
  correction: "Corrected",
  clarification: "Clarified",
  specialist_more_info: "Expert asked for more",
};

type View = "next" | "history";

/**
 * One change. The technician lands on "Next step" (check, choose, send, post); everyone else,
 * and the technician's second tab, sees the full history: every version, decision and write.
 */
export function ChangeScreen() {
  const { changeId = "" } = useParams();
  return <ChangeView key={changeId} changeId={changeId} />;
}

function ChangeView({ changeId }: { changeId: string }) {
  const navigate = useNavigate();
  const { user } = useCurrentUser();
  const changeQuery = useChange(changeId);
  const timelineQuery = useChangeTimeline(changeId);
  const resume = useResumeChange();
  const amend = useAmendChange();
  const detail = changeQuery.data;
  const isOps = Boolean(
    user?.roles.includes("ops") || user?.roles.includes("admin"),
  );
  const isWorker = Boolean(user?.roles.includes("worker"));
  const jobQuery = useJob(isWorker ? (detail?.change.job_id ?? "") : "");
  const [view, setView] = useState<View>(isWorker ? "next" : "history");
  const showHistory = !isWorker || view === "history";

  const handleAmend = async () => {
    const created = await amend.mutateAsync(changeId);
    navigate(`/changes/${created.change.change_id}`);
  };

  return (
    <Screen
      back={isWorker ? "/" : "/dashboard"}
      title={isWorker ? "Change" : "Change record"}
    >
      {detail && !isWorker && (
        <header className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold">
              Job {detail.change.job_id}
            </h2>
            <StatusBadge status={detail.change.state} />
          </div>
          <p className="text-xs text-ink-soft">
            <span className="font-mono">{changeId}</span> · agreement{" "}
            {detail.change.agreement_id} v{detail.change.agreement_version} ·
            version {detail.change.current_revision}
          </p>
          {isOps &&
            (detail.change.state === "partially_failed" ||
              detail.change.state === "failed") && (
              <Button
                variant="warn"
                disabled={resume.isPending}
                onClick={() => void resume.mutateAsync(changeId)}
              >
                Resume posting
              </Button>
            )}
          {isOps &&
            ["posted", "completed", "invoiced"].includes(
              detail.change.state,
            ) && (
              <Button
                variant="secondary"
                disabled={amend.isPending}
                onClick={() => void handleAmend()}
              >
                Create amendment
              </Button>
            )}
        </header>
      )}
      <ErrorBanner
        error={
          changeQuery.error ??
          timelineQuery.error ??
          resume.error ??
          amend.error
        }
      />
      {changeQuery.isPending && <Loading label="Loading the change…" />}

      {isWorker && detail && (
        <Segmented
          label="Change views"
          value={view}
          options={[
            { id: "next", label: "Next step" },
            { id: "history", label: "History" },
          ]}
          onChange={setView}
        />
      )}

      {isWorker && view === "next" && detail && jobQuery.data && (
        <ChangeCard
          key={detail.change.change_id}
          detail={detail}
          rateLines={jobQuery.data.rate_card.lines}
          clauses={jobQuery.data.agreement_version.clauses}
        />
      )}

      {showHistory && (
        <>
          {detail?.change.amends_change_id && (
            <Notice tone="neutral" title="This is an amendment">
              It corrects posted change{" "}
              <Link
                to={`/changes/${detail.change.amends_change_id}`}
                className="font-mono underline"
              >
                {detail.change.amends_change_id}
              </Link>
              . Posted history is never edited.
            </Notice>
          )}

          {detail && (
            <>
              <div className="rounded-2xl card p-5">
                <Journey
                  state={detail.change.state}
                  involvesExpert={detail.reviews.length > 0}
                  rejectedByExpert={detail.reviews.some(
                    (r) => r.status === "rejected",
                  )}
                />
              </div>

              <div className="space-y-5">
                <Block title="What was asked, version by version">
                  <ol className="space-y-3">
                    {[...detail.revisions].reverse().map((rev) => {
                      const current =
                        rev.revision === detail.change.current_revision;
                      return (
                        <li
                          key={rev.revision}
                          className={cx(
                            "rounded-2xl p-4 text-sm",
                            current
                              ? "bg-accent-soft"
                              : "bg-paper text-ink-soft",
                          )}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-ink">
                              Version {rev.revision} ·{" "}
                              {REASON_COPY[rev.reason] ?? rev.reason}
                              {!current && " (superseded)"}
                            </span>
                            <DateTimeDisplay iso={rev.created_at} />
                          </div>
                          <ul className="mt-2 space-y-0.5">
                            {rev.slots.change_type?.value && (
                              <li>
                                {CHANGE_TYPE_COPY[
                                  rev.slots.change_type.value
                                ] ?? rev.slots.change_type.value}
                              </li>
                            )}
                            {rev.slots.items?.value?.map((it, idx) => (
                              <li key={idx}>
                                {it.quantity.value} × {it.description}
                              </li>
                            ))}
                            {rev.slots.substitution?.value && (
                              <li>
                                Replace {rev.slots.substitution.value.from_item}{" "}
                                with {rev.slots.substitution.value.to_item}
                              </li>
                            )}
                            <li>
                              {rev.slots.requested_date?.value
                                ? `Needed by ${rev.slots.requested_date.value}`
                                : "No date"}
                            </li>
                          </ul>
                          {rev.classification && (
                            <p className="mt-2 text-xs">
                              Agreement check: {rev.classification.verdict}
                            </p>
                          )}
                        </li>
                      );
                    })}
                  </ol>
                </Block>

                <div className="space-y-5">
                  {detail.options.length > 0 && (
                    <Block title="Options for the current version">
                      <ul className="space-y-2">
                        {detail.options.map((opt) => (
                          <li
                            key={opt.option_id}
                            className={cx(
                              "flex items-center justify-between gap-3 rounded-2xl p-3 text-sm",
                              detail.change.selected_option_id === opt.option_id
                                ? "bg-accent-soft font-semibold"
                                : "bg-paper",
                            )}
                          >
                            <span>
                              {OPTION_COPY[opt.kind].title}
                              {detail.change.selected_option_id ===
                                opt.option_id && " · chosen"}
                              {opt.scheduled_date
                                ? ` · ${opt.scheduled_date}`
                                : ""}
                            </span>
                            <MoneyDisplay
                              amountMinor={opt.total.amount_minor}
                              currency={opt.total.currency}
                            />
                          </li>
                        ))}
                      </ul>
                    </Block>
                  )}

                  <Block title="Expert review">
                    {detail.reviews.length === 0 ? (
                      <p className="text-sm text-ink-soft">
                        Not needed so far.
                      </p>
                    ) : (
                      <ul className="space-y-2">
                        {detail.reviews.map((r) => (
                          <li
                            key={r.case_id}
                            className="rounded-2xl bg-paper p-3 text-sm"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium">
                                {r.topic} · version {r.revision}
                              </span>
                              <StatusBadge status={r.status} />
                            </div>
                            {r.decision && (
                              <p className="mt-1 text-ink-soft">
                                {r.decision.recommendation}
                                {r.decision.conditions.length > 0 &&
                                  ` · Conditions: ${r.decision.conditions.join("; ")}`}
                              </p>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </Block>

                  <Block title="Sign-offs">
                    {detail.approvals.length === 0 ? (
                      <p className="text-sm text-ink-soft">
                        None requested yet.
                      </p>
                    ) : (
                      <ul className="space-y-2">
                        {detail.approvals.map((a) => (
                          <li
                            key={a.approval_id}
                            className="flex items-center justify-between gap-2 rounded-2xl bg-paper p-3 text-sm"
                          >
                            <span>
                              {a.required_role === "customer"
                                ? "Client"
                                : "Business approver"}{" "}
                              · version {a.revision}
                            </span>
                            <StatusBadge status={a.status} />
                          </li>
                        ))}
                      </ul>
                    )}
                  </Block>
                </div>
              </div>
            </>
          )}

          {timelineQuery.data && (
            <Block title="Everything that happened">
              <ol className="relative space-y-4 border-l border-line pl-6">
                {timelineQuery.data.entries.map((entry, idx) => (
                  <li key={idx} className="relative">
                    <span className="absolute -left-[1.85rem] top-1.5 size-3 rounded-full bg-white ring-2 ring-accent" />
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-ink">
                        {entry.summary}
                      </span>
                      <StatusBadge status={entry.status} />
                      {entry.latency_ms !== null &&
                        entry.latency_ms !== undefined && (
                          <span className="font-mono text-xs text-ink-soft">
                            {entry.latency_ms} ms
                          </span>
                        )}
                    </div>
                    <p className="mt-0.5 text-xs text-ink-soft">
                      {entry.actor}
                      {entry.revision ? ` · version ${entry.revision}` : ""}
                      {entry.external_id ? ` · ref ${entry.external_id}` : ""}
                    </p>
                    <DateTimeDisplay iso={entry.at} />
                  </li>
                ))}
              </ol>
            </Block>
          )}
        </>
      )}
    </Screen>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3 rounded-2xl card p-5">
      <h2 className="text-[13px] font-semibold text-ink-soft">{title}</h2>
      {children}
    </section>
  );
}
