import { useMutation, useQuery } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";

export function useCreateVoiceSession() {
  return useMutation({
    mutationFn: async (params: {
      /** A worker's job; without one the session is a read-only briefing. */
      jobId: string | null;
      consent: boolean;
      languagePref: string;
    }) => {
      const res = await client.POST("/api/v1/voice/sessions", {
        body: {
          job_id: params.jobId,
          consent: params.consent,
          language_pref: params.languagePref,
        },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useConversations() {
  return useQuery({
    queryKey: ["conversations"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/voice/conversations");
      return unwrapEnvelope(res);
    },
  });
}

export function useConversation(sessionId: string) {
  return useQuery({
    queryKey: ["conversation", sessionId],
    enabled: Boolean(sessionId),
    // The transcript is written when the session closes; keep checking until it has.
    refetchInterval: (query) =>
      query.state.data?.status === "open" ? 1500 : false,
    queryFn: async () => {
      const res = await client.GET("/api/v1/voice/conversations/{session_id}", {
        params: { path: { session_id: sessionId } },
      });
      return unwrapEnvelope(res);
    },
  });
}
