import type { ComponentProps, ReactNode } from "react";
import { Link } from "react-router";
import { EnvelopeError } from "../api/client";
import { formatDateTime } from "../lib/dates";
import { initials, statusLabel, type Tone } from "../lib/labels";
import { formatMoney } from "../lib/money";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export function MoneyDisplay({
  amountMinor,
  currency,
  className = "",
}: {
  amountMinor: number;
  currency: string;
  className?: string;
}) {
  return (
    <span className={cx("tabular-nums", className)}>
      {formatMoney(amountMinor, currency)}
    </span>
  );
}

const TONE_PILL: Record<Tone, string> = {
  neutral: "bg-stone-100 text-ink-soft ring-stone-200",
  accent: "bg-accent-soft text-accent-strong ring-teal-200",
  waiting: "bg-amber-50 text-amber-900 ring-amber-200",
  expert: "bg-violet-50 text-violet-900 ring-violet-200",
  blocked: "bg-rose-50 text-rose-900 ring-rose-200",
};

const TONE_DOT: Record<Tone, string> = {
  neutral: "bg-stone-400",
  accent: "bg-accent",
  waiting: "bg-amber-500",
  expert: "bg-violet-500",
  blocked: "bg-rose-500",
};

export function Pill({
  tone = "neutral",
  children,
}: {
  tone?: Tone;
  children: ReactNode;
}) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap",
        TONE_PILL[tone],
      )}
    >
      <span
        aria-hidden="true"
        className={cx("size-1.5 rounded-full", TONE_DOT[tone])}
      />
      {children}
    </span>
  );
}

/** Status in plain words ("With an expert"), coloured by who it is waiting on. */
export function StatusBadge({ status }: { status: string }) {
  const { label, tone } = statusLabel(status);
  return <Pill tone={tone}>{label}</Pill>;
}

export function DateTimeDisplay({
  iso,
  timeZone = "Asia/Kolkata",
}: {
  iso: string | null | undefined;
  timeZone?: string;
}) {
  return (
    <time dateTime={iso ?? undefined} className="text-xs text-ink-soft">
      {formatDateTime(iso, timeZone)}
    </time>
  );
}

export function ErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  const isEnvelope = error instanceof EnvelopeError;
  const message = isEnvelope
    ? error.message
    : error instanceof Error
      ? error.message
      : "Something went wrong.";
  return (
    <div
      role="alert"
      data-code={isEnvelope ? error.code : undefined}
      className="flex gap-3 rounded-2xl bg-rose-50 p-4 text-[15px] text-rose-950"
    >
      <span aria-hidden="true" className="mt-0.5 text-rose-500">
        <IconAlert />
      </span>
      <div className="space-y-1">
        <p className="font-semibold">{message}</p>
        {isEnvelope && error.nextAction && (
          <p className="text-rose-800">{error.nextAction}</p>
        )}
      </div>
    </div>
  );
}

export function Notice({
  tone = "accent",
  title,
  children,
}: {
  tone?: Tone;
  title: string;
  children?: ReactNode;
}) {
  const styles: Record<Tone, string> = {
    neutral: "card text-ink",
    accent: "bg-accent-soft text-accent-strong",
    waiting: "bg-amber-50 text-amber-950",
    expert: "bg-violet-50 text-violet-950",
    blocked: "bg-rose-50 text-rose-950",
  };
  return (
    <div
      role="status"
      className={cx("rounded-2xl p-4 text-[15px]", styles[tone])}
    >
      <p className="font-semibold">{title}</p>
      {children && <div className="mt-1 opacity-90">{children}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  detail,
  children,
}: {
  title: string;
  detail: string;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-2xl card px-6 py-10 text-center">
      <p className="text-[17px] font-semibold text-ink">{title}</p>
      <p className="mx-auto mt-1 max-w-xs text-[15px] leading-snug text-ink-soft">
        {detail}
      </p>
      {children && <div className="mt-5">{children}</div>}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <p
      className="flex items-center gap-2 text-sm text-ink-soft"
      role="status"
      data-loading
    >
      <span className="size-2 animate-pulse rounded-full bg-accent" />
      {label}
    </p>
  );
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "warn";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-accent text-white hover:bg-accent-strong active:bg-accent-strong disabled:bg-stone-300",
  secondary:
    "bg-white text-ink ring-1 ring-inset ring-line hover:bg-stone-50 disabled:text-stone-400",
  ghost: "text-accent-strong hover:bg-accent-soft",
  danger: "bg-white text-rose-600 ring-1 ring-inset ring-line hover:bg-rose-50",
  warn: "bg-white text-ink ring-1 ring-inset ring-line hover:bg-stone-50",
};

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  type = "button",
  ...rest
}: ComponentProps<"button"> & {
  variant?: ButtonVariant;
  size?: "md" | "lg";
}) {
  return (
    <button
      type={type}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-colors active:opacity-80 disabled:cursor-not-allowed",
        size === "lg"
          ? "min-h-[3.25rem] px-6 text-[17px]"
          : "min-h-11 px-4 text-[15px]",
        BUTTON_VARIANTS[variant],
        className,
      )}
      {...rest}
    />
  );
}

export function Avatar({
  name,
  size = "md",
}: {
  name: string;
  size?: "md" | "lg";
}) {
  return (
    <span
      aria-hidden="true"
      className={cx(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-accent-soft font-semibold text-accent-strong",
        size === "lg" ? "size-14 text-lg" : "size-9 text-sm",
      )}
    >
      {initials(name)}
    </span>
  );
}

export function Stat({
  label,
  value,
  tone = "neutral",
  hint,
}: {
  label: string;
  value: ReactNode;
  tone?: Tone;
  hint?: ReactNode;
}) {
  const valueTone: Record<Tone, string> = {
    neutral: "text-ink",
    accent: "text-accent-strong",
    waiting: "text-amber-800",
    expert: "text-violet-800",
    blocked: "text-rose-700",
  };
  return (
    <div className="bg-white p-4">
      <p className="text-[13px] text-ink-soft">{label}</p>
      <p
        className={cx(
          "mt-0.5 text-[28px] leading-tight font-bold tracking-tight tabular-nums",
          valueTone[tone],
        )}
      >
        {value}
      </p>
      {hint && <p className="mt-1 text-xs text-ink-soft">{hint}</p>}
    </div>
  );
}

export function Field({
  label,
  htmlFor,
  hint,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-ink">
        {label}
      </label>
      {children}
      {hint && <p className="text-xs text-ink-soft">{hint}</p>}
    </div>
  );
}

export const inputClass =
  "min-h-12 w-full rounded-xl border border-line bg-white px-3.5 text-[16px] text-ink placeholder:text-stone-400 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20";

export function IconAlert() {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className="size-5">
      <path
        fillRule="evenodd"
        d="M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Zm-8-5a.75.75 0 0 1 .75.75v4.5a.75.75 0 0 1-1.5 0v-4.5A.75.75 0 0 1 10 5Zm0 10a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z"
        clipRule="evenodd"
      />
    </svg>
  );
}

export function IconMic({ className = "size-6" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      className={className}
    >
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7" />
    </svg>
  );
}

export function IconCheck({ className = "size-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d="m4.5 10.5 3.5 3.5 7.5-8" />
    </svg>
  );
}

function StrokeIcon({
  className = "size-6",
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      {children}
    </svg>
  );
}

export function IconUser({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <circle cx="12" cy="8" r="4" />
      <path d="M4.5 20.5a7.5 7.5 0 0 1 15 0" />
    </StrokeIcon>
  );
}

export function IconDashboard({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <rect x="3.5" y="3.5" width="7" height="9" rx="2" />
      <rect x="13.5" y="3.5" width="7" height="5" rx="2" />
      <rect x="3.5" y="15.5" width="7" height="5" rx="2" />
      <rect x="13.5" y="11.5" width="7" height="9" rx="2" />
    </StrokeIcon>
  );
}

export function IconTeam({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20a6.5 6.5 0 0 1 13 0" />
      <path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2a6.5 6.5 0 0 1 3.5 5.8" />
    </StrokeIcon>
  );
}

export function IconPlus({ className = "size-5" }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M12 5v14M5 12h14" />
    </StrokeIcon>
  );
}

export function IconHome({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5H15v-6H9v6H5.5A1.5 1.5 0 0 1 4 19v-8.5Z" />
    </StrokeIcon>
  );
}

export function IconPen({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M4 20h4L19 9a2.1 2.1 0 0 0-4-4L4 16v4Z" />
      <path d="m13.5 6.5 4 4" />
    </StrokeIcon>
  );
}

export function IconQuestion({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M12 21a9 9 0 1 0-8.1-5.1L3 21l5.1-.9A9 9 0 0 0 12 21Z" />
      <path d="M9.6 9.3a2.5 2.5 0 0 1 4.9.7c0 1.7-2.5 2.2-2.5 3.5" />
      <path d="M12 16.5h.01" />
    </StrokeIcon>
  );
}

export function IconWrench({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M14.7 6.3a4 4 0 0 0 5 5L21 13l-2 2-1.3-1.3-6.6 6.6a2.1 2.1 0 0 1-3-3l6.6-6.6L13.4 9.4 15.4 7.4" />
      <path d="M14.7 6.3 17 4a4 4 0 0 0-5.2 5.2" />
    </StrokeIcon>
  );
}

export function IconArrowRight({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </StrokeIcon>
  );
}

export function IconClock({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </StrokeIcon>
  );
}

export function IconKeyboard({ className }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <rect x="2.5" y="6" width="19" height="12" rx="2.5" />
      <path d="M6.5 10h.01M10 10h.01M14 10h.01M17.5 10h.01M8 14h8" />
    </StrokeIcon>
  );
}

export function IconClose({ className = "size-5" }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M6 6l12 12M18 6 6 18" />
    </StrokeIcon>
  );
}

export function IconBack({ className = "size-5" }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M15 5l-7 7 7 7" />
    </StrokeIcon>
  );
}

export function IconChevron({ className = "size-4" }: { className?: string }) {
  return (
    <StrokeIcon className={className}>
      <path d="M9 5l7 7-7 7" />
    </StrokeIcon>
  );
}

export function IconStop({ className = "size-6" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={className}>
      <rect x="7" y="7" width="10" height="10" rx="2.5" fill="currentColor" />
    </svg>
  );
}

/**
 * A mobile screen: back button and title bar, content, and an optional action bar that stays
 * under the thumb. Pushed screens slide in like a native app.
 */
export function Screen({
  title,
  back,
  action,
  footer,
  children,
}: {
  title?: string;
  back?: string;
  action?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      className={cx("flex min-h-full flex-col", back && "animate-screen-in")}
    >
      {(title || back) &&
        (back ? (
          <header className="sticky top-0 z-20 flex min-h-14 items-center gap-1 border-b border-line bg-canvas/90 px-2 backdrop-blur-md">
            <Link
              to={back}
              aria-label="Back"
              className="inline-flex size-11 items-center justify-center rounded-full text-accent-strong hover:bg-black/5"
            >
              <IconBack className="size-6" />
            </Link>
            {title && (
              <h1 className="min-w-0 flex-1 truncate text-[17px] font-semibold">
                {title}
              </h1>
            )}
            {action}
          </header>
        ) : (
          <header className="flex items-end justify-between gap-3 px-5 pt-10 pb-1">
            <h1 className="text-[2rem] leading-tight font-bold tracking-tight">
              {title}
            </h1>
            {action}
          </header>
        ))}
      <div className="flex-1 space-y-5 px-4 pt-4 pb-8">{children}</div>
      {footer && (
        <div className="sticky bottom-0 z-20 border-t border-line bg-canvas/95 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur-md">
          {footer}
        </div>
      )}
    </section>
  );
}

/** A bottom sheet over a dimmed screen: consent, a decision to confirm, a saved conversation. */
export function Sheet({
  labelledBy,
  children,
}: {
  labelledBy: string;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex animate-fade-in items-end justify-center bg-black/30">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className="surface-raised w-full max-w-[440px] animate-sheet-up rounded-t-[1.75rem] px-6 pt-3 pb-[max(1.5rem,env(safe-area-inset-bottom))] text-ink"
      >
        <div
          aria-hidden="true"
          className="mx-auto mb-5 h-1 w-9 rounded-full bg-black/15"
        />
        {children}
      </div>
    </div>
  );
}

/** Segmented control for switching views inside one screen. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { id: T; label: string; badge?: number }[];
  onChange: (id: T) => void;
}) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex gap-0.5 rounded-[10px] bg-black/[0.06] p-0.5"
    >
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="tab"
          aria-selected={value === o.id}
          onClick={() => onChange(o.id)}
          className={cx(
            "min-h-9 flex-1 rounded-[8px] px-2 text-[14px] font-medium transition",
            value === o.id
              ? "bg-white text-ink shadow-[0_1px_3px_rgb(0_0_0/0.12)]"
              : "text-ink hover:bg-white/50",
          )}
        >
          {o.label}
          {o.badge ? (
            <span className="ml-1.5 rounded-full bg-rose-500 px-1.5 text-xs text-white">
              {o.badge}
            </span>
          ) : null}
        </button>
      ))}
    </div>
  );
}
