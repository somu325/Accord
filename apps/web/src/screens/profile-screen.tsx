import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import {
  Avatar,
  cx,
  IconChevron,
  MoneyDisplay,
  Screen,
} from "../components/ui";
import { roleName, topicLabel } from "../lib/labels";
import { LANGUAGES, useVoice } from "../features/voice/voice-context";

/** Who you are (as your account says), the voice language, and switching or signing out. */
export function ProfileScreen() {
  const { user, logout } = useCurrentUser();
  const voice = useVoice();
  const navigate = useNavigate();
  if (!user) return null;

  const isOps = user.roles.includes("ops") || user.roles.includes("admin");

  const leave = () => {
    voice.stop();
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <Screen title="Profile">
      <section className="card flex items-center gap-4 rounded-2xl p-4">
        <Avatar name={user.display_name} size="lg" />
        <div className="min-w-0">
          <p className="truncate text-[20px] font-bold tracking-tight">
            {user.display_name}
          </p>
          <p className="text-[15px] text-ink-soft">{roleName(user)}</p>
          {user.email && (
            <p className="truncate text-[15px] text-ink-soft">{user.email}</p>
          )}
        </div>
      </section>

      {(user.approval_limit || user.specialist_domains.length > 0) && (
        <Group title="What you can decide">
          {user.approval_limit && (
            <Row>
              <span>Sign off up to</span>
              <MoneyDisplay
                amountMinor={user.approval_limit.amount_minor}
                currency={user.approval_limit.currency}
                className="font-semibold"
              />
            </Row>
          )}
          {user.specialist_domains.length > 0 && (
            <Row>
              <span>Expert in</span>
              <span className="text-right text-ink-soft">
                {user.specialist_domains.map(topicLabel).join(", ")}
              </span>
            </Row>
          )}
        </Group>
      )}

      <Group title="Accord speaks" bare>
        <div
          role="radiogroup"
          aria-label="Accord speaks and listens in"
          className="flex gap-0.5 rounded-[10px] bg-black/[0.06] p-0.5"
        >
          {LANGUAGES.map((l) => (
            <button
              key={l.code}
              type="button"
              role="radio"
              aria-checked={voice.language === l.code}
              disabled={voice.live}
              onClick={() => voice.setLanguage(l.code)}
              className={cx(
                "min-h-9 flex-1 rounded-[8px] text-[15px] font-medium transition disabled:opacity-60",
                voice.language === l.code
                  ? "bg-white text-ink shadow-[0_1px_3px_rgb(0_0_0/0.12)]"
                  : "text-ink",
              )}
            >
              {l.label}
            </button>
          ))}
        </div>
      </Group>

      <div className="divide-y divide-line overflow-hidden rounded-2xl card">
        <RowLink to="/dashboard?view=conversations">My conversations</RowLink>
        {isOps && <RowLink to="/team">Team, clients and jobs</RowLink>}
        {isOps && <RowLink to="/systems">Live business systems</RowLink>}
        <button
          type="button"
          onClick={leave}
          className="flex min-h-[3.25rem] w-full items-center justify-between px-4 text-left text-[16px]"
        >
          Switch account
          <IconChevron className="size-4 text-stone-300" />
        </button>
      </div>

      <div className="overflow-hidden rounded-2xl card">
        <button
          type="button"
          onClick={leave}
          className="flex min-h-[3.25rem] w-full items-center justify-center text-[16px] font-medium text-rose-600"
        >
          Sign out
        </button>
      </div>
    </Screen>
  );
}

function Group({
  title,
  bare = false,
  children,
}: {
  title: string;
  /** Children bring their own surface instead of sitting in a card. */
  bare?: boolean;
  children: ReactNode;
}) {
  return (
    <section className="space-y-2">
      <h2 className="px-1 text-[13px] font-medium text-ink-soft">{title}</h2>
      {bare ? (
        children
      ) : (
        <div className="divide-y divide-line overflow-hidden rounded-2xl card">
          {children}
        </div>
      )}
    </section>
  );
}

function Row({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-[3.25rem] items-center justify-between gap-4 px-4 text-[16px]">
      {children}
    </div>
  );
}

function RowLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="flex min-h-[3.25rem] items-center justify-between px-4 text-[16px]"
    >
      {children}
      <IconChevron className="size-4 text-stone-300" />
    </Link>
  );
}
