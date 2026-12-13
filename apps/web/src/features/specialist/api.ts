import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";
import type { components } from "../../api/schema";

type SpecialistStatus = components["schemas"]["SpecialistStatus"];

export function useReviews(status: SpecialistStatus = "open") {
  return useQuery({
    queryKey: ["reviews", status],
    queryFn: async () => {
      const res = await client.GET("/api/v1/reviews", {
        params: { query: { status } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useReview(caseId: string | null) {
  return useQuery({
    queryKey: ["review", caseId],
    enabled: Boolean(caseId),
    queryFn: async () => {
      const res = await client.GET("/api/v1/reviews/{case_id}", {
        params: { path: { case_id: caseId ?? "" } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useDecideReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      caseId: string;
      status: "accepted" | "rejected" | "more_info";
      recommendation: string;
      conditions: string[];
      evidenceRefs: string[];
    }) => {
      const res = await client.POST("/api/v1/reviews/{case_id}/decision", {
        params: { path: { case_id: params.caseId } },
        body: {
          status: params.status,
          recommendation: params.recommendation,
          conditions: params.conditions,
          evidence_refs: params.evidenceRefs,
        },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: ["review"] });
      void qc.invalidateQueries({ queryKey: ["changes"] });
    },
  });
}
