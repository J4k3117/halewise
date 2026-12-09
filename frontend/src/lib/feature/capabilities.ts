// SPDX-License-Identifier: AGPL-3.0-only

/**
 * What this installation can do: enabled modules and the coach's tools, read once from
 * `GET /api/system/capabilities`. Pages that need a disabled module are hidden.
 *
 * @packageDocumentation
 */
import { useQuery } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../api/client";
import type { components, paths } from "../api/gen/core";

/** Capabilities of the installation as the backend reports them. */
export type Capabilities = components["schemas"]["Capabilities"];

/** A requirement: the name of a backend module (`"training"`). */
export type Requirement = string;

const core = createApiClient<paths>();

/** Query key of the capabilities. */
export const CAPABILITIES_KEY = ["system", "capabilities"] as const;

/** Loads the capabilities. */
export async function fetchCapabilities(): Promise<Capabilities> {
  return unwrap(await core.GET("/api/system/capabilities"));
}

/**
 * Checks requirements against the capabilities.
 *
 * Unknown capabilities (still loading, or the request failed) hide nothing: a slow or failing probe must
 * never make the app look empty.
 *
 * @param requires - Module names.
 * @param capabilities - The capabilities, or `undefined` while unknown.
 * @returns Whether every requirement is met.
 */
export function meets(requires: readonly Requirement[] | undefined, capabilities: Capabilities | undefined): boolean {
  if (requires === undefined || requires.length === 0 || capabilities === undefined) {
    return true;
  }
  const modules = new Set(capabilities.modules);
  return requires.every((requirement) => modules.has(requirement));
}

/** The capabilities of the installation (loaded once per page load). */
export function useCapabilities(): Capabilities | undefined {
  const query = useQuery({
    queryKey: CAPABILITIES_KEY,
    queryFn: fetchCapabilities,
    staleTime: Infinity,
    retry: 1,
  });
  return query.data;
}

/**
 * Returns a check for requirements against this installation.
 *
 * @returns `available(requires)`: whether every requirement is met.
 */
export function useAvailability(): (requires: readonly Requirement[] | undefined) => boolean {
  const capabilities = useCapabilities();
  return (requires) => meets(requires, capabilities);
}
