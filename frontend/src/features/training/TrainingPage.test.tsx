// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { ALL_MODULES, testCapabilities } from "../../test/handlers";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import { moveItem, type Plan, type Workout, type WorkoutSummary } from "./api";

const SPLIT: Plan = {
  id: "plan-split",
  name: "4er-Split",
  active: true,
  note: null,
  nextRoutineId: "routine-lower",
  routines: [
    {
      id: "routine-upper",
      planId: "plan-split",
      name: "Oberkörper A",
      position: 0,
      exercises: [
        {
          id: "re-1",
          routineId: "routine-upper",
          exerciseId: "ex-bench",
          exerciseName: "Bankdrücken",
          primaryGroup: "chest",
          position: 0,
          targetSets: 3,
          repMin: 6,
          repMax: 8,
        },
      ],
    },
    { id: "routine-lower", planId: "plan-split", name: "Unterkörper A", position: 1, exercises: [] },
  ],
};

const FULL_BODY: Plan = { id: "plan-fb", name: "Ganzkörper", active: false, routines: [] };

beforeEach(() => {
  server.use(
    http.get("/api/training/workouts/open", () => HttpResponse.json(null)),
    http.get("/api/training/workouts", () => HttpResponse.json([])),
  );
});

describe("training page", () => {
  it("offers to create the first plan", async () => {
    let posted: unknown = null;
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([])),
      http.post("/api/training/plans", async ({ request }) => {
        posted = await request.json();
        return HttpResponse.json({ ...SPLIT, routines: [] }, { status: 201 });
      }),
    );
    const { user } = renderApp("/training");
    expect(await screen.findByText("Noch kein Trainingsplan")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Name des Plans"), "4er-Split{Enter}");
    await waitFor(() => {
      expect(posted).toEqual({ name: "4er-Split", active: true });
    });
  });

  it("shows the active plan with its routines and the next one", async () => {
    server.use(http.get("/api/training/plans", () => HttpResponse.json([SPLIT, FULL_BODY])));
    renderApp("/training");
    expect(await screen.findByRole("heading", { name: "4er-Split" })).toBeInTheDocument();
    const routines = within(screen.getByRole("list", { name: "Routinen" })).getAllByRole("listitem");
    expect(routines).toHaveLength(2);
    expect(routines[0]).toHaveTextContent("Bankdrücken");
    expect(routines[1]).toHaveTextContent("Als Nächstes");
    expect(screen.getByRole("button", { name: "Oberkörper A bearbeiten" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Statistik" })).toHaveAttribute("href", "/statistics?tab=training");
  });

  it("shows the weekly plan as done / planned per body region", async () => {
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([SPLIT])),
      http.get("/api/training/plans/plan-split/volume", () =>
        HttpResponse.json({
          per: "week",
          minSets: 10,
          maxSets: 20,
          groups: [
            {
              group: "chest",
              sets: 12,
              doneSets: 10,
              doneRating: "optimal",
              tonnageKg: 9000,
              rating: "optimal",
              region: "chest",
            },
            {
              group: "quads",
              sets: 10,
              doneSets: 5,
              doneRating: "low",
              tonnageKg: 5000,
              rating: "optimal",
              region: "legs",
            },
            {
              group: "adductors",
              sets: 3,
              doneSets: 3,
              doneRating: "low",
              tonnageKg: 900,
              rating: "low",
              region: "legs",
            },
          ],
        }),
      ),
    );
    renderApp("/training");
    const volume = await screen.findByRole("list", { name: "Wochenplan – Sätze pro Muskelgruppe" });
    // 10 done of 12 planned is already optimal: the lower limit counts, not the plan
    const chest = within(volume).getByRole("list", { name: "Brust" });
    expect(chest).toHaveTextContent("Brust10 / 12 · optimal");
    expect(within(chest).getByTestId("volume-done")).toHaveClass("text-success");
    expect(volume).toHaveTextContent("Beine8 / 13 Sätze");
    const legs = within(volume).getAllByRole("list", { name: "Beine" })[0];
    if (legs === undefined) {
      throw new Error("legs missing");
    }
    expect(within(legs).getAllByRole("listitem")[0]).toHaveTextContent("Quadrizeps5 / 10 · zu wenig");
    expect(within(legs).getAllByRole("listitem")[1]).toHaveTextContent("Adduktoren3 / 3 · zu wenig");
    expect(screen.getByText(/^Links: diese Woche gemacht, rechts: geplant\./)).toBeInTheDocument();
  });

  it("moves a routine down and adds a new routine", async () => {
    let order: unknown = null;
    let created: unknown = null;
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([SPLIT])),
      http.put("/api/training/plans/plan-split/routine-order", async ({ request }) => {
        order = await request.json();
        return HttpResponse.json(SPLIT);
      }),
      http.post("/api/training/plans/plan-split/routines", async ({ request }) => {
        created = await request.json();
        return HttpResponse.json(SPLIT.routines[1], { status: 201 });
      }),
    );
    const { user } = renderApp("/training");
    await user.click(await screen.findByRole("button", { name: "Oberkörper A nach unten" }));
    await waitFor(() => {
      expect(order).toEqual({ ids: ["routine-lower", "routine-upper"] });
    });
    expect(screen.getByRole("button", { name: "Oberkörper A nach oben" })).toBeDisabled();

    expect(screen.queryByLabelText("Name der Routine")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Routine hinzufügen" }));
    const sheet = await screen.findByRole("dialog", { name: "Routine hinzufügen" });
    await user.type(within(sheet).getByLabelText("Name der Routine"), "Oberkörper B{Enter}");
    await waitFor(() => {
      expect(created).toEqual({ name: "Oberkörper B" });
    });
  });

  it("switches the active plan", async () => {
    let patched: unknown = null;
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([SPLIT, FULL_BODY])),
      http.patch("/api/training/plans/plan-fb", async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json({ ...FULL_BODY, active: true });
      }),
    );
    const { user } = renderApp("/training");
    await user.click(await screen.findByRole("button", { name: "4er-Split" }));
    const dialog = await screen.findByRole("dialog", { name: "Plan wechseln" });
    await user.click(within(dialog).getByRole("button", { name: "Ganzkörper aktivieren" }));
    await waitFor(() => {
      expect(patched).toEqual({ active: true });
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("hides the statistics link without the insights module", async () => {
    server.use(
      http.get("/api/system/capabilities", () =>
        HttpResponse.json(testCapabilities(ALL_MODULES.filter((name) => name !== "insights"))),
      ),
      http.get("/api/training/plans", () => HttpResponse.json([SPLIT])),
    );
    renderApp("/training");
    expect(await screen.findByRole("heading", { name: "4er-Split" })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "Statistik" })).not.toBeInTheDocument();
    });
  });

  it("forwards the old statistics route to the training tab of Statistiken", async () => {
    const { router } = renderApp("/training/stats");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/statistics");
    });
    expect(router.state.location.search).toBe("?tab=training");
    expect(await screen.findByRole("tab", { name: "Training", selected: true })).toBeInTheDocument();
  });

  it("has no switch button in the top bar; without an active plan the hint opens the plans", async () => {
    server.use(http.get("/api/training/plans", () => HttpResponse.json([{ ...SPLIT, active: false }, FULL_BODY])));
    const { user } = renderApp("/training");
    const hint = await screen.findByRole("button", { name: /Kein Plan aktiv/ });
    expect(screen.queryByRole("button", { name: "Plan wechseln" })).not.toBeInTheDocument();
    await user.click(hint);
    expect(await screen.findByRole("dialog", { name: "Plan wechseln" })).toBeInTheDocument();
  });
});

const STARTED: Workout = {
  id: "w-new",
  routineId: "routine-lower",
  planId: "plan-split",
  name: "Unterkörper A",
  day: "2026-10-30",
  startedAt: "2026-10-30T17:00:00Z",
  exercises: [],
};

describe("starting a workout", () => {
  function mockStart() {
    const calls: unknown[] = [];
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([SPLIT])),
      http.post("/api/training/workouts", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(STARTED, { status: 201 });
      }),
      http.get("/api/training/workouts/w-new", () => HttpResponse.json(STARTED)),
    );
    return calls;
  }

  it("starts a routine with one tap on it and opens the workout", async () => {
    const calls = mockStart();
    const { user, router } = renderApp("/training");
    await user.click(await screen.findByRole("button", { name: "Training starten: Oberkörper A" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training/workout/w-new");
    });
    expect(calls).toEqual([{ routineId: "routine-upper" }]);
    expect(screen.queryByRole("button", { name: /Andere Routine/ })).not.toBeInTheDocument();
  });

  it("opens the routine editor with the pencil", async () => {
    mockStart();
    const { user, router } = renderApp("/training");
    await user.click(await screen.findByRole("button", { name: "Oberkörper A bearbeiten" }));
    expect(router.state.location.pathname).toBe("/training/routine/routine-upper");
  });

  it("continues the running routine and lists past workouts", async () => {
    const history: WorkoutSummary[] = [
      {
        id: "w-old",
        name: "Oberkörper A",
        day: "2026-10-27",
        startedAt: "2026-10-27T17:00:00Z",
        finishedAt: "2026-10-27T18:00:00Z",
        exerciseCount: 4,
        doneSets: 12,
      },
    ];
    const calls = mockStart();
    server.use(
      http.get("/api/training/workouts/open", () => HttpResponse.json(STARTED)),
      http.get("/api/training/workouts", () => HttpResponse.json(history)),
    );
    const { user, router } = renderApp("/training");
    const running = await screen.findByRole("button", { name: "Training fortsetzen: Unterkörper A" });
    expect(running).toHaveTextContent("Läuft");
    const past = await screen.findByRole("link", { name: "Oberkörper A vom 2026-10-27 öffnen" });
    expect(past).toHaveTextContent("12 Sätze");
    await user.click(running);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training/workout/w-new");
    });
    expect(calls).toEqual([]);
  });

  it("asks before replacing another running workout", async () => {
    const calls = mockStart();
    let finished = false;
    server.use(
      http.get("/api/training/workouts/open", () => HttpResponse.json(finished ? null : STARTED)),
      http.post("/api/training/workouts/w-new/finish", () => {
        finished = true;
        return HttpResponse.json({ ...STARTED, finishedAt: "2026-10-30T18:00:00Z" });
      }),
    );
    const { user } = renderApp("/training");
    await user.click(await screen.findByRole("button", { name: "Training starten: Oberkörper A" }));
    const dialog = await screen.findByRole("dialog", { name: "Unterkörper A läuft noch" });
    expect(calls).toEqual([]);
    await user.click(within(dialog).getByRole("button", { name: "Beenden und Oberkörper A starten" }));
    await waitFor(() => {
      expect(calls).toEqual([{ routineId: "routine-upper" }]);
    });
    expect(finished).toBe(true);
  });

  it("offers no free workout", async () => {
    server.use(http.get("/api/training/plans", () => HttpResponse.json([SPLIT])));
    renderApp("/training");
    await screen.findByRole("button", { name: "Training starten: Oberkörper A" });
    expect(screen.queryByRole("button", { name: /Freies Training/ })).not.toBeInTheDocument();
  });

  it("continues a running workout without a visible routine (e.g. from the coach)", async () => {
    server.use(
      http.get("/api/training/plans", () => HttpResponse.json([SPLIT])),
      http.get("/api/training/workouts/open", () =>
        HttpResponse.json({ ...STARTED, routineId: null, name: "Freies Training" }),
      ),
    );
    renderApp("/training");
    expect(await screen.findByRole("link", { name: /Training fortsetzen: Freies Training/ })).toHaveAttribute(
      "href",
      "/training/workout/w-new",
    );
  });
});

describe("moveItem", () => {
  it.each([
    [1, -1, ["b", "a", "c"]],
    [0, 1, ["b", "a", "c"]],
    [2, -1, ["a", "c", "b"]],
    [0, -1, null],
    [2, 1, null],
  ] as const)("moves index %i by %i", (index, direction, expected) => {
    expect(moveItem(["a", "b", "c"], index, direction)).toEqual(expected);
  });
});
