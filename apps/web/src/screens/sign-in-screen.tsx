import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { EnvelopeError } from "../api/client";
import { useCurrentUser } from "../auth/auth-context";
import { forgetAccount, knownAccounts } from "../auth/known-accounts";
import { LogoMark } from "../components/brand";
import {
  Avatar,
  Button,
  ErrorBanner,
  IconChevron,
  inputClass,
} from "../components/ui";
import { useSignIn } from "../features/auth/api";

/**
 * The front door. One question: your work email. What you see after that depends on the
 * roles on your account. Accounts used on this device before are one tap away.
 */
export function SignInScreen() {
  const navigate = useNavigate();
  const { setSession } = useCurrentUser();
  const signIn = useSignIn();
  const [accounts, setAccounts] = useState(knownAccounts);
  const [askEmail, setAskEmail] = useState(accounts.length === 0);
  const [email, setEmail] = useState("");

  const go = async (
    who: { email: string } | { userId: string },
    known?: string,
  ) => {
    try {
      const result = await signIn.mutateAsync(who);
      setSession(result.token, result.user);
      navigate("/", { replace: true });
    } catch (err) {
      // An account removed since this device last used it: stop offering it.
      if (known && err instanceof EnvelopeError && err.httpStatus === 404) {
        forgetAccount(known);
        setAccounts(knownAccounts());
        setAskEmail(true);
      }
    }
  };

  const submit = (ev: FormEvent) => {
    ev.preventDefault();
    if (email.trim()) void go({ email: email.trim() });
  };

  return (
    <div className="flex min-h-dvh flex-col px-6 pt-16 pb-10">
      <header className="animate-fade-up space-y-6">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-accent text-white">
          <LogoMark className="size-8" />
        </span>
        <div className="space-y-2">
          <h1 className="text-[2rem] leading-tight font-bold tracking-tight">
            Welcome to Accord
          </h1>
          <p className="text-[17px] leading-snug text-ink-soft">
            Say what changed on the job. Accord prices it and gets it signed
            off.
          </p>
        </div>
      </header>

      <div className="mt-10 space-y-6">
        <ErrorBanner error={signIn.error} />

        {accounts.length > 0 && (
          <section aria-labelledby="accounts-title" className="space-y-2">
            <h2
              id="accounts-title"
              className="px-1 text-[13px] font-medium text-ink-soft"
            >
              Continue as
            </h2>
            <ul className="divide-y divide-line overflow-hidden rounded-2xl card">
              {accounts.map((a) => (
                <li key={a.userId}>
                  <button
                    type="button"
                    disabled={signIn.isPending}
                    // The email finds the account in any organization.
                    onClick={() =>
                      void go(
                        a.email ? { email: a.email } : { userId: a.userId },
                        a.userId,
                      )
                    }
                    aria-label={`Continue as ${a.name}`}
                    className="flex min-h-16 w-full items-center gap-3 px-4 text-left transition-colors active:bg-stone-50 disabled:opacity-60"
                  >
                    <Avatar name={a.name} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[16px] font-semibold">
                        {a.name}
                      </span>
                      {a.email && (
                        <span className="block truncate text-[14px] text-ink-soft">
                          {a.email}
                        </span>
                      )}
                    </span>
                    <IconChevron className="size-4 text-stone-300" />
                  </button>
                </li>
              ))}
              {!askEmail && (
                <li>
                  <button
                    type="button"
                    onClick={() => setAskEmail(true)}
                    className="flex min-h-14 w-full items-center px-4 text-left text-[16px] font-medium text-accent-strong"
                  >
                    Use another account
                  </button>
                </li>
              )}
            </ul>
          </section>
        )}

        {askEmail && (
          <form onSubmit={submit} className="animate-fade-up space-y-3">
            <label
              htmlFor="sign-in-email"
              className="block px-1 text-[13px] font-medium text-ink-soft"
            >
              Work email
            </label>
            <input
              id="sign-in-email"
              type="email"
              inputMode="email"
              autoComplete="email"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus={accounts.length > 0}
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              className={inputClass}
            />
            <Button
              type="submit"
              size="lg"
              className="w-full"
              disabled={signIn.isPending || !email.trim()}
            >
              {signIn.isPending ? "Signing in…" : "Continue"}
            </Button>
          </form>
        )}
      </div>

      <div className="mt-auto space-y-4 pt-10 text-center">
        <p className="text-[15px] text-ink-soft">
          New to Accord?{" "}
          <Link to="/create" className="font-semibold text-accent-strong">
            Create an organization
          </Link>
        </p>
        <p className="text-[13px] text-ink-soft">
          Accord only listens after you tap the mic.
        </p>
      </div>
    </div>
  );
}
