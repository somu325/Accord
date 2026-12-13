export type VoiceServerEvent =
  | { type: "state"; state: string }
  | {
      type: "transcript";
      role: "user" | "assistant";
      text: string;
      final: boolean;
    }
  | {
      type: "tool_call";
      call_id: string;
      name: string;
      args: Record<string, unknown>;
    }
  | {
      type: "tool_result";
      call_id: string;
      name: string;
      result: Record<string, unknown>;
    }
  | {
      type: "change_updated";
      change_id: string;
      state: string;
      revision: number;
      selected_option_id?: string | null;
    }
  | { type: "interrupted"; reason?: string }
  | {
      type: "latency";
      turn: number;
      first_audio_ms: number | null;
      tool_ms: number | null;
    }
  | { type: "error"; code: string; message: string };

export interface TranscriptTurn {
  role: "user" | "assistant";
  text: string;
}

export interface VoiceSessionUiState {
  status: "idle" | "connecting" | "ready" | "disconnected" | "error";
  turns: TranscriptTurn[];
  activeChangeId: string | null;
  activeState: string | null;
  activeRevision: number | null;
  lastLatencyMs: number | null;
  lastToolMs: number | null;
  interruptCount: number;
  lastError: string | null;
}

export const INITIAL_VOICE_STATE: VoiceSessionUiState = {
  status: "idle",
  turns: [],
  activeChangeId: null,
  activeState: null,
  activeRevision: null,
  lastLatencyMs: null,
  lastToolMs: null,
  interruptCount: 0,
  lastError: null,
};

export function voiceReducer(
  state: VoiceSessionUiState,
  event:
    | VoiceServerEvent
    | { type: "connecting" }
    | { type: "disconnected" }
    | { type: "reset" },
): VoiceSessionUiState {
  switch (event.type) {
    case "reset":
      return INITIAL_VOICE_STATE;
    case "connecting":
      return { ...state, status: "connecting", lastError: null };
    case "disconnected":
      return { ...state, status: "disconnected" };
    case "state":
      return {
        ...state,
        status: event.state === "ready" ? "ready" : state.status,
        lastError: null,
      };
    case "transcript": {
      // Captions are speech: drop markdown emphasis/code marks the model sometimes adds.
      const text = event.text.replace(/\*\*|`/gu, "");
      if (!text) return state;
      const last = state.turns[state.turns.length - 1];
      if (last && last.role === event.role) {
        // Live models stream a reply word by word; keep one bubble per speaker turn.
        const joiner = /^\s/u.test(text) || /\s$/u.test(last.text) ? "" : " ";
        const merged = {
          role: last.role,
          text: `${last.text}${joiner}${text}`,
        };
        return { ...state, turns: [...state.turns.slice(0, -1), merged] };
      }
      const next = [...state.turns, { role: event.role, text }];
      return { ...state, turns: next.slice(-6) };
    }
    case "change_updated":
      return {
        ...state,
        activeChangeId: event.change_id,
        activeState: event.state,
        activeRevision: event.revision,
      };
    case "interrupted":
      return { ...state, interruptCount: state.interruptCount + 1 };
    case "latency":
      return {
        ...state,
        lastLatencyMs: event.first_audio_ms,
        lastToolMs: event.tool_ms,
      };
    case "error":
      return { ...state, status: "error", lastError: event.message };
    case "tool_call":
    case "tool_result":
      return state;
  }
}

/** A decision the person said out loud, waiting on screen for their tap (`propose_decision`). */
export interface DecisionPrompt {
  kind: "sign_off" | "expert_question";
  itemId: string;
  decision: "approve" | "reject" | "accept" | "more_info";
  title: string;
  amount: string | null;
  reason: string | null;
}

const DECISIONS = ["approve", "reject", "accept", "more_info"] as const;

/** Reads a popup out of a tool result; anything malformed is ignored, never guessed. */
export function decisionPromptFrom(
  event: VoiceServerEvent,
): DecisionPrompt | null {
  if (event.type !== "tool_result" || event.name !== "propose_decision") {
    return null;
  }
  if (event.result.status !== "awaiting_tap") return null;
  const data = event.result.data;
  if (typeof data !== "object" || data === null) return null;
  const prompt = (data as Record<string, unknown>).decision_prompt;
  if (typeof prompt !== "object" || prompt === null) return null;
  const p = prompt as Record<string, unknown>;
  const decision = DECISIONS.find((d) => d === p.decision);
  if (
    (p.kind !== "sign_off" && p.kind !== "expert_question") ||
    typeof p.item_id !== "string" ||
    !decision
  ) {
    return null;
  }
  return {
    kind: p.kind,
    itemId: p.item_id,
    decision,
    title: typeof p.title === "string" ? p.title : "",
    amount: typeof p.amount === "string" ? p.amount : null,
    reason: typeof p.reason === "string" ? p.reason : null,
  };
}
