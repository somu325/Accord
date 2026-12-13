import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import { LogoMark } from "../components/brand";
import {
  Button,
  ErrorBanner,
  Field,
  IconBack,
  inputClass,
} from "../components/ui";
import { useCreateOrganization } from "../features/org/api";

/**
 * Start an organization. Whoever creates it is its admin, and lands on a short checklist:
 * add the team, a client and a job.
 */
export function CreateOrganizationScreen() {
  const navigate = useNavigate();
  const { setSession } = useCurrentUser();
  const create = useCreateOrganization();
  const [orgName, setOrgName] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const ready = orgName.trim() && name.trim() && email.trim();

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!ready) return;
    try {
      const result = await create.mutateAsync({
        organization_name: orgName.trim(),
        your_name: name.trim(),
        email: email.trim(),
      });
      setSession(result.token, result.user);
      navigate("/", { replace: true });
    } catch {
      // Shown by ErrorBanner.
    }
  };

  return (
    <div className="flex min-h-dvh flex-col px-6 pt-4 pb-10">
      <Link
        to="/login"
        aria-label="Back to sign in"
        className="-ml-2 inline-flex size-11 items-center justify-center rounded-full text-accent-strong hover:bg-black/5"
      >
        <IconBack className="size-6" />
      </Link>
      <header className="animate-fade-up mt-4 space-y-5">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-accent text-white">
          <LogoMark className="size-8" />
        </span>
        <div className="space-y-2">
          <h1 className="text-[2rem] leading-tight font-bold tracking-tight">
            Create your organization
          </h1>
          <p className="text-[17px] leading-snug text-ink-soft">
            You&rsquo;ll be its admin. Next you add your team, a client and a
            job.
          </p>
        </div>
      </header>

      <form
        onSubmit={(ev) => void submit(ev)}
        className="animate-fade-up mt-8 space-y-4"
      >
        <ErrorBanner error={create.error} />
        <Field label="Organization name" htmlFor="org-name">
          <input
            id="org-name"
            required
            autoFocus
            maxLength={80}
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            placeholder="Coolair Services"
            className={inputClass}
          />
        </Field>
        <Field label="Your name" htmlFor="org-you">
          <input
            id="org-you"
            required
            maxLength={80}
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Asha Rao"
            className={inputClass}
          />
        </Field>
        <Field
          label="Your work email"
          htmlFor="org-email"
          hint="You sign in with it. Each email has one account."
        >
          <input
            id="org-email"
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            required
            maxLength={120}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@company.com"
            className={inputClass}
          />
        </Field>
        <Button
          type="submit"
          size="lg"
          className="w-full"
          disabled={!ready || create.isPending}
        >
          {create.isPending ? "Creating…" : "Create organization"}
        </Button>
      </form>
    </div>
  );
}
