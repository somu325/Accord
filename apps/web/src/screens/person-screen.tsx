import { useState, type FormEvent } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import type { Role } from "../auth/auth-context";
import { useCurrentUser } from "../auth/auth-context";
import {
  Button,
  cx,
  ErrorBanner,
  Field,
  IconCheck,
  inputClass,
  Loading,
  Notice,
  Screen,
} from "../components/ui";
import { suggestEmail } from "../lib/emails";
import { ROLE_COPY } from "../lib/labels";
import { minorToWholeRupees, rupeesToMinor } from "../lib/money";
import {
  useAddPerson,
  useClients,
  useOrgSummary,
  usePeople,
  useUpdatePerson,
  type Person,
} from "../features/org/api";

const ROLE_ORDER: Role[] = [
  "worker",
  "ops",
  "approver",
  "specialist",
  "customer",
  "admin",
];

// A sensible first limit; the admin can change it before saving.
const DEFAULT_LIMIT = "25,000";

function isRole(value: string | null): value is Role {
  return ROLE_ORDER.some((r) => r === value);
}

/** Add a person, or change what someone on the team can do. Admins only. */
export function PersonScreen() {
  const { userId } = useParams();
  const people = usePeople();
  if (!userId) return <PersonForm />;
  const person = people.data?.people.find((p) => p.user_id === userId);
  if (people.isPending) {
    return (
      <Screen back="/team?view=people" title="Person">
        <Loading label="Loading…" />
      </Screen>
    );
  }
  if (!person) {
    return (
      <Screen back="/team?view=people" title="Person">
        <Notice
          tone="neutral"
          title="This person isn't in your organization."
        />
      </Screen>
    );
  }
  return <PersonForm key={person.user_id} person={person} />;
}

function PersonForm({ person }: { person?: Person }) {
  const navigate = useNavigate();
  const { user } = useCurrentUser();
  const [params] = useSearchParams();
  const summary = useOrgSummary();
  const clients = useClients();
  const add = useAddPerson();
  const update = useUpdatePerson(person?.user_id ?? "");
  const preset = params.get("role");

  const [name, setName] = useState(person?.display_name ?? "");
  // Until the admin types an email, offer one from the name and the company's domain.
  const [typedEmail, setTypedEmail] = useState<string | null>(
    person?.email ?? null,
  );
  const [roles, setRoles] = useState<Role[]>(
    person?.roles ?? (isRole(preset) ? [preset] : []),
  );
  const [limit, setLimit] = useState(
    person?.approval_limit
      ? String(minorToWholeRupees(person.approval_limit.amount_minor))
      : preset === "approver"
        ? DEFAULT_LIMIT
        : "",
  );
  // null: not chosen yet, so an expert covers every topic until the admin narrows it.
  const [chosenTopics, setTopics] = useState<string[] | null>(
    person?.specialist_domains ?? null,
  );
  const [chosenClient, setClientId] = useState(person?.customer_id ?? "");

  const email = typedEmail ?? suggestEmail(name, user?.email) ?? "";
  const allTopics = (summary.data?.expert_topics ?? []).map((t) => t.topic);
  const topics = chosenTopics ?? allTopics;
  const clientList = clients.data?.clients ?? [];
  // With one client there is only one business a contact can sign off for.
  const clientId =
    chosenClient ||
    (clientList.length === 1 ? (clientList[0]?.client.customer_id ?? "") : "");

  const isSelf = person?.user_id === user?.user_id;
  const busy = add.isPending || update.isPending;
  const limitMinor = rupeesToMinor(limit);

  const toggleRole = (role: Role) => {
    if (role === "approver" && !roles.includes(role) && !limit) {
      setLimit(DEFAULT_LIMIT);
    }
    setRoles((current) => {
      if (current.includes(role)) return current.filter((r) => r !== role);
      // A client contact signs off for their own business only, so it stands alone.
      if (role === "customer") return ["customer"];
      return [...current.filter((r) => r !== "customer"), role];
    });
  };

  const missing: string[] = [];
  if (!name.trim()) missing.push("a name");
  if (!person && !email.trim()) missing.push("an email");
  if (roles.length === 0) missing.push("what they do");
  if (roles.includes("approver") && limitMinor === null)
    missing.push("a spending limit");
  if (roles.includes("specialist") && topics.length === 0)
    missing.push("what they're expert in");
  if (roles.includes("customer") && !clientId) missing.push("their client");

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (missing.length > 0) return;
    const details = {
      roles,
      approval_limit_minor: roles.includes("approver") ? limitMinor : null,
      expert_topics: roles.includes("specialist") ? topics : [],
      client_id: roles.includes("customer") ? clientId : null,
    };
    try {
      if (person) {
        await update.mutateAsync({ display_name: name.trim(), ...details });
      } else {
        await add.mutateAsync({
          display_name: name.trim(),
          email: email.trim(),
          ...details,
        });
      }
      navigate("/team?view=people", { replace: true });
    } catch {
      // Shown by ErrorBanner.
    }
  };

  const setActive = async (active: boolean) => {
    try {
      await update.mutateAsync({ active });
      navigate("/team?view=people", { replace: true });
    } catch {
      // Shown by ErrorBanner.
    }
  };

  return (
    <Screen
      back="/team?view=people"
      title={person ? person.display_name : "Add a person"}
    >
      <form onSubmit={(ev) => void submit(ev)} className="space-y-6">
        <ErrorBanner error={add.error ?? update.error} />
        {person && !person.active && (
          <Notice tone="waiting" title="No access">
            They can&rsquo;t sign in until you give access back.
          </Notice>
        )}

        <div className="space-y-4">
          <Field label="Name" htmlFor="person-name">
            <input
              id="person-name"
              required
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Vikram Shah"
              className={inputClass}
            />
          </Field>
          <Field
            label="Work email"
            htmlFor="person-email"
            hint={
              person
                ? "The email they sign in with. It can't be changed."
                : typedEmail === null && email
                  ? "Suggested from their name. Change it if theirs is different."
                  : "They sign in with this. No password; it's a demo."
            }
          >
            <input
              id="person-email"
              type="email"
              inputMode="email"
              autoCapitalize="none"
              spellCheck={false}
              required
              readOnly={Boolean(person)}
              maxLength={120}
              value={email}
              onChange={(e) => setTypedEmail(e.target.value)}
              placeholder="name@company.com"
              className={cx(inputClass, person && "bg-stone-50 text-ink-soft")}
            />
          </Field>
        </div>

        <fieldset className="space-y-2">
          <legend className="mb-2 px-1 text-sm font-medium text-ink">
            What they do
          </legend>
          <ul className="divide-y divide-line overflow-hidden rounded-2xl card">
            {ROLE_ORDER.map((role) => {
              const on = roles.includes(role);
              const locked = isSelf && role === "admin";
              return (
                <li key={role}>
                  <label
                    className={cx(
                      "flex min-h-16 cursor-pointer items-center gap-3 px-4 py-2",
                      locked && "cursor-default opacity-70",
                    )}
                  >
                    <input
                      type="checkbox"
                      className="sr-only"
                      checked={on}
                      disabled={locked}
                      onChange={() => toggleRole(role)}
                    />
                    <span
                      aria-hidden="true"
                      className={cx(
                        "flex size-6 shrink-0 items-center justify-center rounded-full ring-1 ring-inset",
                        on
                          ? "bg-accent text-white ring-accent"
                          : "bg-white ring-line",
                      )}
                    >
                      {on && <IconCheck className="size-3.5" />}
                    </span>
                    <span className="min-w-0">
                      <span className="block text-[16px] font-semibold">
                        {role === "customer"
                          ? "Client contact"
                          : ROLE_COPY[role].title}
                      </span>
                      <span className="block text-[14px] leading-snug text-ink-soft">
                        {ROLE_COPY[role].blurb}
                      </span>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </fieldset>

        {roles.includes("approver") && (
          <Field
            label="Can sign off up to (₹)"
            htmlFor="person-limit"
            hint="Bigger changes need someone with a higher limit."
          >
            <input
              id="person-limit"
              inputMode="numeric"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              placeholder="25000"
              className={inputClass}
            />
          </Field>
        )}

        {roles.includes("specialist") && (
          <fieldset className="space-y-2">
            <legend className="mb-2 px-1 text-sm font-medium text-ink">
              Expert in
            </legend>
            <div className="flex flex-wrap gap-2">
              {(summary.data?.expert_topics ?? []).map((t) => {
                const on = topics.includes(t.topic);
                return (
                  <button
                    key={t.topic}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setTopics(
                        on
                          ? topics.filter((x) => x !== t.topic)
                          : [...topics, t.topic],
                      )
                    }
                    className={cx(
                      "min-h-10 rounded-full px-4 text-[15px] ring-1 ring-inset",
                      on
                        ? "bg-accent text-white ring-accent"
                        : "bg-white text-ink ring-line",
                    )}
                  >
                    {t.label}
                  </button>
                );
              })}
            </div>
          </fieldset>
        )}

        {roles.includes("customer") && (
          <Field
            label="Signs off for"
            htmlFor="person-client"
            hint={
              clientList.length === 0
                ? "Add the client first, in Clients."
                : undefined
            }
          >
            <select
              id="person-client"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              className={inputClass}
            >
              <option value="">Choose a client</option>
              {clientList.map((c) => (
                <option key={c.client.customer_id} value={c.client.customer_id}>
                  {c.client.name}
                </option>
              ))}
            </select>
          </Field>
        )}

        <div className="space-y-2">
          <Button
            type="submit"
            size="lg"
            className="w-full"
            disabled={busy || missing.length > 0}
          >
            {busy ? "Saving…" : person ? "Save changes" : "Add person"}
          </Button>
          {missing.length > 0 && (
            <p className="px-1 text-center text-[14px] text-ink-soft">
              Add {missing.join(", ")}.
            </p>
          )}
        </div>
      </form>

      {person && !isSelf && (
        <Button
          variant={person.active ? "danger" : "secondary"}
          size="lg"
          className="w-full"
          disabled={busy}
          onClick={() => void setActive(!person.active)}
        >
          {person.active ? "Remove access" : "Give access back"}
        </Button>
      )}
    </Screen>
  );
}
