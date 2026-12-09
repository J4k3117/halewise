// SPDX-License-Identifier: AGPL-3.0-only

import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "../lib/api/client";

/**
 * Creates the TanStack Query client of the app.
 *
 * Client errors (4xx) are not retried; everything else once. Single-user app: no refetch on
 * window focus, the event stream and explicit refetch intervals keep data fresh.
 *
 * @returns A new query client.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (failureCount, error) =>
          !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failureCount < 1,
      },
      mutations: { retry: false },
    },
  });
}
