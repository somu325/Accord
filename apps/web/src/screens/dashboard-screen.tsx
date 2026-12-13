import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import { ChangeRow } from "../features/changes/change-row";
import {
  Button,
  cx,
  EmptyState,
  ErrorBanner,
  IconChevron,
  inputClass,
  Loading,
  MoneyDisplay,
  Screen,
  Segmented,
  StatusBadge,
} from "../components/ui";
import { formatDateTime, formatDuration } from "../lib/dates";
import { useApprovals } from "../features/approvals/api";
import {
  useMyLedger,
  useOpsMetrics,
  useReconcileChange,
  useSimulateComplete,
  useSimulateInvoice,
} from "../features/ops/api";
import { useConversations } from "../features/voice/api";
import { useChanges, type ChangeState } from "../features/worker/api";

type View = "changes" | "conversations" | "money";

const VIEWS: { id: View; label: string }[] = [
  { id: "changes", label: "Changes" },
  { id: "conversations", label: "Conversations" },
  { id: "money", label: "Money" },
];

function isView(value: string | null): value is View {
  return VIEWS.some((v) => v.id === value);
}

/** Everything that happened: changes, every conversation with Accord, and the money. */
export function DashboardScreen() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("view");
  const view: View = isView(requested) ? requested : "changes";

  return (
    <Screen title="Dashboard">
      <Segmented
        label="Dashboard views"
        value={view}
        options={VIEWS}
        onChange={(id) => setParams({ view: id }, { replace: true })}
      />
      {view === "changes" && <ChangesView />}
      {view === "conversations" && <ConversationsView />}
      {view === "money" && <MoneyView />}
    </Screen>
  );
}

const FILTERS: { label: string; states: ChangeState[] | null }[] = [
  { label: "All", states: null },
  {
    label: "Open",
    states: ["draft", "clarification", "evaluated", "executing"],
  },
  {
    label: "Waiting",
    states: ["specialist_review", "awaiting_authorization", "authorized"],
  },
  {
    label: "Posted",
    states: ["posted", "completed", "invoiced", "reconciled"],
  },
  {
    label: "Stuck",
    states: ["partially_failed", "failed", "expired", "rejected"],
  },
];

function ChangesView() {
  const { user } = useCurrentUser();
  // Customers see their agreement through their sign-offs, not the internal change list.
  const onlySignOffs = Boolean(
    user?.roles.includes("customer") && user.roles.length === 1,
  );
  return onlySignOffs ? <SignOffHistory /> : <ChangeList />;
}

function ChangeList() {
  const changes = useChanges();
  const [filter, setFilter] = useState(0);
  const all = [...(changes.data?.changes ?? [])].sort((a, b) =>
    b.created_at.localeCompare(a.created_at),
  );
  const states = FILTERS[filter]?.states ?? null;
  const shown = states ? all.filter((c) => states.includes(c.state)) : all;

  return (
    <div className="space-y-3">
      <div
        role="group"
        aria-label="Filter changes"
        className="-mx-4 flex gap-2 overflow-x-auto px-4"
      >
        {FILTERS.map((f, i) => (
          <button
            key={f.label}
            type="button"
            aria-pressed={filter === i}
            onClick={() => setFilter(i)}
            className={cx(
              "min-h-9 shrink-0 rounded-full px-3.5 text-sm ring-1 ring-inset transition",
              filter === i
                ? "bg-accent text-white ring-accent"
                : "bg-white text-ink ring-line",
            )}
          >
            {f.label}
          </button>
        ))}
      </div>
      <ErrorBanner error={changes.error} />
      {changes.isPending && <Loading label="Loading changes…" />}
      {changes.data && shown.length === 0 && (
        <EmptyState
          title="No changes here"
          detail="Changes appear here the moment Accord opens one from a conversation."
        />
      )}
      <ul className="space-y-2">
        {shown.map((chg) => (
          <li key={chg.change_id}>
            <ChangeRow change={chg} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function SignOffHistory() {
  const approvals = useApprovals();
  const list = [...(approvals.data?.approvals ?? [])].sort((a, b) =>
    b.expires_at.localeCompare(a.expires_at),
  );
  return (
    <div className="space-y-3">
      <ErrorBanner error={approvals.error} />
      {approvals.isPending && <Loading label="Loading your sign-offs…" />}
      {approvals.data && list.length === 0 && (
        <EmptyState
          title="No changes yet"
          detail="Every change to your agreement that needs your sign-off is listed here."
        />
      )}
      <ul className="space-y-2">
        {list.map((a) => (
          <li key={a.approval_id} className="space-y-1 rounded-2xl card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">Version {a.revision}</span>
              <StatusBadge status={a.status} />
            </div>
            <p className="text-xs text-ink-soft">
              {a.decided_at
                ? `Decided ${formatDateTime(a.decided_at)}`
                : `Open until ${formatDateTime(a.expires_at)}`}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ConversationsView() {
  const { user } = useCurrentUser();
  const conversations = useConversations();
  const list = conversations.data?.conversations ?? [];
  return (
    <div className="space-y-3">
      <ErrorBanner error={conversations.error} />
      {conversations.isPending && <Loading label="Loading conversations…" />}
      {conversations.data && list.length === 0 && (
        <EmptyState
          title="No conversations yet"
          detail="Tap the mic and talk to Accord. Every conversation is kept here as a transcript."
        />
      )}
      <ul className="space-y-2">
        {list.map((c) => (
          <li key={c.session_id}>
            <Link
              to={`/conversations/${c.session_id}`}
              className="flex items-center gap-3 rounded-2xl card p-4 transition active:scale-[0.99]"
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">
                    {c.job_id ? `Job ${c.job_id}` : "Briefing"}
                  </span>
                  {c.user_id !== user?.user_id && (
                    <span className="text-xs text-ink-soft">
                      by {c.user_name}
                    </span>
                  )}
                </div>
                <p className="line-clamp-2 text-sm text-ink-soft">
                  {c.preview || "No words exchanged."}
                </p>
                <p className="text-xs text-ink-soft">
                  {formatDateTime(c.started_at)} ·{" "}
                  {c.turn_count === 1 ? "1 turn" : `${c.turn_count} turns`}
                  {c.change_ids.length > 0
                    ? ` · ${c.change_ids.length} change`
                    : ""}
                </p>
              </div>
              <IconChevron className="size-4 shrink-0 text-ink-soft" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function MoneyView() {
  const { user } = useCurrentUser();
  const ledger = useMyLedger();
  const isOps = Boolean(
    user?.roles.includes("ops") || user?.roles.includes("admin"),
  );
  const data = ledger.data;

  return (
    <div className="space-y-4">
      <ErrorBanner error={ledger.error} />
      {ledger.isPending && <Loading label="Loading the ledger…" />}
      {data && (
        <dl className="divide-y divide-line rounded-2xl card px-5">
          <Total label="Approved">
            <MoneyDisplay
              amountMinor={data.approved_total.amount_minor}
              currency={data.approved_total.currency}
            />
          </Total>
          <Total label="Invoiced">
            <MoneyDisplay
              amountMinor={data.invoiced_total.amount_minor}
              currency={data.invoiced_total.currency}
            />
          </Total>
          <Total label="Paid" accent>
            <MoneyDisplay
              amountMinor={data.paid_total.amount_minor}
              currency={data.paid_total.currency}
            />
          </Total>
        </dl>
      )}

      {data && data.entries.length === 0 && (
        <EmptyState
          title="No money moved yet"
          detail="Once a change is posted, what was approved, invoiced and paid shows up here."
        />
      )}
      <ul className="space-y-2">
        {data?.entries.map((entry) => (
          <li key={entry.change_id} className="space-y-3 rounded-2xl card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-sm font-semibold">
                {entry.change_id}
              </span>
              <StatusBadge status={entry.reconciliation_state} />
            </div>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <Cell label="Approved">
                <MoneyDisplay
                  amountMinor={entry.approved_amount.amount_minor}
                  currency={entry.approved_amount.currency}
                />
              </Cell>
              <Cell label="Work done">
                {entry.completed ? "Yes" : "Not yet"}
              </Cell>
              <Cell label="Invoiced">
                {entry.invoiced_amount ? (
                  <MoneyDisplay
                    amountMinor={entry.invoiced_amount.amount_minor}
                    currency={entry.invoiced_amount.currency}
                  />
                ) : (
                  "—"
                )}
              </Cell>
              <Cell label="Paid">
                {entry.paid_amount ? (
                  <MoneyDisplay
                    amountMinor={entry.paid_amount.amount_minor}
                    currency={entry.paid_amount.currency}
                  />
                ) : (
                  "—"
                )}
              </Cell>
            </dl>
            {entry.discrepancies.length > 0 && (
              <ul className="space-y-1">
                {entry.discrepancies.map((d, i) => (
                  <li
                    key={i}
                    className="rounded-2xl bg-rose-50 px-3 py-2 text-sm text-rose-900"
                  >
                    <strong>{d.code}</strong> · {d.detail}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>

      {isOps && <MoneyControls />}
      {isOps && <Speed />}
    </div>
  );
}

const POSTED: ChangeState[] = ["posted", "completed", "invoiced", "reconciled"];

/** Stand-ins for the field app and the billing system until they report back on their own. */
function MoneyControls() {
  const changes = useChanges();
  const reconcile = useReconcileChange();
  const simComplete = useSimulateComplete();
  const simInvoice = useSimulateInvoice();
  const [simAmount, setSimAmount] = useState("1150000");
  const posted = (changes.data?.changes ?? []).filter((c) =>
    POSTED.includes(c.state),
  );
  if (posted.length === 0) return null;
  return (
    <details className="rounded-2xl card p-4">
      <summary className="min-h-10 cursor-pointer text-sm font-semibold">
        Record work done and invoices
      </summary>
      <div className="mt-3 space-y-3">
        <ErrorBanner
          error={reconcile.error ?? simComplete.error ?? simInvoice.error}
        />
        <div className="space-y-1.5">
          <label htmlFor="sim-invoice-minor" className="text-sm font-medium">
            Invoice amount (paise)
          </label>
          <input
            id="sim-invoice-minor"
            type="number"
            inputMode="numeric"
            value={simAmount}
            onChange={(e) => setSimAmount(e.target.value)}
            className={cx(inputClass, "font-mono")}
          />
        </div>
        {posted.map((chg) => (
          <div
            key={chg.change_id}
            className="space-y-2 rounded-2xl bg-paper p-3 text-sm"
          >
            <p className="font-mono text-xs">
              {chg.change_id} · {chg.job_id}
            </p>
            <div className="grid grid-cols-3 gap-2">
              <Button
                variant="secondary"
                className="px-2"
                onClick={() => void simComplete.mutateAsync(chg.job_id)}
              >
                Work done
              </Button>
              <Button
                variant="secondary"
                className="px-2"
                onClick={() =>
                  void simInvoice.mutateAsync({
                    workOrderId: chg.job_id,
                    amountMinor: Number.parseInt(simAmount, 10) || 0,
                  })
                }
              >
                Invoice
              </Button>
              <Button
                className="px-2"
                onClick={() => void reconcile.mutateAsync(chg.change_id)}
              >
                Reconcile
              </Button>
            </div>
          </div>
        ))}
      </div>
    </details>
  );
}

function Speed() {
  const metrics = useOpsMetrics();
  const m = metrics.data;
  if (!m) return null;
  return (
    <section className="space-y-2">
      <h2 className="text-[13px] font-semibold text-ink-soft">Speed</h2>
      <dl className="divide-y divide-line rounded-2xl card px-5">
        <Total label="First-audio latency (p50 / p95)">
          {m.first_audio_p50_ms ?? "—"} / {m.first_audio_p95_ms ?? "—"} ms
        </Total>
        <Total label="Tool latency (p50 / p95)">
          {m.tool_p50_ms ?? "—"} / {m.tool_p95_ms ?? "—"} ms
        </Total>
        <Total label="Spoken to posted (average)">
          {m.avg_transaction_seconds !== null &&
          m.avg_transaction_seconds !== undefined
            ? formatDuration(m.avg_transaction_seconds)
            : "—"}
        </Total>
        <Total label="Voice turns · expert escalations">
          {m.voice_turn_count} · {m.escalation_count}
        </Total>
      </dl>
    </section>
  );
}

function Total({
  label,
  accent = false,
  children,
}: {
  label: string;
  accent?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-3.5">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd
        className={cx(
          "text-right text-lg font-semibold tabular-nums",
          accent && "text-accent-strong",
        )}
      >
        {children}
      </dd>
    </div>
  );
}

function Cell({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-ink-soft">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}
