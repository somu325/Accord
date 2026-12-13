import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";

export function useOpsSummary() {
  return useQuery({
    queryKey: ["ops", "summary"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/ops/summary");
      return unwrapEnvelope(res);
    },
  });
}

export function useOpsExceptions() {
  return useQuery({
    queryKey: ["ops", "exceptions"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/ops/exceptions");
      return unwrapEnvelope(res);
    },
  });
}

/** The ledger rows this person may see: theirs, or the whole business for operations. */
export function useMyLedger() {
  return useQuery({
    queryKey: ["ledger"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/ledger");
      return unwrapEnvelope(res);
    },
  });
}

export function useOpsMetrics() {
  return useQuery({
    queryKey: ["ops", "metrics"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/ops/metrics");
      return unwrapEnvelope(res);
    },
  });
}

export function useDemoSnapshot() {
  return useQuery({
    queryKey: ["ops", "demo-snapshot"],
    queryFn: async () => {
      const res = await client.GET("/api/v1/ops/demo-snapshot");
      return unwrapEnvelope(res);
    },
  });
}

export function useReconcileChange() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (changeId: string) => {
      const res = await client.POST("/api/v1/changes/{change_id}/reconcile", {
        params: { path: { change_id: changeId } },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["ops"] });
      void qc.invalidateQueries({ queryKey: ["ledger"] });
      void qc.invalidateQueries({ queryKey: ["changes"] });
    },
  });
}

export function useSimulateComplete() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (jobId: string) => {
      const res = await client.POST("/api/v1/admin/simulate/complete", {
        body: { job_id: jobId, completed_items: [] },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["ops"] });
      void qc.invalidateQueries({ queryKey: ["ledger"] });
    },
  });
}

export function useSimulateInvoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (params: {
      workOrderId: string;
      amountMinor: number;
      currency?: string;
    }) => {
      const res = await client.POST("/api/v1/admin/simulate/invoice", {
        body: {
          work_order_id: params.workOrderId,
          billing_item_ids: [],
          amount_minor: params.amountMinor,
          currency: params.currency ?? "INR",
        },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["ops"] });
      void qc.invalidateQueries({ queryKey: ["ledger"] });
    },
  });
}

export function useAdminTestReset() {
  const qc = useQueryClient();
  return useMutation({
    /** With starter tasks, each person in the workspace opens the app to something waiting. */
    mutationFn: async ({ demoTasks }: { demoTasks: boolean }) => {
      const res = await client.POST("/api/v1/admin/test-reset", {
        params: { query: { demo_tasks: demoTasks } },
      });
      return unwrapEnvelope(res);
    },
    onSuccess: () => {
      void qc.invalidateQueries();
    },
  });
}
