import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import {
  Button,
  ErrorBanner,
  Loading,
  MoneyDisplay,
  Notice,
  Screen,
  StatusBadge,
} from "../components/ui";
import { useAdminTestReset, useDemoSnapshot } from "../features/ops/api";
import { useOrgSummary } from "../features/org/api";

export function SystemsScreen() {
  const { user } = useCurrentUser();
  const snapshot = useDemoSnapshot();
  const data = snapshot.data;
  // Only the shared demo company can be reset; organizations people create are theirs.
  const demo = useOrgSummary().data?.demo ?? false;

  return (
    <Screen
      back="/profile"
      title="Live business systems"
      action={
        <Button variant="ghost" onClick={() => void snapshot.refetch()}>
          Refresh
        </Button>
      }
    >
      <p className="px-1 text-[15px] text-ink-soft">
        The work orders, stock and billing Accord writes to. They change only
        after a sign-off.
      </p>
      <ErrorBanner error={snapshot.error} />
      {snapshot.isPending && <Loading label="Reading the business systems…" />}

      {data && (
        <div className="space-y-5">
          <Panel title="Work orders">
            <ul className="space-y-2">
              {data.work_orders.map((wo) => (
                <li
                  key={wo.job_id}
                  className="rounded-2xl bg-paper p-4 text-sm"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold">
                      {wo.job_id} · v{wo.version}
                    </span>
                    <StatusBadge status={wo.status} />
                  </div>
                  <p className="mt-1 text-ink-soft">
                    Visit {wo.scheduled_date ?? "not scheduled"} ·{" "}
                    {wo.added_items?.length ?? 0} added item(s)
                    {wo.linked_change_id ? (
                      <>
                        {" "}
                        · from{" "}
                        <Link
                          to={`/changes/${wo.linked_change_id}`}
                          className="font-mono underline"
                        >
                          {wo.linked_change_id}
                        </Link>
                      </>
                    ) : null}
                  </p>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Stock">
            <ul className="grid grid-cols-2 gap-2">
              {data.inventory.map((inv) => (
                <li key={inv.item_id} className="rounded-2xl bg-paper p-3">
                  <p className="font-mono text-xs text-ink-soft">
                    {inv.item_id}
                  </p>
                  <p className="text-lg font-semibold tabular-nums">
                    {inv.available}{" "}
                    <span className="text-sm font-normal text-ink-soft">
                      {inv.unit}
                    </span>
                  </p>
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title={`Draft billing (${data.billing_items.length})`}>
            {data.billing_items.length === 0 ? (
              <p className="text-sm text-ink-soft">
                No billing items yet. Nothing is charged automatically.
              </p>
            ) : (
              <ul className="space-y-2">
                {data.billing_items.map((bill) => (
                  <li
                    key={bill.billing_id}
                    className="flex items-center justify-between gap-2 rounded-2xl bg-accent-soft p-3 text-sm"
                  >
                    <span className="font-mono">
                      {bill.billing_id} · {bill.change_id}
                    </span>
                    <MoneyDisplay
                      amountMinor={bill.amount_minor}
                      currency={bill.currency}
                      className="font-semibold"
                    />
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title={`Accord changes (${data.changes.length})`}>
            <ul className="space-y-2">
              {data.changes.map((chg) => (
                <li
                  key={chg.change_id}
                  className="flex items-center justify-between gap-2 rounded-2xl bg-paper p-3 text-sm"
                >
                  <Link
                    to={`/changes/${chg.change_id}`}
                    className="font-mono underline-offset-4 hover:underline"
                  >
                    {chg.change_id} · {chg.job_id} · v{chg.current_revision}
                  </Link>
                  <StatusBadge status={chg.state} />
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      )}
      {user?.roles.includes("admin") && demo && <ResetWorkspace />}
    </Screen>
  );
}

/** Administrators only: wipe the workspace back to its starting point. */
function ResetWorkspace() {
  const reset = useAdminTestReset();
  const [done, setDone] = useState<string | null>(null);
  const run = (withTasks: boolean) =>
    void reset
      .mutateAsync({ demoTasks: withTasks })
      .then(() =>
        setDone(
          withTasks
            ? "Workspace reset. Everyone has a starter task."
            : "Workspace reset to an empty start.",
        ),
      );
  return (
    <details className="rounded-2xl card p-4">
      <summary className="min-h-8 cursor-pointer text-[15px] font-semibold">
        Reset workspace
      </summary>
      <div className="mt-3 space-y-2">
        <p className="text-[14px] text-ink-soft">
          Clears every change, sign-off and conversation, and restores the
          business systems.
        </p>
        <ErrorBanner error={reset.error} />
        {done && <Notice title={done} />}
        <Button
          className="w-full"
          disabled={reset.isPending}
          onClick={() => run(true)}
        >
          {reset.isPending ? "Resetting…" : "Reset with starter tasks"}
        </Button>
        <Button
          variant="danger"
          className="w-full"
          disabled={reset.isPending}
          onClick={() => run(false)}
        >
          Reset to empty
        </Button>
      </div>
    </details>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3 rounded-2xl card p-4">
      <h2 className="text-[15px] font-semibold">{title}</h2>
      {children}
    </section>
  );
}
