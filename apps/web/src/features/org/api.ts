import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";
import type { components } from "../../api/schema";

export type Person = components["schemas"]["User"];
export type NewPerson = components["schemas"]["NewPerson"];
export type PersonUpdate = components["schemas"]["PersonUpdate"];
export type NewClient = components["schemas"]["NewClient"];
export type NewJob = components["schemas"]["NewJob"];
export type ClientSummary = components["schemas"]["ClientSummary"];
export type JobRow = components["schemas"]["JobRow"];

/** Everything here is the signed-in person's own organization; the server picks it. */
export function useOrgSummary(enabled = true) {
  return useQuery({
    queryKey: ["org", "summary"],
    enabled,
    queryFn: async () => unwrapEnvelope(await client.GET("/api/v1/org")),
  });
}

export function usePeople() {
  return useQuery({
    queryKey: ["org", "people"],
    queryFn: async () => unwrapEnvelope(await client.GET("/api/v1/org/people")),
  });
}

export function useClients() {
  return useQuery({
    queryKey: ["org", "clients"],
    queryFn: async () =>
      unwrapEnvelope(await client.GET("/api/v1/org/clients")),
  });
}

export function useOrgJobs() {
  return useQuery({
    queryKey: ["org", "jobs"],
    queryFn: async () => unwrapEnvelope(await client.GET("/api/v1/org/jobs")),
  });
}

export function usePriceList() {
  return useQuery({
    queryKey: ["org", "prices"],
    queryFn: async () =>
      unwrapEnvelope(await client.GET("/api/v1/org/price-list")),
  });
}

function useOrgMutation<A, R>(fn: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["org"] });
      void qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useAddPerson() {
  return useOrgMutation(async (body: NewPerson) =>
    unwrapEnvelope(await client.POST("/api/v1/org/people", { body })),
  );
}

export function useUpdatePerson(userId: string) {
  return useOrgMutation(async (body: PersonUpdate) =>
    unwrapEnvelope(
      await client.PATCH("/api/v1/org/people/{user_id}", {
        params: { path: { user_id: userId } },
        body,
      }),
    ),
  );
}

export function useAddClient() {
  return useOrgMutation(async (body: NewClient) =>
    unwrapEnvelope(await client.POST("/api/v1/org/clients", { body })),
  );
}

export function useAddJob() {
  return useOrgMutation(async (body: NewJob) =>
    unwrapEnvelope(await client.POST("/api/v1/org/jobs", { body })),
  );
}

/** One tap: a ready team, a client and a job. Safe to tap again; it adds only what's missing. */
export function useAddSampleTeam() {
  return useOrgMutation(async () =>
    unwrapEnvelope(await client.POST("/api/v1/org/sample-team")),
  );
}

export function useCreateOrganization() {
  return useMutation({
    mutationFn: async (body: components["schemas"]["NewOrganization"]) =>
      unwrapEnvelope(await client.POST("/api/v1/auth/organizations", { body })),
  });
}
