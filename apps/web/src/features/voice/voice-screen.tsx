import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import {
  cx,
  ErrorBanner,
  IconArrowRight,
  IconChevron,
  IconMic,
  IconStop,
} from "../../components/ui";
import { statusLabel } from "../../lib/labels";
import { useVoice } from "./voice-context";

const SUGGESTIONS = {
  job: ["What’s agreed on this job?"],
  briefing: ["What needs me?", "Tell me about the first one"],
};

const HINT = {
  job: "Say it like you’d tell the office: “They want three more units done by the 10th.”",
  briefing: "Ask “What needs me?”, or say “approve it” once you’ve heard it.",
};

/** The one big button on Home. Nothing listens until the person agrees on the next sheet. */
export function TalkButton() {
  const voice = useVoice();
  return (
    <section aria-label="Talk to Accord" className="space-y-2.5">
      <button
        type="button"
        disabled={voice.connecting}
        onClick={voice.requestStart}
        className="flex min-h-14 w-full items-center justify-center gap-2.5 rounded-2xl bg-accent text-[17px] font-semibold text-white transition active:scale-[0.98] active:bg-accent-strong disabled:opacity-60"
      >
        <IconMic className="size-6" />
        {voice.connecting ? "Connecting…" : "Start talking"}
      </button>
      <p className="px-2 text-center text-[13px] leading-snug text-ink-soft">
        {HINT[voice.mode]}
      </p>
      <ErrorBanner error={voice.startError} />
    </section>
  );
}

/**
 * A conversation with Accord, full screen: what was said, a box to type instead, and one
 * button to finish. Speaking or typing over Accord cuts it off and it answers the new words.
 */
export function VoiceScreen() {
  const voice = useVoice();
  const { state, live, connecting, micActive } = voice;
  const [textInput, setTextInput] = useState("");
  const captionsRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = captionsRef.current;
    // Keep the latest words in view as the reply streams in.
    if (el) el.scrollTop = el.scrollHeight;
  }, [state.turns]);

  const send = (text: string) => {
    if (voice.sendText(text)) setTextInput("");
  };
  const submit = (ev: FormEvent) => {
    ev.preventDefault();
    send(textInput);
  };

  const status = connecting
    ? "Connecting…"
    : live
      ? micActive
        ? "Listening"
        : "Mic is off. Type instead."
      : "Stopped";

  return (
    <div
      role="dialog"
      aria-label="Talking to Accord"
      className="fixed inset-0 z-40 flex animate-sheet-up justify-center bg-canvas"
    >
      <div className="flex w-full max-w-[440px] flex-col">
        <header className="px-5 pt-[max(1.25rem,env(safe-area-inset-top))] pb-3 text-center">
          <p className="text-[17px] font-semibold">
            {voice.mode === "job" && voice.jobId
              ? `Job ${voice.jobId}`
              : "Accord"}
          </p>
          <p
            aria-live="polite"
            className="mt-0.5 inline-flex items-center gap-1.5 text-[13px] text-ink-soft"
          >
            <span
              aria-hidden="true"
              className={cx(
                "size-2 rounded-full",
                live && micActive
                  ? "bg-accent"
                  : connecting
                    ? "animate-pulse bg-amber-500"
                    : "bg-stone-300",
              )}
            />
            {status}
          </p>
        </header>

        <div
          ref={captionsRef}
          aria-live="polite"
          aria-label="Conversation"
          className="flex-1 space-y-3 overflow-y-auto px-4 py-2"
        >
          {state.turns.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center gap-5 px-4 text-center">
              <p className="text-[22px] leading-snug font-semibold">
                {voice.mode === "job"
                  ? "Tell me what changed."
                  : "How can I help?"}
              </p>
              {live && (
                <div className="flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS[voice.mode].map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => send(s)}
                      className="min-h-10 rounded-full bg-white px-4 text-[15px] text-ink ring-1 ring-line ring-inset active:bg-stone-50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            state.turns.map((turn, idx) =>
              turn.role === "assistant" ? (
                <p
                  key={`a-${idx}`}
                  className="mr-10 animate-fade-up rounded-[1.25rem] rounded-bl-md bg-white px-4 py-2.5 text-[16px] leading-snug text-ink shadow-[0_0_0_1px_rgb(0_0_0/0.04)]"
                >
                  {turn.text}
                </p>
              ) : (
                <p
                  key={`u-${idx}`}
                  className="ml-10 animate-fade-up rounded-[1.25rem] rounded-br-md bg-accent px-4 py-2.5 text-[16px] leading-snug text-white"
                >
                  {turn.text}
                </p>
              ),
            )
          )}
        </div>

        <div className="space-y-3 px-4 pt-2 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
          {state.lastError && (
            <p
              role="alert"
              className="rounded-2xl bg-rose-50 p-3 text-[15px] text-rose-900"
            >
              {state.lastError}
            </p>
          )}

          {state.activeChangeId && voice.mode === "job" && (
            <Link
              to={`/changes/${state.activeChangeId}`}
              onClick={voice.stop}
              className="card flex animate-fade-up items-center justify-between gap-3 rounded-2xl px-4 py-3"
            >
              <span>
                <span className="block text-[13px] text-ink-soft">
                  {statusLabel(state.activeState ?? "draft").label}
                  {state.activeRevision
                    ? ` · version ${state.activeRevision}`
                    : ""}
                </span>
                <span className="block text-[16px] font-semibold">
                  Open the change
                </span>
              </span>
              <IconChevron className="size-4 text-stone-300" />
            </Link>
          )}

          {live && (
            <form onSubmit={submit} className="flex items-center gap-2">
              <label htmlFor="voice-text-input" className="sr-only">
                Type to Accord
              </label>
              <input
                id="voice-text-input"
                type="text"
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder="Type a message"
                autoComplete="off"
                className="min-h-11 min-w-0 flex-1 rounded-full bg-white px-4 text-[16px] text-ink ring-1 ring-line ring-inset placeholder:text-stone-400 focus:ring-2 focus:ring-accent/40 focus:outline-none"
              />
              <button
                type="submit"
                aria-label="Send"
                disabled={!textInput.trim()}
                className="flex size-11 shrink-0 items-center justify-center rounded-full bg-accent text-white transition active:scale-95 disabled:bg-stone-300"
              >
                <IconArrowRight className="size-5" />
              </button>
            </form>
          )}

          <div className="flex flex-col items-center gap-1.5 pt-1">
            <span className="relative flex size-16 items-center justify-center">
              {live && micActive && (
                <span
                  aria-hidden="true"
                  className="absolute inset-0 animate-ripple rounded-full bg-accent"
                />
              )}
              <button
                type="button"
                aria-label="Stop"
                onClick={voice.stop}
                className="relative flex size-16 items-center justify-center rounded-full bg-ink text-white transition active:scale-95"
              >
                <IconStop className="size-7" />
              </button>
            </span>
            <span className="text-[13px] text-ink-soft">Tap to finish</span>
          </div>
        </div>
      </div>
    </div>
  );
}
