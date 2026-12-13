import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { useCurrentUser } from "../../auth/auth-context";
import { Button, Sheet } from "../../components/ui";
import { useCreateVoiceSession } from "./api";
import {
  BargeInDetector,
  float32ToPcm16,
  Pcm24kPlayer,
  resampleTo16k,
} from "./audio";
import { DecisionSheet } from "./decision-sheet";
import {
  decisionPromptFrom,
  INITIAL_VOICE_STATE,
  voiceReducer,
  type DecisionPrompt,
  type VoiceServerEvent,
  type VoiceSessionUiState,
} from "./protocol";
import { VoiceScreen } from "./voice-screen";

export const LANGUAGES = [
  { code: "en-IN", label: "English" },
  { code: "hi-IN", label: "हिन्दी" },
  { code: "te-IN", label: "తెలుగు" },
] as const;

const LANGUAGE_KEY = "accord.voiceLanguage";

function storedLanguage(): string {
  try {
    const saved = window.localStorage.getItem(LANGUAGE_KEY);
    if (saved && LANGUAGES.some((l) => l.code === saved)) return saved;
  } catch {
    // Private mode or storage disabled: fall back to English.
  }
  return "en-IN";
}

export type VoiceMode = "job" | "briefing";

interface VoiceContextValue {
  state: VoiceSessionUiState;
  mode: VoiceMode;
  /** The job a worker is talking about; null means a read-only briefing. */
  jobId: string | null;
  setJobId: (jobId: string | null) => void;
  language: string;
  setLanguage: (code: string) => void;
  micActive: boolean;
  live: boolean;
  connecting: boolean;
  startError: unknown;
  /** Opens the consent sheet; nothing listens until the person agrees. */
  requestStart: () => void;
  stop: () => void;
  sendText: (text: string) => boolean;
}

const VoiceContext = createContext<VoiceContextValue | null>(null);

export function VoiceProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { user } = useCurrentUser();
  const createSession = useCreateVoiceSession();
  const [state, dispatch] = useReducer(voiceReducer, INITIAL_VOICE_STATE);
  const [language, setLanguageState] = useState(storedLanguage);
  const [jobId, setJobId] = useState<string | null>(null);
  const [askingConsent, setAskingConsent] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [ended, setEnded] = useState<{
    sessionId: string;
    changeId: string | null;
  } | null>(null);
  const [decision, setDecision] = useState<DecisionPrompt | null>(null);
  const spokeRef = useRef(false);
  const lastChangeRef = useRef<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const playerRef = useRef<Pcm24kPlayer | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const captureCtxRef = useRef<AudioContext | null>(null);

  const isWorker = Boolean(user?.roles.includes("worker"));
  const canReadChanges = Boolean(
    user && !(user.roles.length === 1 && user.roles[0] === "customer"),
  );
  const mode: VoiceMode = isWorker && jobId ? "job" : "briefing";

  const setLanguage = useCallback((code: string) => {
    setLanguageState(code);
    try {
      window.localStorage.setItem(LANGUAGE_KEY, code);
    } catch {
      // Not persisted; the choice still applies to this visit.
    }
  }, []);

  const stop = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "stop" }));
      wsRef.current.close();
    }
    wsRef.current = null;
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
    if (captureCtxRef.current) {
      void captureCtxRef.current.close();
      captureCtxRef.current = null;
    }
    playerRef.current?.close();
    playerRef.current = null;
    setMicActive(false);
    dispatch({ type: "disconnected" });
  }, []);

  // Leaving the app (or switching person) always ends the session and releases the mic.
  useEffect(() => stop, [stop]);

  const startMicCapture = async (ws: WebSocket) => {
    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof AudioContext === "undefined"
    ) {
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      mediaStreamRef.current = stream;
      const ctx = new AudioContext();
      captureCtxRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(2048, 1, 1);
      const bargeIn = new BargeInDetector();
      processor.onaudioprocess = (ev) => {
        if (ws.readyState !== WebSocket.OPEN) return;
        const input = ev.inputBuffer.getChannelData(0);
        // Talking over Accord silences it at once; the model drops the rest of its answer.
        if (bargeIn.hear(input, playerRef.current?.isPlaying() ?? false)) {
          playerRef.current?.flush();
        }
        ws.send(float32ToPcm16(resampleTo16k(input, ctx.sampleRate)).buffer);
      };
      source.connect(processor);
      processor.connect(ctx.destination);
      setMicActive(true);
    } catch {
      // Mic denied or unavailable (e.g. headless CI): typing still drives the same session.
      setMicActive(false);
    }
  };

  const startSession = async () => {
    setAskingConsent(false);
    setEnded(null);
    spokeRef.current = false;
    lastChangeRef.current = null;
    dispatch({ type: "reset" });
    dispatch({ type: "connecting" });
    try {
      const session = await createSession.mutateAsync({
        jobId: mode === "job" ? jobId : null,
        consent: true,
        languagePref: language,
      });
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(
        `${proto}//${window.location.host}${session.ws_url}`,
      );
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;
      playerRef.current = new Pcm24kPlayer();

      ws.onopen = () => {
        void startMicCapture(ws);
      };
      ws.onmessage = (event) => {
        if (event.data instanceof ArrayBuffer) {
          playerRef.current?.enqueue(event.data);
          return;
        }
        if (typeof event.data !== "string") return;
        const parsed = JSON.parse(event.data) as VoiceServerEvent;
        if (parsed.type === "interrupted") playerRef.current?.flush();
        if (parsed.type === "transcript") spokeRef.current = true;
        const prompt = decisionPromptFrom(parsed);
        if (prompt) setDecision(prompt);
        if (parsed.type === "change_updated") {
          lastChangeRef.current = parsed.change_id;
          void queryClient.invalidateQueries({ queryKey: ["changes"] });
          void queryClient.invalidateQueries({
            queryKey: ["change", parsed.change_id],
          });
          void queryClient.invalidateQueries({ queryKey: ["reviews"] });
        }
        dispatch(parsed);
      };
      ws.onclose = () => {
        // After a real conversation, say what was kept and where to find it.
        if (spokeRef.current) {
          setEnded({
            sessionId: session.session_id,
            changeId: lastChangeRef.current,
          });
        }
        setMicActive(false);
        dispatch({ type: "disconnected" });
        void queryClient.invalidateQueries({ queryKey: ["changes"] });
        void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      };
      ws.onerror = () => {
        dispatch({
          type: "error",
          code: "WS_ERROR",
          message:
            "The voice connection dropped. Anything agreed is saved. Tap the mic to carry on.",
        });
      };
    } catch {
      dispatch({ type: "disconnected" });
    }
  };

  const sendText = (text: string): boolean => {
    const trimmed = text.trim();
    if (!trimmed || wsRef.current?.readyState !== WebSocket.OPEN) return false;
    // A new line always wins: stop whatever Accord was still saying.
    playerRef.current?.flush();
    wsRef.current.send(JSON.stringify({ type: "text", text: trimmed }));
    return true;
  };

  const live = state.status === "ready";
  const connecting = state.status === "connecting";

  const value: VoiceContextValue = {
    state,
    mode,
    jobId,
    setJobId,
    language,
    setLanguage,
    micActive,
    live,
    connecting,
    startError: createSession.error,
    requestStart: () => setAskingConsent(true),
    stop,
    sendText,
  };

  return (
    <VoiceContext.Provider value={value}>
      {children}
      {(connecting || live || state.status === "error") && <VoiceScreen />}
      {ended && (
        <EndSheet
          sessionId={ended.sessionId}
          changeId={canReadChanges ? ended.changeId : null}
          onClose={() => setEnded(null)}
        />
      )}
      {decision && (
        <DecisionSheet
          key={`${decision.itemId}-${decision.decision}`}
          prompt={decision}
          onClose={() => setDecision(null)}
          // Let Accord carry on: it reads out what is still waiting.
          onDecided={() => void sendText("Done. What's next?")}
        />
      )}
      {askingConsent && (
        <ConsentSheet
          mode={mode}
          jobId={jobId}
          onAccept={() => void startSession()}
          onCancel={() => setAskingConsent(false)}
        />
      )}
    </VoiceContext.Provider>
  );
}

export function useVoice(): VoiceContextValue {
  const ctx = useContext(VoiceContext);
  if (!ctx) throw new Error("useVoice must be used within VoiceProvider");
  return ctx;
}

function ConsentSheet({
  mode,
  jobId,
  onAccept,
  onCancel,
}: {
  mode: VoiceMode;
  jobId: string | null;
  onAccept: () => void;
  onCancel: () => void;
}) {
  const acceptRef = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    acceptRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  const points = useMemo(
    () => [
      mode === "job" && jobId
        ? `Accord listens only until you tap Stop, and only about job ${jobId}.`
        : "Accord listens only until you tap Stop. It tells you what's waiting and changes nothing on its own.",
      "The recording isn't kept. A written transcript is saved for you.",
      "Say “approve it” and Accord shows you the decision first. Nothing counts until you tap yes.",
    ],
    [mode, jobId],
  );

  return (
    <Sheet labelledBy="consent-title">
      <h2 id="consent-title" className="text-[22px] font-bold">
        Before Accord listens
      </h2>
      <ul className="mt-4 space-y-3 text-[15px] leading-snug text-ink-soft">
        {points.map((p) => (
          <li key={p} className="flex gap-3">
            <span
              aria-hidden="true"
              className="mt-2 size-1.5 shrink-0 rounded-full bg-ink-soft"
            />
            {p}
          </li>
        ))}
      </ul>
      <div className="mt-6 flex flex-col gap-2">
        <Button ref={acceptRef} size="lg" onClick={onAccept}>
          I agree, start listening
        </Button>
        <Button variant="ghost" size="lg" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </Sheet>
  );
}

function EndSheet({
  sessionId,
  changeId,
  onClose,
}: {
  sessionId: string;
  changeId: string | null;
  onClose: () => void;
}) {
  const linkClass =
    "flex min-h-[3.25rem] w-full items-center justify-center rounded-xl text-[17px] font-semibold";
  return (
    <Sheet labelledBy="ended-title">
      <h2 id="ended-title" className="text-[22px] font-bold">
        Conversation saved
      </h2>
      <p className="mt-1 text-[15px] text-ink-soft">
        You can read it any time in Dashboard. The recording itself is not kept.
      </p>
      <div className="mt-5 space-y-2">
        {changeId && (
          <Link
            to={`/changes/${changeId}`}
            onClick={onClose}
            className={`${linkClass} bg-accent text-white`}
          >
            Open the change
          </Link>
        )}
        <Link
          to={`/conversations/${sessionId}`}
          onClick={onClose}
          className={`${linkClass} ${changeId ? "text-accent-strong" : "bg-accent text-white"}`}
        >
          Read the transcript
        </Link>
        <button
          type="button"
          onClick={onClose}
          className={`${linkClass} text-ink-soft`}
        >
          Done
        </button>
      </div>
    </Sheet>
  );
}
