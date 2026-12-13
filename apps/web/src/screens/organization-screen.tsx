import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import {
  Avatar,
  cx,
  EmptyState,
  ErrorBanner,
  IconChevron,
  IconPlus,
  Loading,
  MoneyDisplay,
  Screen,
  Segmented,
  StatusBadge,
} from "../components/ui";
import { formatDate } from "../lib/dates";
import { roleName } from "../lib/labels";
import {
  useClients,
  useOrgJobs,
  useOrgSummary,
  usePeople,
  usePriceList,
} from "../features/org/api";

type View = "people" | "clients" | "jobs" | "prices";

const VIEWS: { id: View; label: string }[] = [
  { id: "people", label: "People" },
  { id: "clients", label: "Clients" },
  { id: "jobs", label: "Jobs" },
  { id: "prices", label: "Prices" },
];

function isView(value: string | null): value is View {
  return VIEWS.some((v) => v.id === value);
}

/**
 * The organization, for the people who run it: who works here, who you work for, the jobs
 * booked for your technicians, and the price list Accord quotes from.
 */
export function OrganizationScreen() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("view");
  const view: View = isView(requested) ? requested : "people";
  const summary = useOrgSummary();
  const org = summary.data;

  return (
    <Screen title="Team">
      {org && (
        <section className="space-y-3">
          <p className="px-1 text-[17px] font-semibold">
            {org.organization.name}
          </p>
          <div className="grid grid-cols-3 gap-px overflow-hidden rounded-2xl bg-line card">
            <Count label="People" value={org.people} />
            <Count label="Clients" value={org.clients} />
            <Count label="Jobs" value={org.jobs} />
          </div>
        </section>
      )}
      <ErrorBanner error={summary.error} />
      <Segmented
        label="Organization views"
        value={view}
        options={VIEWS}
        onChange={(id) => setParams({ view: id }, { replace: true })}
      />
      {view === "people" && <PeopleView />}
      {view === "clients" && <ClientsView />}
      {view === "jobs" && <JobsView />}
      {view === "prices" && <PricesView />}
    </Screen>
  );
}

function Count({ label, value }: { label: string; value: number }) {
  return (
    <div className="bg-white px-4 py-3">
      <p className="text-[13px] text-ink-soft">{label}</p>
      <p className="text-[24px] leading-tight font-bold tabular-nums">
        {value}
      </p>
    </div>
  );
}

function AddLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="flex min-h-12 items-center justify-center gap-2 rounded-xl bg-accent px-4 text-[16px] font-semibold text-white active:opacity-80"
    >
      <IconPlus />
      {children}
    </Link>
  );
}

function List({ children }: { children: ReactNode }) {
  return (
    <ul className="divide-y divide-line overflow-hidden rounded-2xl card">
      {children}
    </ul>
  );
}

function PeopleView() {
  const { user } = useCurrentUser();
  const people = usePeople();
  const isAdmin = Boolean(user?.roles.includes("admin"));
  const list = people.data?.people ?? [];

  return (
    <div className="space-y-3">
      {isAdmin && <AddLink to="/team/people/new">Add a person</AddLink>}
      <ErrorBanner error={people.error} />
      {people.isPending && <Loading label="Loading your team…" />}
      {list.length > 0 && (
        <List>
          {list.map((p) => {
            const body = (
              <>
                <Avatar name={p.display_name} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[16px] font-semibold">
                    {p.display_name}
                    {p.user_id === user?.user_id && (
                      <span className="font-normal text-ink-soft"> (you)</span>
                    )}
                  </span>
                  <span className="block truncate text-[14px] text-ink-soft">
                    {p.active ? roleName(p) : "No access"}
                    {p.email ? ` · ${p.email}` : ""}
                  </span>
                </span>
              </>
            );
            return (
              <li key={p.user_id} className={cx(!p.active && "opacity-60")}>
                {isAdmin ? (
                  <Link
                    to={`/team/people/${p.user_id}`}
                    className="flex min-h-16 items-center gap-3 px-4 py-2"
                  >
                    {body}
                    <IconChevron className="size-4 text-stone-300" />
                  </Link>
                ) : (
                  <div className="flex min-h-16 items-center gap-3 px-4 py-2">
                    {body}
                  </div>
                )}
              </li>
            );
          })}
        </List>
      )}
    </div>
  );
}

function ClientsView() {
  const clients = useClients();
  const list = clients.data?.clients ?? [];
  return (
    <div className="space-y-3">
      <AddLink to="/team/clients/new">Add a client</AddLink>
      <ErrorBanner error={clients.error} />
      {clients.isPending && <Loading label="Loading clients…" />}
      {clients.data && list.length === 0 && (
        <EmptyState
          title="No clients yet"
          detail="Add the businesses you work for. Each gets a service plan Accord prices from."
        />
      )}
      {list.length > 0 && (
        <List>
          {list.map((c) => (
            <li key={c.client.customer_id} className="px-4 py-3">
              <p className="text-[16px] font-semibold">{c.client.name}</p>
              <p className="text-[14px] text-ink-soft">
                {c.plan}
                {c.covered_units > 0 ? ` · ${c.covered_units} units` : ""}
              </p>
              <p className="text-[14px] text-ink-soft">
                {c.contacts.length > 0
                  ? `Signs off: ${c.contacts.join(", ")}`
                  : "No one signs off yet. Add a client contact in People."}
              </p>
            </li>
          ))}
        </List>
      )}
    </div>
  );
}

function JobsView() {
  const jobs = useOrgJobs();
  const list = jobs.data?.jobs ?? [];
  return (
    <div className="space-y-3">
      <AddLink to="/team/jobs/new">Book a job</AddLink>
      <ErrorBanner error={jobs.error} />
      {jobs.isPending && <Loading label="Loading jobs…" />}
      {jobs.data && list.length === 0 && (
        <EmptyState
          title="No jobs yet"
          detail="Book a visit for one of your technicians. It shows on their Home at once."
        />
      )}
      {list.length > 0 && (
        <List>
          {list.map((row) => (
            <li key={row.job.job_id} className="px-4 py-3">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[16px] font-semibold">
                  {row.client_name ?? row.job.agreement_id}
                </p>
                <StatusBadge status={row.job.status} />
              </div>
              <p className="text-[14px] text-ink-soft">
                Job {row.job.job_id}
                {row.job.scheduled_date
                  ? ` · ${formatDate(row.job.scheduled_date)}`
                  : ""}
                {row.technician_name ? ` · ${row.technician_name}` : ""}
              </p>
              {row.job.notes && (
                <p className="mt-1 text-[14px] text-ink">{row.job.notes}</p>
              )}
            </li>
          ))}
        </List>
      )}
    </div>
  );
}

function PricesView() {
  const prices = usePriceList();
  return (
    <div className="space-y-4">
      <p className="px-1 text-[15px] text-ink-soft">
        What Accord quotes from. A rush job adds a surcharge on top.
      </p>
      <ErrorBanner error={prices.error} />
      {prices.isPending && <Loading label="Loading prices…" />}
      {prices.data?.rate_cards
        .filter((card) => card.lines.length > 0)
        .map((card) => (
          <section key={card.rate_card_id} className="space-y-2">
            <h2 className="px-1 text-[13px] font-medium text-ink-soft">
              {card.rate_card_id === "RC-HVAC"
                ? "HVAC maintenance"
                : card.rate_card_id === "RC-ELEC"
                  ? "Electrical maintenance"
                  : card.rate_card_id}
            </h2>
            <List>
              {card.lines.map((line) => (
                <li
                  key={line.code}
                  className="flex min-h-[3.25rem] items-center justify-between gap-4 px-4 py-2"
                >
                  <span className="text-[16px]">{line.description}</span>
                  <span className="shrink-0 text-right">
                    <MoneyDisplay
                      amountMinor={line.price.amount_minor}
                      currency={line.price.currency}
                      className="font-semibold"
                    />
                    <span className="block text-[13px] text-ink-soft">
                      per {line.unit}
                    </span>
                  </span>
                </li>
              ))}
            </List>
          </section>
        ))}
    </div>
  );
}
