import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";
import type { components } from "../../api/schema";

export type ChangeSlotsInput = components["schemas"]["ChangeSlotsInput"];
export type ChangeState = components["schemas"]["ChangeState"];

export function useJobs() {
  return useQuery({
    queryKey: ["jobs"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/jobs");
      return unwrapEnvelope(res);
    },
  });
}

export function useJob(jobId: string) {
  return useQuery({
    queryKey: ["job", jobId],
    enabled: Boolean(jobId),
    queryFn: async () => {
      const res = await client.GET("/api/v1/jobs/{job_id}", {
        params: { path: { job_id: jobId } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useChanges(filters?: { state?: ChangeState; jobId?: string }) {
  return useQuery({
    queryKey: ["changes", filters?.state ?? "all", filters?.jobId ?? "all"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/changes", {
        params: {
          query: {
            state: filters?.state,
            job_id: filters?.jobId,
          },
        },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useChange(changeId: string | null) {
  return useQuery({
    queryKey: ["change", changeId],
    enabled: Boolean(changeId),
    queryFn: async () => {
      const res = await client.GET("/api/v1/changes/{change_id}", {
        params: { path: { change_id: changeId ?? "" } },
      });
      return unwrapEnvelope(res);
    },
  });
}

export function useCreateChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: { jobId: string; slots: ChangeSlotsInput }) => {
      const res = await client.POST("/api/v1/changes", {
        body: { job_id: params.jobId, slots: params.slots },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: (data) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      qc.setQueryData(["change", data.change.change_id], data);
    },
  });
}

export function useReviseChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      changeId: string;
      baseRevision: number;
      slots: ChangeSlotsInput;
      reason?:
        "initial" | "correction" | "clarification" | "specialist_more_info";
    }) => {
      const res = await client.POST("/api/v1/changes/{change_id}/revisions", {
        params: { path: { change_id: params.changeId } },
        body: {
          base_revision: params.baseRevision,
          slots: params.slots,
          reason: params.reason ?? "correction",
        },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: (data) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      qc.setQueryData(["change", data.change.change_id], data);
    },
  });
}

export function useEvaluateChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      changeId: string;
      revision: number;
      userRequestedReview?: boolean;
    }) => {
      const res = await client.POST("/api/v1/changes/{change_id}/evaluate", {
        params: { path: { change_id: params.changeId } },
        body: {
          revision: params.revision,
          user_requested_review: params.userRequestedReview ?? false,
        },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      void qc.invalidateQueries({ queryKey: ["change", vars.changeId] });
    },
  });
}

export function useSelectOption() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      changeId: string;
      revision: number;
      optionId: string;
      confirmed: boolean;
    }) => {
      const res = await client.POST(
        "/api/v1/changes/{change_id}/select-option",
        {
          params: { path: { change_id: params.changeId } },
          body: {
            revision: params.revision,
            option_id: params.optionId,
            confirmed: params.confirmed,
          },
        },
      );
      return unwrapEnvelope(res);
    },
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      void qc.invalidateQueries({ queryKey: ["change", vars.changeId] });
      void qc.invalidateQueries({ queryKey: ["reviews"] });
    },
  });
}

export function useRequestApprovals() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      changeId: string;
      revision: number;
      optionId: string;
    }) => {
      const res = await client.POST("/api/v1/approvals", {
        body: {
          change_id: params.changeId,
          revision: params.revision,
          option_id: params.optionId,
        },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      void qc.invalidateQueries({ queryKey: ["change", vars.changeId] });
      void qc.invalidateQueries({ queryKey: ["approvals"] });
    },
  });
}

export function useExecuteChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      changeId: string;
      revision: number;
      optionId: string;
    }) => {
      const res = await client.POST("/api/v1/changes/{change_id}/execute", {
        params: { path: { change_id: params.changeId } },
        body: { revision: params.revision, option_id: params.optionId },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: (_data, vars) => {
      void qc.invalidateQueries({ queryKey: ["changes"] });
      void qc.invalidateQueries({ queryKey: ["change", vars.changeId] });
      void qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}
