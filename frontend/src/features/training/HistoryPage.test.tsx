// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import type { WorkoutSummary } from "./api";

function summary(n: number): WorkoutSummary {
  const day = `2026-10-${String(30 - (n % 28)).padStart(2, "0")}`;
  return {
    id: `w-${String(n)}`,
    name: n === 0 ? "Test" : `Push ${String(n)}`,
    day,
    startedAt: `${day}T17:00:00Z`,
    finishedAt: `${day}T18:00:00Z`,
    exerciseCount: 3,
    doneSets: 9,
  };
}

function mockHistory(total: number) {
  let workouts = Array.from({ length: total }, (_, n) => summary(n));
  const limits: number[] = [];
  const deleted: string[] = [];
  server.use(
    http.get("/api/training/workouts", ({ request }) => {
      const limit = Number(new URL(request.url).searchParams.get("limit"));
      limits.push(limit);
      return HttpResponse.json(workouts.slice(0, limit));
    }),
    http.delete("/api/training/workouts/:id", ({ params }) => {
      deleted.push(String(params.id));
      workouts = workouts.filter((item) => item.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { limits, deleted };
}

describe("workout history", () => {
  it("lists the workouts page by page with a back arrow", async () => {
    const { limits } = mockHistory(45);
    const { user } = renderApp("/training/history");
    const list = await screen.findByRole("list", { name: "Trainingshistorie" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(30);
    expect(screen.getByRole("link", { name: "Zurück" })).toHaveAttribute("href", "/training");
    await user.click(screen.getByRole("button", { name: "Mehr laden" }));
    await waitFor(() => {
      expect(within(screen.getByRole("list", { name: "Trainingshistorie" })).getAllByRole("listitem")).toHaveLength(45);
    });
    expect(limits).toEqual([30, 60]);
    expect(screen.queryByRole("button", { name: "Mehr laden" })).not.toBeInTheDocument();
  });

  it("deletes a workout after confirming", async () => {
    const { deleted } = mockHistory(3);
    const { user } = renderApp("/training/history");
    await user.click(await screen.findByRole("button", { name: "Test vom 2026-10-30 löschen" }));
    await user.click(await screen.findByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(deleted).toEqual(["w-0"]);
    });
    await waitFor(() => {
      expect(within(screen.getByRole("list", { name: "Trainingshistorie" })).getAllByRole("listitem")).toHaveLength(2);
    });
  });

  it("is reachable from the training page", async () => {
    mockHistory(2);
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([])),
      http.get("/api/training/workouts/open", () => HttpResponse.json(null)),
    );
    renderApp("/training");
    expect(await screen.findByRole("link", { name: /Alle anzeigen/ })).toHaveAttribute("href", "/training/history");
  });
});
