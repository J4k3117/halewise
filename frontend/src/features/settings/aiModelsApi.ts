// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { components, paths } from "../../lib/api/gen/llm";

/** A stored model endpoint (its API key is never sent back, only `hasApiKey`). */
export type Endpoint = components["schemas"]["Endpoint"];
/** A new endpoint. */
export type EndpointIn = components["schemas"]["EndpointIn"];
/** Changes to an endpoint (`apiKey: ""` removes the key, omitted fields stay). */
export type EndpointPatch = components["schemas"]["EndpointPatch"];
/** Kind of an endpoint. */
export type EndpointKind = components["schemas"]["EndpointKind"];
/** What a model is used for. */
export type Role = components["schemas"]["Role"];
/** Which endpoint serves a role. */
export type RoleBinding = components["schemas"]["RoleBinding"];
/** Whether a role has a usable model. */
export type ModelStatus = components["schemas"]["ModelStatus"];
/** Result of "Test connection". */
export type ConnectionTest = components["schemas"]["ConnectionTest"];

/** All roles, in display order. */
export const ROLES: readonly Role[] = ["coach", "fast", "transcribe"];

/** Endpoint kinds that can serve a role (mirrors `role_kinds` in the backend). */
export function kindsFor(role: Role): readonly EndpointKind[] {
  return role === "transcribe" ? ["whisper", "fake"] : ["openai_compatible", "fake"];
}

const llm = createApiClient<paths>();

/** Query keys of the AI model settings. */
export const LLM_KEY = ["llm"] as const;
const ENDPOINTS_KEY = [...LLM_KEY, "endpoints"] as const;
const ROLES_KEY = [...LLM_KEY, "roles"] as const;
const STATUS_KEY = [...LLM_KEY, "status"] as const;

/** The stored endpoints, oldest first. */
export function useEndpoints() {
  return useQuery({
    queryKey: ENDPOINTS_KEY,
    queryFn: async () => unwrap(await llm.GET("/api/llm/endpoints")),
  });
}

/** Which endpoint serves each role. */
export function useRoleBindings() {
  return useQuery({
    queryKey: ROLES_KEY,
    queryFn: async () => unwrap(await llm.GET("/api/llm/roles")),
  });
}

/** Status of every role (one request each). */
export function useRoleStatuses() {
  return useQueries({
    queries: ROLES.map((role) => ({
      queryKey: [...STATUS_KEY, role],
      queryFn: async () => unwrap(await llm.GET("/api/llm/status/{role}", { params: { path: { role } } })),
    })),
  });
}

function useInvalidateLlm() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: LLM_KEY });
}

/** Adds an endpoint. */
export function useCreateEndpoint() {
  const invalidate = useInvalidateLlm();
  return useMutation({
    mutationFn: async (body: EndpointIn) => unwrap(await llm.POST("/api/llm/endpoints", { body })),
    onSuccess: invalidate,
  });
}

/** Changes an endpoint. */
export function useUpdateEndpoint() {
  const invalidate = useInvalidateLlm();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: EndpointPatch }) =>
      unwrap(await llm.PATCH("/api/llm/endpoints/{endpoint_id}", { params: { path: { endpoint_id: id } }, body })),
    onSuccess: invalidate,
  });
}

/** Deletes an endpoint; roles using it fall back to the default. */
export function useDeleteEndpoint() {
  const invalidate = useInvalidateLlm();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(await llm.DELETE("/api/llm/endpoints/{endpoint_id}", { params: { path: { endpoint_id: id } } }));
    },
    onSuccess: invalidate,
  });
}

/** Sends a tiny request to an endpoint; the result says whether it answered. */
export function useTestEndpoint() {
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await llm.POST("/api/llm/endpoints/{endpoint_id}/test", { params: { path: { endpoint_id: id } } })),
  });
}

/** Binds a role to an endpoint (`null`: back to the default). */
export function useSetRole() {
  const invalidate = useInvalidateLlm();
  return useMutation({
    mutationFn: async ({ role, endpointId }: { role: Role; endpointId: string | null }) =>
      unwrap(await llm.PUT("/api/llm/roles/{role}", { params: { path: { role } }, body: { endpointId } })),
    onSuccess: invalidate,
  });
}
