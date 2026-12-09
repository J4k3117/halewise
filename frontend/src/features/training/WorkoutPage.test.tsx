// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import type { Workout, WorkoutSet } from "./api";

function set(id: string, exerciseId: string, setIndex: number, values: Partial<WorkoutSet> = {}): WorkoutSet {
  return {
    id,
    workoutId: "w-1",
    exerciseId,
    position: exerciseId === "ex-bench" ? 0 : 1,
    setIndex,
    weightKg: 60,
    reps: 8,
    done: false,
    warmup: false,
    ...values,
  };
}

const WORKOUT: Workout = {
  id: "w-1",
  routineId: "routine-upper",
  planId: "plan-split",
  name: "Oberkörper A",
  day: "2026-10-30",
  startedAt: "2026-10-30T17:00:00Z",
  finishedAt: null,
  exercises: [
    {
      exerciseId: "ex-bench",
      exerciseName: "Bankdrücken",
      primaryGroup: "chest",
      kind: "weight_reps",
      position: 0,
      targetSets: 3,
      repMin: 6,
      repMax: 8,
      restS: 120,
      sets: [
        set("s-warm", "ex-bench", 0, { weightKg: 40, reps: 10, warmup: true }),
        set("s-1", "ex-bench", 1),
        set("s-2", "ex-bench", 2),
      ],
      progression: { trend: "up", estimated1RmKg: 76, suggestedWeightKg: 62.5 },
      last: {
        workoutId: "w-0",
        day: "2026-10-27",
        summary: "3×8 @ 60 kg",
        sets: [
          { weightKg: 40, reps: 10, warmup: true },
          { weightKg: 60, reps: 8 },
          { weightKg: 60, reps: 8 },
          { weightKg: 60, reps: 8 },
        ],
      },
    },
    {
      exerciseId: "ex-row",
      exerciseName: "Rudern am Kabel (sitzend)",
      primaryGroup: "back",
      kind: "weight_reps",
      position: 1,
      sets: [set("s-3", "ex-row", 0, { weightKg: 0 })],
      last: null,
    },
  ],
};

/** A small in-memory backend for one workout: GET returns what PATCH changed. */
function mockWorkoutApi(initial: Workout = WORKOUT) {
  let workout: Workout = structuredClone(initial);
  const patched: unknown[] = [];
  const added: unknown[] = [];
  const deleted: string[] = [];
  let finished = false;
  let removed = false;
  server.use(
    http.get("/api/training/workouts/w-1", () => HttpResponse.json(workout)),
    http.patch("/api/training/sets/:id", async ({ request, params }) => {
      const body = (await request.json()) as Partial<WorkoutSet>;
      patched.push({ id: params.id, ...body });
      workout = {
        ...workout,
        exercises: workout.exercises.map((exercise) => ({
          ...exercise,
          sets: exercise.sets.map((item) => (item.id === params.id ? { ...item, ...body } : item)),
        })),
      };
      return HttpResponse.json({ ...set(String(params.id), "ex-bench", 0), ...body });
    }),
    http.post("/api/training/workouts/w-1/sets", async ({ request }) => {
      added.push(await request.json());
      return HttpResponse.json(set("s-new", "ex-bench", 3), { status: 201 });
    }),
    http.delete("/api/training/sets/:id", ({ params }) => {
      deleted.push(String(params.id));
      workout = {
        ...workout,
        exercises: workout.exercises.map((exercise) => ({
          ...exercise,
          sets: exercise.sets.filter((item) => item.id !== params.id),
        })),
      };
      return new HttpResponse(null, { status: 204 });
    }),
    http.delete("/api/training/workouts/w-1", () => {
      removed = true;
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("/api/training/workouts/w-1/finish", () => {
      finished = true;
      workout = { ...workout, finishedAt: "2026-10-30T18:00:00Z" };
      return HttpResponse.json(workout);
    }),
    http.get("/api/training/plans", () => HttpResponse.json([])),
    http.get("/api/training/workouts/open", () => HttpResponse.json(null)),
    http.get("/api/training/workouts", () => HttpResponse.json([])),
  );
  return { patched, added, deleted, isFinished: () => finished, isRemoved: () => removed };
}

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "wakeLock");
});

describe("workout page", () => {
  it("lists all exercises with the first one opened", async () => {
    mockWorkoutApi();
    renderApp("/training/workout/w-1");
    const bench = await screen.findByRole("button", { name: /Bankdrücken/ });
    const row = screen.getByRole("button", { name: /Rudern am Kabel/ });
    expect(bench).toHaveAttribute("aria-expanded", "true");
    expect(row).toHaveAttribute("aria-expanded", "false");
    expect(bench).toHaveTextContent("Brust · Ziel: 3 × 6–8 · 2 Sätze");
    expect(screen.getAllByTestId("last-time")[0]).toHaveTextContent("Letztes Mal: 3×8 @ 60 kg");
    const sets = within(screen.getByRole("list", { name: "Sätze" })).getAllByRole("listitem");
    expect(sets).toHaveLength(3);
    expect(sets[0]).toHaveTextContent("Aufwärmsatz");
    expect(sets[1]).toHaveTextContent("Satz 1");
    expect(screen.getByLabelText("Gewicht – Satz 1")).toHaveValue("60");
    expect(screen.queryByText(/Übung 1 von/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Weiter" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /erledigt/ })).not.toBeInTheDocument();
  });

  it("opens one exercise at a time and closes it on a second tap", async () => {
    mockWorkoutApi();
    const { user } = renderApp("/training/workout/w-1");
    const bench = await screen.findByRole("button", { name: /Bankdrücken/ });
    const row = screen.getByRole("button", { name: /Rudern am Kabel/ });
    await user.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    expect(bench).toHaveAttribute("aria-expanded", "false");
    expect(within(screen.getByRole("list", { name: "Sätze" })).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getAllByTestId("last-time")[1]).toHaveTextContent("Zum ersten Mal");
    await user.click(row);
    expect(row).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("list", { name: "Sätze" })).not.toBeInTheDocument();
  });

  it("shows the trend and applies the suggested weight to the working sets", async () => {
    const { patched } = mockWorkoutApi();
    const { user } = renderApp("/training/workout/w-1");
    const bench = await screen.findByRole("button", { name: /Bankdrücken/ });
    expect(within(bench).getByRole("img", { name: "Stärker als beim Mal davor" })).toBeInTheDocument();
    expect(bench).toHaveTextContent("Vorschlag: 62,5 kg");
    await user.click(screen.getByRole("button", { name: "Vorschlag übernehmen: 62,5 kg" }));
    await waitFor(() => {
      expect(patched).toEqual([
        { id: "s-1", weightKg: 62.5 },
        { id: "s-2", weightKg: 62.5 },
      ]);
    });
  });

  it("leaves the running workout with the back arrow without finishing it", async () => {
    const { isFinished } = mockWorkoutApi();
    const { user, router } = renderApp("/training/workout/w-1");
    await screen.findByRole("button", { name: /Bankdrücken/ });
    await user.click(screen.getByRole("link", { name: "Zurück" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training");
    });
    expect(isFinished()).toBe(false);
  });

  it("changes weight in 2.5 kg steps and reps by one", async () => {
    const { patched } = mockWorkoutApi();
    const { user } = renderApp("/training/workout/w-1");
    await user.click(await screen.findByRole("button", { name: "Gewicht – Satz 1 +2,5" }));
    expect(screen.getByLabelText("Gewicht – Satz 1")).toHaveValue("62,5");
    await user.click(screen.getByRole("button", { name: "Wdh. – Satz 2 −1" }));
    await waitFor(() => {
      expect(patched).toEqual([
        { id: "s-1", weightKg: 62.5 },
        { id: "s-2", reps: 7 },
      ]);
    });
  });

  it("marks a warm-up set, adds and removes sets", async () => {
    const { patched, added, deleted } = mockWorkoutApi();
    const { user } = renderApp("/training/workout/w-1");
    await user.click(await screen.findByRole("button", { name: "Satz 2 entfernen" }));
    await waitFor(() => {
      expect(deleted).toEqual(["s-2"]);
    });
    const warmupToggles = within(screen.getByRole("list", { name: "Sätze" })).getAllByRole("button", {
      name: "Aufwärmen",
    });
    expect(warmupToggles).toHaveLength(2);
    const [, firstWorkingSet] = warmupToggles;
    if (firstWorkingSet === undefined) {
      throw new Error("set missing");
    }
    await user.click(firstWorkingSet);
    await waitFor(() => {
      expect(patched).toEqual([{ id: "s-1", warmup: true }]);
    });
    await user.click(screen.getByRole("button", { name: "Satz hinzufügen" }));
    await waitFor(() => {
      expect(added).toEqual([{ exerciseId: "ex-bench" }]);
    });
  });

  it("finishes the workout from below the list", async () => {
    const api = mockWorkoutApi();
    const { user, router } = renderApp("/training/workout/w-1");
    await screen.findByRole("button", { name: /Bankdrücken/ });
    await user.click(screen.getByRole("button", { name: "Training beenden" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training");
    });
    expect(api.isFinished()).toBe(true);
  });

  it("cancels a running workout after confirming and discards it", async () => {
    const api = mockWorkoutApi();
    const { user, router } = renderApp("/training/workout/w-1");
    await screen.findByRole("button", { name: /Bankdrücken/ });
    expect(screen.queryByRole("button", { name: "Workout löschen" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Abbrechen" }));
    expect(
      await screen.findByText("Training abbrechen? Alle Einträge dieses Trainings werden verworfen."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Training abbrechen" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training");
    });
    expect(api.isRemoved()).toBe(true);
    expect(api.isFinished()).toBe(false);
  });

  it("deletes a finished workout from the top bar after confirming", async () => {
    const api = mockWorkoutApi({ ...WORKOUT, finishedAt: "2026-10-30T18:00:00Z" });
    const { user, router } = renderApp("/training/workout/w-1");
    await user.click(await screen.findByRole("button", { name: "Workout löschen" }));
    await user.click(await screen.findByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training");
    });
    expect(api.isRemoved()).toBe(true);
  });

  it("keeps the screen on while training", async () => {
    const release = vi.fn(() => Promise.resolve());
    const request = vi.fn(() => Promise.resolve({ release }));
    Object.defineProperty(navigator, "wakeLock", { value: { request }, configurable: true });
    mockWorkoutApi();
    const { unmount } = renderApp("/training/workout/w-1");
    await screen.findByRole("button", { name: /Bankdrücken/ });
    expect(request).toHaveBeenCalledWith("screen");
    unmount();
    await waitFor(() => {
      expect(release).toHaveBeenCalled();
    });
  });

  it("lets a finished workout be corrected", async () => {
    const { patched } = mockWorkoutApi({ ...WORKOUT, finishedAt: "2026-10-30T18:00:00Z" });
    const { user } = renderApp("/training/workout/w-1");
    expect(await screen.findByText("Beendet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wdh. – Satz 1 +1" }));
    await waitFor(() => {
      expect(patched).toEqual([{ id: "s-1", reps: 9 }]);
    });
    expect(screen.getByRole("link", { name: "Fertig" })).toHaveAttribute("href", "/training");
  });
});
