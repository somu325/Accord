import type { components } from "../api/schema";

type ChangeState = components["schemas"]["ChangeState"];
type Role = components["schemas"]["Role"];
type OptionKind = components["schemas"]["OptionKind"];
type Verdict = components["schemas"]["ClassificationVerdict"];

export type Tone = "neutral" | "accent" | "waiting" | "expert" | "blocked";

/** How every status reads to a person: a plain label plus who it is waiting on. */
const STATUS: Record<string, { label: string; tone: Tone }> = {
  draft: { label: "Draft", tone: "neutral" },
  clarification: { label: "Needs details", tone: "waiting" },
  evaluated: { label: "Checked", tone: "neutral" },
  specialist_review: { label: "With an expert", tone: "expert" },
  awaiting_authorization: { label: "Awaiting sign-off", tone: "waiting" },
  authorized: { label: "Approved", tone: "accent" },
  executing: { label: "Posting", tone: "neutral" },
  posted: { label: "Posted", tone: "accent" },
  completed: { label: "Work done", tone: "accent" },
  invoiced: { label: "Invoiced", tone: "accent" },
  reconciled: { label: "Settled", tone: "accent" },
  partially_failed: { label: "Partly posted", tone: "blocked" },
  failed: { label: "Not posted", tone: "blocked" },
  expired: { label: "Expired", tone: "neutral" },
  rejected: { label: "Declined", tone: "blocked" },
  cancelled: { label: "Cancelled", tone: "neutral" },
  open: { label: "Open", tone: "expert" },
  pending: { label: "Pending", tone: "waiting" },
  approved: { label: "Approved", tone: "accent" },
  accepted: { label: "Accepted", tone: "accent" },
  more_info: { label: "More info asked", tone: "waiting" },
  clarification_requested: { label: "Question asked", tone: "waiting" },
  invalidated: { label: "Superseded", tone: "neutral" },
  matched: { label: "Matched", tone: "accent" },
  discrepancy: { label: "Mismatch", tone: "blocked" },
  feasible: { label: "Feasible", tone: "accent" },
  infeasible: { label: "Not feasible", tone: "blocked" },
  unknown: { label: "Unknown", tone: "waiting" },
  scheduled: { label: "Scheduled", tone: "neutral" },
  in_progress: { label: "In progress", tone: "neutral" },
  idle: { label: "Off", tone: "neutral" },
  connecting: { label: "Connecting", tone: "waiting" },
  ready: { label: "Listening", tone: "accent" },
  disconnected: { label: "Ended", tone: "neutral" },
  closed: { label: "Ended", tone: "neutral" },
  error: { label: "Problem", tone: "blocked" },
};

export function statusLabel(status: string): { label: string; tone: Tone } {
  return (
    STATUS[status] ?? {
      label: status.replace(/_/g, " "),
      tone: "neutral",
    }
  );
}

/** Each role in plain words, and what it does in one line. */
export const ROLE_COPY: Record<Role, { title: string; blurb: string }> = {
  worker: {
    title: "Technician",
    blurb: "Says what changed on site. Accord does the paperwork.",
  },
  specialist: {
    title: "Expert",
    blurb: "Answers the technical questions before anyone commits.",
  },
  customer: {
    title: "Client",
    blurb: "Signs off changes to your own agreement.",
  },
  approver: {
    title: "Approver",
    blurb: "Signs off spend within your limit.",
  },
  ops: {
    title: "Supervisor",
    blurb:
      "Books jobs and keeps every change moving, from conversation to cash.",
  },
  admin: {
    title: "Administrator",
    blurb: "Sets up the organization: people, clients and jobs.",
  },
};

/** Review topics in plain words. */
const TOPIC_LABELS: Record<string, string> = {
  "hvac.refrigerant": "Refrigerant swaps",
  "electrical.panel": "Electrical panels",
};

export function topicLabel(topic: string): string {
  return TOPIC_LABELS[topic] ?? topic;
}

/** "Approver & Expert": the roles on the person's account, as one label. */
export function roleName(user: { roles: Role[] }): string {
  return user.roles.map((r) => ROLE_COPY[r].title).join(" & ");
}

export const OPTION_COPY: Record<OptionKind, { title: string; blurb: string }> =
  {
    status_quo: {
      title: "Keep as agreed",
      blurb: "Change nothing. The original commitment stands.",
    },
    standard: {
      title: "Standard",
      blurb: "Do the extra work on the normal lead time.",
    },
    expedited: {
      title: "Expedited",
      blurb: "Meet the requested date with a rush surcharge.",
    },
    substitution: {
      title: "Substitute",
      blurb: "Use an approved replacement instead.",
    },
    alternative: {
      title: "Alternative",
      blurb: "A different way to meet the request.",
    },
  };

export const VERDICT_COPY: Record<
  Verdict,
  { title: string; detail: string; tone: Tone }
> = {
  included: {
    title: "Already included",
    detail: "Covered by the agreement, so the customer is not charged.",
    tone: "accent",
  },
  billable: {
    title: "Billable extra work",
    detail: "Outside the agreement, so it needs a price and a sign-off.",
    tone: "waiting",
  },
  uncertain: {
    title: "Needs a closer look",
    detail: "The agreement doesn't settle it. An expert decides.",
    tone: "expert",
  },
  prohibited: {
    title: "Not allowed",
    detail: "The agreement forbids this. It can't be posted.",
    tone: "blocked",
  },
};

export const CHANGE_TYPE_COPY: Record<string, string> = {
  addition: "Add work",
  reduction: "Remove work",
  substitution: "Swap a part",
  schedule: "Move the date",
};

/** States after which the change can no longer be corrected, only amended. */
export const LOCKED_STATES: ChangeState[] = [
  "executing",
  "posted",
  "completed",
  "invoiced",
  "reconciled",
  "rejected",
  "cancelled",
  "partially_failed",
  "failed",
];

export function initials(name: string): string {
  return name
    .split(/\s+/u)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

/** Review questions arrive as "reason one.; reason two." — split them into readable lines. */
export function splitReasons(text: string): string[] {
  return text
    .split(";")
    .map((part) => part.trim().replace(/\.$/, ""))
    .filter((part) => part.length > 0);
}

/** The one thing that should happen next on a change, and whether the technician does it. */
export function nextStepFor(
  state: ChangeState,
  hasSelectedOption: boolean,
): { label: string; yours: boolean } {
  switch (state) {
    case "draft":
    case "clarification":
      return { label: "Check it against the agreement", yours: true };
    case "evaluated":
      return hasSelectedOption
        ? { label: "Send it for sign-off", yours: true }
        : { label: "Pick a way forward", yours: true };
    case "specialist_review":
      return { label: "The expert's decision", yours: false };
    case "awaiting_authorization":
      return { label: "Client and approver sign-off", yours: false };
    case "authorized":
      return { label: "Post it to the systems", yours: true };
    case "executing":
      return { label: "Posting to the systems", yours: false };
    case "posted":
    case "completed":
    case "invoiced":
    case "reconciled":
      return { label: "Done. Posted and verified", yours: false };
    case "partially_failed":
    case "failed":
      return { label: "Operations to resume posting", yours: false };
    case "expired":
      return { label: "Correct it to restart sign-off", yours: true };
    case "rejected":
      return { label: "Nothing. It was declined", yours: false };
    case "cancelled":
      return { label: "Nothing. It was cancelled", yours: false };
  }
}
