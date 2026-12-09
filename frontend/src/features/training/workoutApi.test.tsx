// SPDX-License-Identifier: AGPL-3.0-only

import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { createTestQueryClient } from "../../test/render";
import { server } from "../../test/server";
import { useFinishWorkout } from "./workoutApi";

describe("useFinishWorkout", () => {
  it("refreshes the dashboard numbers, which count the finished workout", async () => {
    server.use(
      http.post("/api/training/workouts/w-1/finish", () =>
        HttpResponse.json({
          id: "w-1",
          name: "Push A",
          day: "2026-11-02",
          startedAt: "2026-11-02T17:00:00Z",
          finishedAt: "2026-11-02T18:00:00Z",
          exercises: [],
        }),
      ),
    );
    const queryClient = createTestQueryClient();
    queryClient.setQueryData(["insights", "dashboard"], { volume: [] });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );

    const { result } = renderHook(() => useFinishWorkout(), { wrapper });
    result.current.mutate("w-1");

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(queryClient.getQueryState(["insights", "dashboard"])?.isInvalidated).toBe(true);
  });
});
