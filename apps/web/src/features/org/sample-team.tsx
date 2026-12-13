import { useNavigate } from "react-router";
import { useCurrentUser } from "../../auth/auth-context";
import { Avatar, Button, ErrorBanner } from "../../components/ui";
import { roleName } from "../../lib/labels";
import { useSignIn } from "../auth/api";
import { useOrgSummary } from "./api";

/**
 * The made-up team an admin added with one tap. Signing in as one of them is the same as
 * typing their email on the sign-in screen; it is only quicker. The admin comes back
 * through Profile → Switch account.
 */
export function SampleTeam() {
  const summary = useOrgSummary();
  const navigate = useNavigate();
  const { user, setSession } = useCurrentUser();
  const signIn = useSignIn();
  const people = summary.data?.sample_people ?? [];
  if (people.length === 0) return null;

  const signInAs = async (email: string) => {
    try {
      const result = await signIn.mutateAsync({ email });
      setSession(result.token, result.user);
      navigate("/", { replace: true });
    } catch {
      // Shown by ErrorBanner.
    }
  };

  return (
    <section aria-labelledby="sample-title" className="space-y-2">
      <div className="px-1">
        <h2 id="sample-title" className="text-[15px] font-semibold">
          Try it as your team
        </h2>
        <p className="text-[14px] text-ink-soft">
          Sign in as anyone below to see Accord their way. Come back with
          Profile → Switch account
          {user ? ` → Continue as ${user.display_name}` : ""}.
        </p>
      </div>
      <ErrorBanner error={signIn.error} />
      <ul className="divide-y divide-line overflow-hidden rounded-2xl card">
        {people.map((person) => (
          <li
            key={person.user_id}
            className="flex min-h-16 items-center gap-3 px-4 py-2"
          >
            <Avatar name={person.display_name} />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[16px] font-semibold">
                {person.display_name}
              </span>
              <span className="block truncate text-[14px] text-ink-soft">
                {roleName(person)}
              </span>
            </span>
            <Button
              variant="secondary"
              disabled={signIn.isPending}
              aria-label={`Sign in as ${person.display_name}`}
              onClick={() => void signInAs(person.email ?? "")}
            >
              Sign in
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
