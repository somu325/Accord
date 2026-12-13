import { Link, useParams } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import { LogoMark } from "../components/brand";
import {
  ErrorBanner,
  IconChevron,
  Loading,
  Screen,
  StatusBadge,
} from "../components/ui";
import { formatDateTime } from "../lib/dates";
import { LANGUAGES } from "../features/voice/voice-context";
import { useConversation } from "../features/voice/api";

const TIME = new Intl.DateTimeFormat("en-IN", {
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

/** One conversation with Accord, as a transcript, with the changes it touched. */
export function ConversationScreen() {
  const { sessionId = "" } = useParams();
  const { user } = useCurrentUser();
  const query = useConversation(sessionId);
  const convo = query.data;
  const canOpenChanges = !(
    user?.roles.includes("customer") && user.roles.length === 1
  );
  const language =
    LANGUAGES.find((l) => l.code === convo?.language_pref)?.label ??
    convo?.language_pref;

  return (
    <Screen
      back="/dashboard?view=conversations"
      title={
        convo
          ? convo.job_id
            ? `Job ${convo.job_id}`
            : "Briefing"
          : "Transcript"
      }
    >
      <ErrorBanner error={query.error} />
      {query.isPending && <Loading label="Loading the transcript…" />}
      {convo && (
        <>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-soft">
            <span>{formatDateTime(convo.started_at)}</span>
            <span>{convo.user_name}</span>
            {language && <span>{language}</span>}
            <StatusBadge status={convo.status} />
          </div>

          {convo.change_ids.length > 0 && (
            <ul className="space-y-2">
              {convo.change_ids.map((id) =>
                canOpenChanges ? (
                  <li key={id}>
                    <Link
                      to={`/changes/${id}`}
                      className="flex items-center justify-between gap-3 rounded-2xl bg-accent-soft px-4 py-3 text-sm text-accent-strong"
                    >
                      <span>
                        Opened change{" "}
                        <span className="font-mono font-semibold">{id}</span>
                      </span>
                      <IconChevron />
                    </Link>
                  </li>
                ) : (
                  <li
                    key={id}
                    className="rounded-2xl bg-accent-soft px-4 py-3 font-mono text-sm text-accent-strong"
                  >
                    {id}
                  </li>
                ),
              )}
            </ul>
          )}

          {convo.turns.length === 0 ? (
            <p className="py-10 text-center text-sm text-ink-soft">
              Nothing was said in this session.
            </p>
          ) : (
            <ol aria-label="Transcript" className="space-y-3">
              {convo.turns.map((turn, idx) =>
                turn.role === "assistant" ? (
                  <li key={idx} className="flex items-end gap-2">
                    <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-accent">
                      <LogoMark className="size-4 text-white" />
                    </span>
                    <div className="max-w-[82%] space-y-0.5">
                      <p className="rounded-[1.25rem] rounded-bl-md card px-4 py-2.5 text-[15px]">
                        {turn.text}
                      </p>
                      <p className="pl-2 text-[10px] text-ink-soft">
                        Accord · {TIME.format(new Date(turn.at))}
                      </p>
                    </div>
                  </li>
                ) : (
                  <li key={idx} className="flex justify-end">
                    <div className="max-w-[82%] space-y-0.5 text-right">
                      <p className="rounded-[1.25rem] rounded-br-md bg-accent px-4 py-2.5 text-left text-[15px] text-white">
                        {turn.text}
                      </p>
                      <p className="pr-2 text-[10px] text-ink-soft">
                        {convo.user_name} · {TIME.format(new Date(turn.at))}
                      </p>
                    </div>
                  </li>
                ),
              )}
            </ol>
          )}
        </>
      )}
    </Screen>
  );
}
