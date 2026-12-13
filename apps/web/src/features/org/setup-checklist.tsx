import { Link } from "react-router";
import {
  Button,
  cx,
  ErrorBanner,
  IconCheck,
  IconChevron,
} from "../../components/ui";
import { useAddSampleTeam, useOrgSummary } from "./api";

/**
 * A new organization's first steps, on the admin's Home until they are all done. Each step
 * opens the screen that does it; the ticks come from what the organization really has.
 */
export function SetupChecklist() {
  const summary = useOrgSummary();
  const fill = useAddSampleTeam();
  const setup = summary.data?.setup;
  if (!setup) return null;
  const steps = [
    {
      done: setup.has_technician,
      title: "Add a technician",
      detail: "They say what changed on site.",
      to: "/team/people/new?role=worker",
    },
    {
      done: setup.has_approver,
      title: "Add an approver",
      detail: "They sign off spend within a limit.",
      to: "/team/people/new?role=approver",
    },
    {
      done: setup.has_expert,
      title: "Add an expert",
      detail: "They answer the safety questions.",
      to: "/team/people/new?role=specialist",
    },
    {
      done: setup.has_client,
      title: "Add a client",
      detail: "A business you work for, with its service plan.",
      to: "/team/clients/new",
    },
    {
      done: setup.has_client_contact,
      title: "Add the client's contact",
      detail: "The person who signs off for that client.",
      to: "/team/people/new?role=customer",
    },
    {
      done: setup.has_job,
      title: "Book a job",
      detail: "A visit for your technician. Then they can talk to Accord.",
      to: "/team/jobs/new",
    },
  ];
  const done = steps.filter((s) => s.done).length;
  if (done === steps.length) return null;

  return (
    <section aria-labelledby="setup-title" className="space-y-2">
      <div className="flex items-baseline justify-between px-1">
        <h2 id="setup-title" className="text-[15px] font-semibold">
          Set up {summary.data?.organization.name}
        </h2>
        <span className="text-[13px] text-ink-soft">
          {done} of {steps.length} done
        </span>
      </div>
      <div className="space-y-3 rounded-2xl p-4 card">
        <div>
          <p className="text-[16px] font-semibold">Just trying Accord?</p>
          <p className="text-[14px] leading-snug text-ink-soft">
            We&rsquo;ll add a sample team, a client and a job, so you can try
            every role in a minute. You can change or remove any of it later.
          </p>
        </div>
        <ErrorBanner error={fill.error} />
        <Button
          size="lg"
          className="w-full"
          disabled={fill.isPending}
          onClick={() => fill.mutate()}
        >
          {fill.isPending ? "Setting up…" : "Fill it in for me"}
        </Button>
      </div>
      <p className="px-1 pt-2 text-[14px] text-ink-soft">
        Or set it up yourself:
      </p>
      <ol className="divide-y divide-line overflow-hidden rounded-2xl card">
        {steps.map((step) => (
          <li key={step.title}>
            <Link
              to={step.to}
              className="flex min-h-16 items-center gap-3 px-4 py-2"
            >
              <span
                aria-hidden="true"
                className={cx(
                  "flex size-6 shrink-0 items-center justify-center rounded-full ring-1 ring-inset",
                  step.done
                    ? "bg-accent text-white ring-accent"
                    : "bg-white ring-line",
                )}
              >
                {step.done && <IconCheck className="size-3.5" />}
              </span>
              <span className="min-w-0 flex-1">
                <span
                  className={cx(
                    "block text-[16px] font-semibold",
                    step.done && "text-ink-soft line-through",
                  )}
                >
                  {step.title}
                </span>
                <span className="block text-[14px] text-ink-soft">
                  {step.detail}
                </span>
              </span>
              <IconChevron className="size-4 text-stone-300" />
              <span className="sr-only">{step.done ? "Done" : "To do"}</span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
