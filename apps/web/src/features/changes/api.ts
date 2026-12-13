import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";

export function useChangeTimeline(changeId: string | null) {
  return useQuery({
    queryKey: ["timeline", changeId],
    enabled: Boolean(changeId),
    queryFn: async () => {
      const res = await client.GET("/api/v1/changes/{change_id}/timeline", {
        params: { path: { change_id: changeId ?? "" } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useResumeChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (changeId: string) => {
      const res = await client.POST("/api/v1/changes/{change_id}/resume", {
        params: { path: { change_id: changeId } },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: (_data, changeId) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      void qc.invalidateQueries({ queryKey: ["change", changeId] });
      void qc.invalidateQueries({ queryKey: ["timeline", changeId] });
      void qc.invalidateQueries({ queryKey: ["ops"] });
    },
  });
}

export function useAmendChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (changeId: string) => {
      const res = await client.POST("/api/v1/changes/{change_id}/amend", {
        params: { path: { change_id: changeId } },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      void qc.invalidateQueries({ queryKey: ["ops"] });
    },
  });
}
