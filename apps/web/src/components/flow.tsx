import type { ReactNode } from "react";
import { Link } from "react-router";
import { cx, IconCheck, IconChevron } from "./ui";

type Tone = "waiting" | "expert" | "accent" | "blocked" | "neutral";

const TONE_ICON: Record<Tone, string> = {
  waiting: "bg-amber-100 text-amber-800",
  expert: "bg-violet-100 text-violet-800",
  accent: "bg-accent text-white",
  blocked: "bg-rose-100 text-rose-800",
  neutral: "bg-stone-100 text-ink-soft",
};

const TONE_EYEBROW: Record<Tone, string> = {
  waiting: "text-amber-800",
  expert: "text-violet-700",
  accent: "text-accent-strong",
  blocked: "text-rose-700",
  neutral: "text-ink-soft",
};

/** One thing that needs you, as a row: tap it to open the full screen. */
export function TaskRow({
  to,
  tone,
  icon,
  eyebrow,
  title,
  detail,
  trailing,
  label,
  delay = 0,
}: {
  to: string;
  /** Accessible name when the visible text alone does not say what tapping does. */
  label?: string;
  /** Stagger for the entrance animation, in ms. */
  delay?: number;
  tone: Tone;
  icon: ReactNode;
  eyebrow: string;
  title: ReactNode;
  detail?: ReactNode;
  trailing?: ReactNode;
}) {
  return (
    <Link
      to={to}
      aria-label={label}
      style={{ animationDelay: `${delay}ms` }}
      className="card flex animate-fade-up items-center gap-3.5 rounded-2xl px-4 py-3.5 transition-colors active:bg-stone-50"
    >
      <span
        aria-hidden="true"
        className={cx(
          "flex size-10 shrink-0 items-center justify-center rounded-xl",
          TONE_ICON[tone],
        )}
      >
        {icon}
      </span>
      <span className="min-w-0 flex-1">
        <span
          className={cx("block text-[13px] font-medium", TONE_EYEBROW[tone])}
        >
          {eyebrow}
        </span>
        <span className="line-clamp-2 block text-[16px] leading-snug font-semibold text-ink">
          {title}
        </span>
        {detail && (
          <span className="mt-0.5 block truncate text-[14px] text-ink-soft">
            {detail}
          </span>
        )}
      </span>
      {trailing}
      <IconChevron className="size-4 shrink-0 text-stone-300" />
    </Link>
  );
}

/** The "it worked" screen after a decision: what happened, and what happens next. */
export function SuccessPanel({
  title,
  detail,
  next,
  tone = "accent",
  children,
}: {
  title: string;
  detail?: ReactNode;
  next?: ReactNode;
  tone?: "accent" | "blocked" | "waiting";
  children?: ReactNode;
}) {
  const ring = {
    accent: "bg-accent text-white",
    blocked: "bg-rose-600 text-white",
    waiting: "bg-amber-500 text-white",
  }[tone];
  return (
    <div
      role="status"
      className="flex flex-col items-center gap-3 px-2 pt-10 pb-4 text-center"
    >
      <span
        className={cx(
          "flex size-16 animate-pop items-center justify-center rounded-full",
          ring,
        )}
      >
        <IconCheck className="size-8" />
      </span>
      <h2 className="mt-2 text-[22px] font-bold tracking-tight">{title}</h2>
      {detail && (
        <div className="max-w-xs text-[15px] text-ink-soft">{detail}</div>
      )}
      {next && (
        <div className="mt-2 w-full rounded-2xl card p-4 text-left text-[15px]">
          <p className="text-[13px] font-medium text-ink-soft">
            What happens next
          </p>
          <div className="mt-0.5 text-ink">{next}</div>
        </div>
      )}
      {children && <div className="w-full space-y-2 pt-2">{children}</div>}
    </div>
  );
}
