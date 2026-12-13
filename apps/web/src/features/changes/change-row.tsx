import { Link } from "react-router";
import type { components } from "../../api/schema";
import { useChange } from "../worker/api";
import { formatDateTime } from "../../lib/dates";
import { IconChevron, StatusBadge } from "../../components/ui";

type Change = components["schemas"]["Change"];

/** A change as one tappable card: what it is about, where it stands, which job and when. */
export function ChangeRow({ change }: { change: Change }) {
  const detail = useChange(change.change_id).data;
  const latest = detail?.revisions.find(
    (r) => r.revision === change.current_revision,
  );
  const items = latest?.slots.items?.value ?? [];
  const about =
    items.length === 0
      ? "Change"
      : items.length === 1
        ? items[0]?.description
        : `${items[0]?.description} + ${items.length - 1} more`;

  return (
    <Link
      to={`/changes/${change.change_id}`}
      className="flex items-center gap-3 rounded-2xl card p-4 transition active:scale-[0.99]"
    >
      <div className="min-w-0 flex-1 space-y-1">
        <StatusBadge status={change.state} />
        <p
          className="line-clamp-2 font-semibold"
          data-loading={detail ? undefined : ""}
        >
          {detail ? about : "…"}
        </p>
        <p className="text-xs text-ink-soft">
          Job {change.job_id} · version {change.current_revision}
          {change.amends_change_id ? " · amendment" : ""} ·{" "}
          {formatDateTime(change.created_at)}
        </p>
      </div>
      <IconChevron className="size-4 shrink-0 text-ink-soft" />
    </Link>
  );
}
