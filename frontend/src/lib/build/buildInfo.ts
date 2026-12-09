// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Which build is running: branch, commit and build time of the image, read from `GET /api/system/health`.
 *
 * @packageDocumentation
 */
import { useQuery } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../api/client";
import type { components, paths } from "../api/gen/core";

/** Build information as the backend reports it (every field empty for a local run). */
export type BuildInfo = components["schemas"]["BuildInfo"];

const core = createApiClient<paths>();

/** Query key of the build information. */
export const BUILD_KEY = ["system", "build"] as const;

/** Loads the build information from the health check. */
export async function fetchBuildInfo(): Promise<BuildInfo> {
  const health = unwrap(await core.GET("/api/system/health"));
  return health.build ?? {};
}

/**
 * Shortens a commit SHA like `git log --oneline`.
 *
 * @param commit - Full SHA.
 * @returns The first seven characters.
 */
export function shortCommit(commit: string): string {
  return commit.slice(0, 7);
}

/**
 * Formats branch and commit as one label, e.g. `dev · fcc2af7`.
 *
 * @param build - The build information.
 * @returns The label, or `null` without build information (a local run).
 */
export function formatBuild(build: BuildInfo): string | null {
  const parts = [build.branch, build.commit ? shortCommit(build.commit) : null].filter(
    (part): part is string => typeof part === "string" && part !== "",
  );
  return parts.length === 0 ? null : parts.join(" · ");
}

/**
 * Parses the build time.
 *
 * @param build - The build information.
 * @returns The build time, or `null` if unknown or malformed.
 */
export function builtAt(build: BuildInfo): Date | null {
  if (!build.builtAt) {
    return null;
  }
  const date = new Date(build.builtAt);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** The build information of the running backend (loaded once per page load, like the JavaScript itself). */
export function useBuildInfo(): BuildInfo | undefined {
  const query = useQuery({ queryKey: BUILD_KEY, queryFn: fetchBuildInfo, staleTime: Infinity, retry: 1 });
  return query.data;
}
