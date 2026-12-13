import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";
import type { components } from "../../api/schema";

type ApprovalStatus = components["schemas"]["ApprovalStatus"];

export function useApprovals(status?: ApprovalStatus) {
  return useQuery({
    queryKey: ["approvals", status ?? "all"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/approvals", {
        params: { query: { status } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useApproval(approvalId: string | null) {
  return useQuery({
    queryKey: ["approval", approvalId],
    enabled: Boolean(approvalId),
    queryFn: async () => {
      const res = await client.GET("/api/v1/approvals/{approval_id}", {
        params: { path: { approval_id: approvalId ?? "" } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useDecideApproval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      approvalId: string;
      decision: "approve" | "reject" | "clarify";
      optionHash: string;
      comment?: string;
    }) => {
      const res = await client.POST(
        "/api/v1/approvals/{approval_id}/decision",
        {
          params: { path: { approval_id: params.approvalId } },
          body: {
            decision: params.decision,
            option_hash: params.optionHash,
            comment: params.comment || null,
          },
        },
      );
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["approvals"] });
      void qc.invalidateQueries({ queryKey: ["approval"] });
      void qc.invalidateQueries({ queryKey: ["changes"] });
    },
  });
}
