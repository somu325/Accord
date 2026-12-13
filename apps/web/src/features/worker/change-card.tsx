import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import type { components } from "../../api/schema";
import { Journey } from "../../components/journey";
import {
  Button,
  cx,
  ErrorBanner,
  IconCheck,
  MoneyDisplay,
  Notice,
  Pill,
  StatusBadge,
} from "../../components/ui";
import {
  CHANGE_TYPE_COPY,
  LOCKED_STATES,
  OPTION_COPY,
  VERDICT_COPY,
} from "../../lib/labels";
import { ChangeComposer } from "./change-composer";
import {
  useEvaluateChange,
  useExecuteChange,
  useRequestApprovals,
  useReviseChange,
  useSelectOption,
  type ChangeSlotsInput,
} from "./api";

type ChangeDetail = components["schemas"]["ChangeDetail"];
type Option = components["schemas"]["Option"];
type RateLine = components["schemas"]["RateLine"];
type Clause = components["schemas"]["Clause"];
type SelectOptionPayload = components["schemas"]["SelectOptionPayload"];
type ExecutionResultPayload = components["schemas"]["ExecutionResultPayload"];
type ChangeSlots = components["schemas"]["ChangeSlots"];

export function ChangeCard({
  detail,
  rateLines,
  clauses,
}: {
  detail: ChangeDetail;
  rateLines: RateLine[];
  clauses: Clause[];
}) {
  const { change } = detail;
  const revision = detail.revisions[detail.revisions.length - 1];
  const [editing, setEditing] = useState(false);
  const [readback, setReadback] = useState<SelectOptionPayload | null>(null);
  const [executed, setExecuted] = useState<ExecutionResultPayload | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const revise = useReviseChange();
  const evaluate = useEvaluateChange();
  const select = useSelectOption();
  const requestApprovals = useRequestApprovals();
  const execute = useExecuteChange();
  const error =
    revise.error ??
    evaluate.error ??
    select.error ??
    requestApprovals.error ??
    execute.error;

  const ids = { changeId: change.change_id, revision: change.current_revision };
  const selected = detail.options.find(
    (o) => o.option_id === change.selected_option_id,
  );
  const editable = !LOCKED_STATES.includes(change.state);

  const saveCorrection = async (slots: ChangeSlotsInput) => {
    await revise.mutateAsync({
      changeId: change.change_id,
      baseRevision: change.current_revision,
      slots,
      reason: "correction",
    });
    setEditing(false);
    setReadback(null);
    setNotice(
      "Correction saved as a new version. Earlier reviews and sign-offs no longer count, so check it again.",
    );
  };

  return (
    <section
      aria-labelledby="change-title"
      className="space-y-6 rounded-2xl card p-5"
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2
            id="change-title"
            className="text-[20px] font-bold tracking-tight"
          >
            The change
          </h2>
          <p className="text-[14px] text-ink-soft" title={change.change_id}>
            Version {change.current_revision}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={change.state} />
        </div>
      </header>

      <Journey
        state={change.state}
        involvesExpert={detail.reviews.length > 0}
        rejectedByExpert={detail.reviews.some((r) => r.status === "rejected")}
      />

      {revision && !editing && <WhatWeHeard slots={revision.slots} />}

      {revision?.classification && !editing && (
        <AgreementCheck classification={revision.classification} />
      )}

      {notice && <Notice tone="waiting" title={notice} />}
      <ErrorBanner error={error} />

      {editing ? (
        <div className="space-y-3 border-t border-line pt-5">
          <h3 className="text-base font-semibold">Correct the change</h3>
          <ChangeComposer
            mode="revise"
            rateLines={rateLines}
            clauses={clauses}
            initial={revision?.slots}
            pending={revise.isPending}
            onSubmit={(slots) => void saveCorrection(slots)}
            onCancel={() => setEditing(false)}
          />
        </div>
      ) : (
        <div className="space-y-4 border-t border-line pt-5">
          <NextStep
            detail={detail}
            selected={selected}
            readback={readback}
            executed={executed}
            busy={
              evaluate.isPending ||
              select.isPending ||
              requestApprovals.isPending ||
              execute.isPending
            }
            onEvaluate={() => {
              setNotice(null);
              void evaluate.mutateAsync(ids);
            }}
            onChoose={(option) =>
              void select
                .mutateAsync({
                  ...ids,
                  optionId: option.option_id,
                  confirmed: false,
                })
                .then(setReadback)
            }
            onConfirm={() => {
              if (!readback) return;
              void select
                .mutateAsync({
                  ...ids,
                  optionId: readback.option.option_id,
                  confirmed: true,
                })
                .then((res) => setReadback(res));
            }}
            onDismissReadback={() => setReadback(null)}
            onRequestApprovals={() => {
              if (selected) {
                void requestApprovals.mutateAsync({
                  ...ids,
                  optionId: selected.option_id,
                });
              }
            }}
            onExecute={() => {
              if (selected) {
                void execute
                  .mutateAsync({ ...ids, optionId: selected.option_id })
                  .then(setExecuted);
              }
            }}
          />
          {editable && (
            <Button variant="ghost" onClick={() => setEditing(true)}>
              Correct something
            </Button>
          )}
        </div>
      )}
    </section>
  );
}

function WhatWeHeard({ slots }: { slots: ChangeSlots }) {
  const items = slots.items?.value ?? [];
  const type = slots.change_type?.value;
  return (
    <div className="space-y-2">
      <p className="text-[13px] font-semibold text-ink-soft">
        What we heard{type ? ` · ${CHANGE_TYPE_COPY[type] ?? type}` : ""}
      </p>
      <ul className="space-y-1.5 text-base">
        {items.map((it, idx) => (
          <li key={idx} className="flex flex-wrap items-baseline gap-x-2">
            <span className="font-semibold tabular-nums">
              {it.quantity.value} ×
            </span>
            <span>{it.description}</span>
            {it.asset_ids.length > 0 && (
              <span className="font-mono text-xs text-ink-soft">
                {it.asset_ids.join(", ")}
              </span>
            )}
          </li>
        ))}
        {slots.substitution?.value && (
          <li>
            Replace <strong>{slots.substitution.value.from_item}</strong> with{" "}
            <strong>{slots.substitution.value.to_item}</strong>
          </li>
        )}
        <li className={cx(!slots.requested_date?.value && "text-amber-800")}>
          {slots.requested_date?.value
            ? `Needed by ${slots.requested_date.value}`
            : "No date given yet"}
        </li>
        {slots.notes?.value && (
          <li className="text-ink-soft">“{slots.notes.value}”</li>
        )}
        {items.length === 0 && (
          <li className="text-amber-800">No work items yet</li>
        )}
      </ul>
    </div>
  );
}

function AgreementCheck({
  classification,
}: {
  classification: components["schemas"]["Classification"];
}) {
  const copy = VERDICT_COPY[classification.verdict];
  return (
    <div className="space-y-2 rounded-2xl bg-paper p-4">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-[13px] font-semibold text-ink-soft">
          Against the agreement
        </p>
        <Pill tone={copy.tone}>{copy.title}</Pill>
      </div>
      <p className="text-sm text-ink">{copy.detail}</p>
      {classification.reasons.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-5 text-sm text-ink-soft">
          {classification.reasons.map((reason, idx) => (
            <li key={idx}>{reason}</li>
          ))}
        </ul>
      )}
      {classification.citations.length > 0 && (
        <p className="text-xs text-ink-soft">
          Source:{" "}
          {classification.citations
            .map((c) => `clause ${c.clause_id} (agreement v${c.version})`)
            .join(", ")}
        </p>
      )}
    </div>
  );
}

function NextStep({
  detail,
  selected,
  readback,
  executed,
  busy,
  onEvaluate,
  onChoose,
  onConfirm,
  onDismissReadback,
  onRequestApprovals,
  onExecute,
}: {
  detail: ChangeDetail;
  selected: Option | undefined;
  readback: SelectOptionPayload | null;
  executed: ExecutionResultPayload | null;
  busy: boolean;
  onEvaluate: () => void;
  onChoose: (option: Option) => void;
  onConfirm: () => void;
  onDismissReadback: () => void;
  onRequestApprovals: () => void;
  onExecute: () => void;
}) {
  const { change } = detail;

  switch (change.state) {
    case "draft":
    case "clarification":
      return (
        <div className="space-y-3">
          <StepHeading title="Next: check it against the agreement">
            Accord decides what&rsquo;s included, what&rsquo;s billable and what
            needs an expert.
          </StepHeading>
          {detail.current_issues.length > 0 && (
            <ul className="space-y-1 rounded-2xl bg-amber-50 p-3 text-sm text-amber-950">
              {detail.current_issues.map((issue) => (
                <li key={issue.code}>• {issue.message}</li>
              ))}
            </ul>
          )}
          <Button size="lg" disabled={busy} onClick={onEvaluate}>
            Check against the agreement
          </Button>
        </div>
      );

    case "evaluated":
      if (readback && !readback.confirmed) {
        return (
          <div className="space-y-4 rounded-2xl bg-accent-soft p-5">
            <StepHeading title="Read it back before you agree">
              This is exactly what will go for sign-off.
            </StepHeading>
            <blockquote className="border-l-4 border-accent pl-4 text-lg leading-relaxed text-ink">
              {readback.readback.text}
            </blockquote>
            {readback.next_steps.length > 0 && (
              <p className="text-sm text-ink-soft">
                Then: {readback.next_steps.join(" → ")}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button size="lg" disabled={busy} onClick={onConfirm}>
                Yes, that&rsquo;s right
              </Button>
              <Button variant="ghost" onClick={onDismissReadback}>
                Not quite
              </Button>
            </div>
          </div>
        );
      }
      if (selected) {
        return (
          <div className="space-y-3">
            <StepHeading title="Next: send it for sign-off">
              The customer and, above the limit, a manager approve this exact
              version.
            </StepHeading>
            <OptionSummary option={selected} />
            <Button size="lg" disabled={busy} onClick={onRequestApprovals}>
              Send for sign-off
            </Button>
          </div>
        );
      }
      return (
        <div className="space-y-3">
          <StepHeading title="Pick a way forward">
            Prices come from the rate card. Anything unknown is shown as
            unknown.
          </StepHeading>
          <OptionChooser
            options={detail.options}
            busy={busy}
            onChoose={onChoose}
          />
        </div>
      );

    case "specialist_review":
      return (
        <Waiting tone="expert" title="With an expert">
          A qualified reviewer is checking this version. Nothing moves until
          they decide.
          <PendingList detail={detail} />
        </Waiting>
      );

    case "awaiting_authorization":
      return (
        <Waiting tone="waiting" title="Waiting for sign-off">
          <ul className="mt-2 space-y-1.5">
            {detail.approvals
              .filter((a) => a.revision === change.current_revision)
              .map((a) => (
                <li
                  key={a.approval_id}
                  className="flex items-center justify-between gap-2"
                >
                  <span>
                    {a.required_role === "customer"
                      ? "Client"
                      : "Business approver"}
                  </span>
                  <StatusBadge status={a.status} />
                </li>
              ))}
          </ul>
        </Waiting>
      );

    case "authorized":
      return (
        <div className="space-y-3">
          <StepHeading title="Signed off. Post it.">
            Accord re-checks stock, schedule and versions, then writes to the
            business systems.
          </StepHeading>
          {selected && <OptionSummary option={selected} />}
          <Button size="lg" disabled={busy} onClick={onExecute}>
            Post change
          </Button>
        </div>
      );

    case "executing":
      return (
        <Waiting tone="neutral" title="Posting to the business systems…" />
      );

    case "posted":
    case "completed":
    case "invoiced":
    case "reconciled":
      return (
        <div className="space-y-3 rounded-2xl bg-accent-soft p-5 text-accent-strong">
          <p className="flex items-center gap-2 text-lg font-semibold">
            <span className="flex size-7 items-center justify-center rounded-full bg-accent text-white">
              <IconCheck />
            </span>
            Posted and verified
          </p>
          <p className="text-sm text-ink">
            {executed?.verified_work_order
              ? `Work order is now at version ${executed.verified_work_order.version}.`
              : "Every write was checked after posting."}{" "}
            Billing is prepared, not charged.
          </p>
          {executed && Object.keys(executed.external_ids).length > 0 && (
            <dl className="grid gap-1 font-mono text-xs text-ink-soft">
              {Object.entries(executed.external_ids).map(([k, v]) => (
                <div key={k} className="flex gap-2">
                  <dt>{k}</dt>
                  <dd className="text-ink">{v}</dd>
                </div>
              ))}
            </dl>
          )}
          <Link
            to="/"
            className="flex min-h-11 items-center justify-center rounded-full bg-accent text-sm font-semibold text-white"
          >
            Back to home
          </Link>
        </div>
      );

    case "partially_failed":
    case "failed":
      return (
        <Waiting tone="blocked" title="Not fully posted">
          Some writes didn&rsquo;t go through. Operations can resume it safely,
          and nothing is posted twice.
        </Waiting>
      );

    case "rejected":
      return (
        <Waiting tone="blocked" title="Declined">
          The change was declined. The history is kept, and nothing was posted.
        </Waiting>
      );

    case "expired":
      return (
        <Waiting tone="neutral" title="Sign-off expired">
          Correct or re-check the change to start a fresh sign-off.
        </Waiting>
      );

    case "cancelled":
      return <Waiting tone="neutral" title="Cancelled" />;
  }
}

function StepHeading({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div>
      <h3 className="text-base font-semibold text-ink">{title}</h3>
      {children && <p className="mt-0.5 text-sm text-ink-soft">{children}</p>}
    </div>
  );
}

function Waiting({
  tone,
  title,
  children,
}: {
  tone: "neutral" | "waiting" | "expert" | "blocked";
  title: string;
  children?: ReactNode;
}) {
  return (
    <Notice tone={tone} title={title}>
      {children}
    </Notice>
  );
}

function PendingList({ detail }: { detail: ChangeDetail }) {
  if (detail.pending_items.length === 0) return null;
  return (
    <ul className="mt-2 space-y-1">
      {detail.pending_items.map((p) => (
        <li key={p.item_id}>• {p.summary}</li>
      ))}
    </ul>
  );
}

function OptionSummary({ option }: { option: Option }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 rounded-2xl bg-paper p-4">
      <div>
        <p className="text-sm font-semibold">
          {OPTION_COPY[option.kind].title}
        </p>
        <p className="text-xs text-ink-soft">
          {option.scheduled_date ? `On ${option.scheduled_date}` : "No date"} ·{" "}
          {option.labour_minutes} min labour
        </p>
      </div>
      <MoneyDisplay
        amountMinor={option.total.amount_minor}
        currency={option.total.currency}
        className="text-2xl font-semibold tracking-tight"
      />
    </div>
  );
}

function OptionChooser({
  options,
  busy,
  onChoose,
}: {
  options: Option[];
  busy: boolean;
  onChoose: (option: Option) => void;
}) {
  const sorted = [...options].sort((a, b) =>
    a.kind === "status_quo" ? 1 : b.kind === "status_quo" ? -1 : 0,
  );
  return (
    <ul className="grid gap-3">
      {sorted.map((opt) => {
        const copy = OPTION_COPY[opt.kind];
        const disabled = opt.feasibility !== "feasible" || busy;
        return (
          <li
            key={opt.option_id}
            className={cx(
              "flex flex-col gap-4 rounded-2xl border p-5",
              opt.kind === "status_quo"
                ? "border-dashed border-line bg-paper"
                : "border-line bg-white",
            )}
          >
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <p className="font-semibold">{copy.title}</p>
                {opt.feasibility !== "feasible" && (
                  <StatusBadge status={opt.feasibility} />
                )}
              </div>
              <p className="text-xs text-ink-soft">{copy.blurb}</p>
            </div>
            <div>
              <MoneyDisplay
                amountMinor={opt.total.amount_minor}
                currency={opt.total.currency}
                className="text-3xl font-semibold tracking-tight"
              />
              <p className="mt-1 text-xs text-ink-soft">
                {opt.scheduled_date
                  ? `Done by ${opt.scheduled_date}`
                  : "No date change"}{" "}
                · {opt.labour_minutes} min labour
              </p>
            </div>
            {opt.lines.length > 0 && (
              <ul className="space-y-1 border-t border-line pt-3 text-xs text-ink-soft">
                {opt.lines.map((line, i) => (
                  <li key={i} className="flex justify-between gap-2">
                    <span>
                      {line.quantity.value} × {line.description}
                    </span>
                    <MoneyDisplay
                      amountMinor={line.amount.amount_minor}
                      currency={line.amount.currency}
                    />
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap gap-1.5">
              {opt.requires_specialist && (
                <Pill tone="expert">Needs an expert&rsquo;s OK</Pill>
              )}
              {opt.missing.map((m) => (
                <Pill key={m} tone="waiting">
                  Unknown: {m}
                </Pill>
              ))}
            </div>
            <Button
              variant={opt.kind === "status_quo" ? "secondary" : "primary"}
              disabled={disabled}
              onClick={() => onChoose(opt)}
              className="mt-auto w-full"
            >
              Choose {copy.title.toLowerCase()}
            </Button>
          </li>
        );
      })}
    </ul>
  );
}
