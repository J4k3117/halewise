// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { components, paths } from "../../lib/api/gen/integrations";

/** State of the Withings connection. */
export type WithingsStatus = components["schemas"]["WithingsStatus"];
/** Result of fetching the Withings measurements. */
export type WithingsSync = components["schemas"]["WithingsSync"];

const integrations = createApiClient<paths>();

/** Query keys of the connections. */
export const WITHINGS_KEY = ["integrations", "withings"] as const;

/** State of the Withings connection. */
export function useWithingsStatus(enabled = true) {
  return useQuery({
    queryKey: WITHINGS_KEY,
    queryFn: async () => unwrap(await integrations.GET("/api/integrations/withings")),
    enabled,
  });
}

/** Starts the Withings login: the browser leaves for withings.com and comes back to the settings. */
export function useConnectWithings() {
  return useMutation({
    mutationFn: async () => unwrap(await integrations.POST("/api/integrations/withings/connect")),
    onSuccess: ({ url }) => {
      window.location.assign(url);
    },
  });
}

/** Fetches new measurements now; refreshes the weights and the status. */
export function useSyncWithings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await integrations.POST("/api/integrations/withings/sync")),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: WITHINGS_KEY }),
        queryClient.invalidateQueries({ queryKey: ["body"] }),
      ]),
  });
}

/** Disconnects Withings (imported weights stay). */
export function useDisconnectWithings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      unwrap(await integrations.DELETE("/api/integrations/withings"));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: WITHINGS_KEY }),
  });
}
