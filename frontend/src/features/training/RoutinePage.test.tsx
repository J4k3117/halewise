// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import type { Exercise, Routine } from "./api";

const ROUTINE: Routine = {
  id: "routine-upper",
  planId: "plan-split",
  name: "Oberkörper A",
  position: 0,
  exercises: [
    {
      id: "re-bench",
      routineId: "routine-upper",
      exerciseId: "ex-bench",
      exerciseName: "Bankdrücken",
      primaryGroup: "chest",
      position: 0,
      targetSets: 3,
      repMin: 6,
      repMax: 8,
      weightStepKg: 2.5,
      progression: { trend: "flat", estimated1RmKg: 76, suggestedWeightKg: 62.5 },
    },
    {
      id: "re-row",
      routineId: "routine-upper",
      exerciseId: "ex-row",
      exerciseName: "Rudern am Kabel (sitzend)",
      primaryGroup: "back",
      position: 1,
      targetSets: 3,
      repMin: 8,
      repMax: 12,
    },
  ],
};

function exercise(id: string, name: string, primaryGroup: Exercise["primaryGroup"], custom = false): Exercise {
  return { id, name, primaryGroup, secondaryGroups: [], equipment: "cable", kind: "weight_reps", custom };
}

const LAT = exercise("ex-lat", "Latziehen", "back");
const FACE_PULLS = exercise("ex-face", "Face Pulls", "shoulders");

function mockRoutineApi() {
  const added: unknown[] = [];
  const patched: unknown[] = [];
  server.use(
    http.get("/api/training/routines/routine-upper", () => HttpResponse.json(ROUTINE)),
    http.post("/api/training/routines/routine-upper/exercises", async ({ request }) => {
      added.push(await request.json());
      return HttpResponse.json(ROUTINE.exercises[0], { status: 201 });
    }),
    http.patch("/api/training/routine-exercises/:id", async ({ request, params }) => {
      patched.push({ id: params.id, ...((await request.json()) as object) });
      return HttpResponse.json(ROUTINE.exercises[0]);
    }),
    http.get("/api/training/recent-exercises", () => HttpResponse.json(["ex-face"])),
    http.get("/api/exercises", ({ request }) => {
      const url = new URL(request.url);
      if (url.searchParams.getAll("ids").includes("ex-face")) {
        return HttpResponse.json([FACE_PULLS]);
      }
      if (url.searchParams.get("group") === "back") {
        return HttpResponse.json([LAT, exercise("ex-row", "Rudern am Kabel (sitzend)", "back")]);
      }
      if (url.searchParams.get("q") === "lat") {
        return HttpResponse.json([LAT]);
      }
      return HttpResponse.json([]);
    }),
  );
  return { added, patched };
}

const MY_ROW = {
  ...exercise("ex-row", "Rudern am Kabel (sitzend)", "back", true),
  secondaryGroups: ["biceps"],
} as Exercise;

function mockCustomExercise() {
  const patched: unknown[] = [];
  let deleted = false;
  server.use(
    http.get("/api/exercises", ({ request }) => {
      const url = new URL(request.url);
      if (url.searchParams.getAll("ids").length > 0) {
        return HttpResponse.json([exercise("ex-bench", "Bankdrücken", "chest"), MY_ROW]);
      }
      return HttpResponse.json([]);
    }),
    http.patch("/api/exercises/ex-row", async ({ request }) => {
      const body = (await request.json()) as object;
      patched.push(body);
      return HttpResponse.json({ ...MY_ROW, ...body });
    }),
    http.delete("/api/exercises/ex-row", () => {
      deleted = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { patched, isDeleted: () => deleted };
}

describe("routine editor", () => {
  it("lists the exercises and changes sets with the stepper", async () => {
    const { patched } = mockRoutineApi();
    const { user } = renderApp("/training/routine/routine-upper");
    const list = await screen.findByRole("list", { name: "Übungen der Routine" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Bankdrücken");
    expect(rows[0]).toHaveTextContent("Brust");

    await user.click(screen.getByRole("button", { name: "Sätze – Bankdrücken +1" }));
    await waitFor(() => {
      expect(patched).toEqual([{ id: "re-bench", targetSets: 4 }]);
    });
    expect(screen.getByLabelText("Sätze – Bankdrücken")).toHaveValue("4");

    await user.click(screen.getByRole("button", { name: "Wdh. min – Bankdrücken +1" }));
    await user.click(screen.getByRole("button", { name: "Wdh. min – Bankdrücken +1" }));
    await user.click(screen.getByRole("button", { name: "Wdh. min – Bankdrücken +1" }));
    // min passed max: max follows
    expect(screen.getByLabelText("Wdh. max – Bankdrücken")).toHaveValue("9");
  });

  it("shows trend and suggestion and changes the weight step", async () => {
    const { patched } = mockRoutineApi();
    const { user } = renderApp("/training/routine/routine-upper");
    const [bench] = within(await screen.findByRole("list", { name: "Übungen der Routine" })).getAllByRole("listitem");
    if (bench === undefined) {
      throw new Error("row missing");
    }
    expect(within(bench).getByRole("img", { name: "Wie beim Mal davor" })).toBeInTheDocument();
    expect(bench).toHaveTextContent("Vorschlag: 62,5 kg");
    await user.click(screen.getByRole("button", { name: "Gewichtsschritt – Bankdrücken +1,25" }));
    await waitFor(() => {
      expect(patched).toEqual([{ id: "re-bench", weightStepKg: 3.75 }]);
    });
  });

  it("shows the planned volume of one session", async () => {
    mockRoutineApi();
    server.use(
      http.get("/api/training/routines/routine-upper/volume", () =>
        HttpResponse.json({
          per: "session",
          maxSets: 10,
          groups: [{ group: "chest", sets: 6, tonnageKg: 2000, rating: "optimal", region: "chest", maxSets: 10 }],
        }),
      ),
    );
    renderApp("/training/routine/routine-upper");
    const chest = await screen.findByRole("list", { name: "Brust" });
    expect(within(chest).getByRole("listitem")).toHaveTextContent("Brust6 · optimal");
    expect(screen.getByRole("list", { name: "Volumen pro Einheit" })).toHaveTextContent("Brust6 Sätze");
  });

  it("goes back to the plan with the arrow in the top bar", async () => {
    mockRoutineApi();
    renderApp("/training/routine/routine-upper");
    await screen.findByRole("list", { name: "Übungen der Routine" });
    expect(screen.getByRole("link", { name: "Zurück" })).toHaveAttribute("href", "/training");
  });

  it("deletes the routine after confirming and goes back to the plan", async () => {
    mockRoutineApi();
    let deleted = false;
    server.use(
      http.delete("/api/training/routines/routine-upper", () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, router } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Oberkörper A löschen" }));
    await user.click(await screen.findByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(deleted).toBe(true);
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/training");
    });
  });

  it("edits a custom exercise from the pencil next to it; built-in ones have none", async () => {
    mockRoutineApi();
    const { patched } = mockCustomExercise();
    const { user } = renderApp("/training/routine/routine-upper");
    const pencil = await screen.findByRole("button", { name: "Rudern am Kabel (sitzend) bearbeiten" });
    expect(screen.queryByRole("button", { name: "Bankdrücken bearbeiten" })).not.toBeInTheDocument();
    await user.click(pencil);
    const sheet = await screen.findByRole("dialog", { name: "Übung bearbeiten" });
    const primary = within(sheet).getByRole("group", { name: "Hauptmuskelgruppe" });
    const secondary = within(sheet).getByRole("group", { name: "Nebenmuskeln (zählen halb)" });
    expect(within(primary).getByRole("button", { name: "Lat" })).toHaveAttribute("aria-pressed", "true");
    await user.click(within(primary).getByRole("button", { name: "Oberer Rücken" }));
    await user.click(within(secondary).getByRole("button", { name: "Hintere Schulter" }));
    await user.selectOptions(within(sheet).getByLabelText("Ausrüstung"), "machine");
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(patched).toEqual([
        {
          name: "Rudern am Kabel (sitzend)",
          primaryGroup: "upper_back",
          secondaryGroups: ["rear_delts", "biceps"],
          equipment: "machine",
        },
      ]);
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Übung bearbeiten" })).not.toBeInTheDocument();
    });
  });

  it("deletes a custom exercise after confirming", async () => {
    mockRoutineApi();
    const api = mockCustomExercise();
    const { user } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Rudern am Kabel (sitzend) bearbeiten" }));
    await user.click(await screen.findByRole("button", { name: "Übung löschen" }));
    await user.click(await screen.findByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(api.isDeleted()).toBe(true);
    });
  });

  it("offers the pencil for custom exercises in the picker", async () => {
    mockRoutineApi();
    server.use(
      http.get("/api/exercises", ({ request }) => {
        const url = new URL(request.url);
        if (url.searchParams.getAll("ids").length > 0) {
          return HttpResponse.json([MY_ROW]);
        }
        return HttpResponse.json([LAT, MY_ROW]);
      }),
    );
    const { user } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Übung hinzufügen" }));
    const dialog = await screen.findByRole("dialog", { name: "Übung auswählen" });
    await user.click(within(dialog).getByRole("button", { name: "Lat" }));
    expect(
      await within(dialog).findByRole("button", { name: "Rudern am Kabel (sitzend) bearbeiten" }),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Latziehen bearbeiten" })).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Rudern am Kabel (sitzend) bearbeiten" }));
    expect(await screen.findByRole("dialog", { name: "Übung bearbeiten" })).toBeInTheDocument();
  });

  it("adds an exercise via muscle group, then exercise", async () => {
    const { added } = mockRoutineApi();
    const { user } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Übung hinzufügen" }));
    const dialog = await screen.findByRole("dialog", { name: "Übung auswählen" });
    expect(await within(dialog).findByRole("button", { name: "Face Pulls hinzufügen" })).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Lat" }));
    await user.click(await within(dialog).findByRole("button", { name: "Latziehen hinzufügen" }));
    await waitFor(() => {
      expect(added).toEqual([{ exerciseId: "ex-lat" }]);
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("finds an exercise by typing", async () => {
    const { added } = mockRoutineApi();
    const { user } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Übung hinzufügen" }));
    const dialog = await screen.findByRole("dialog", { name: "Übung auswählen" });
    await user.type(within(dialog).getByLabelText("Übung suchen"), "lat");
    await user.click(await within(dialog).findByRole("button", { name: "Latziehen hinzufügen" }));
    await waitFor(() => {
      expect(added).toEqual([{ exerciseId: "ex-lat" }]);
    });
  });

  it("creates a custom exercise right in the picker", async () => {
    const { added } = mockRoutineApi();
    let created: unknown = null;
    server.use(
      http.post("/api/exercises", async ({ request }) => {
        created = await request.json();
        return HttpResponse.json(exercise("ex-meadows", "Meadows-Rudern", "back", true), { status: 201 });
      }),
    );
    const { user } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Übung hinzufügen" }));
    const dialog = await screen.findByRole("dialog", { name: "Übung auswählen" });
    await user.click(within(dialog).getByRole("button", { name: "Lat" }));
    await user.click(within(dialog).getByRole("button", { name: "Eigene Übung anlegen" }));
    await user.type(within(dialog).getByLabelText("Name der Übung"), "Meadows-Rudern");
    expect(within(dialog).getByRole("tab", { name: "Lat" })).toHaveAttribute("aria-selected", "true");
    await user.click(within(dialog).getByRole("button", { name: "Anlegen und hinzufügen" }));
    await waitFor(() => {
      expect(created).toEqual({ name: "Meadows-Rudern", primaryGroup: "back" });
    });
    await waitFor(() => {
      expect(added).toEqual([{ exerciseId: "ex-meadows" }]);
    });
  });

  it("removes an exercise and reorders", async () => {
    let removed = "";
    let order: unknown = null;
    mockRoutineApi();
    server.use(
      http.delete("/api/training/routine-exercises/:id", ({ params }) => {
        removed = String(params.id);
        return new HttpResponse(null, { status: 204 });
      }),
      http.put("/api/training/routines/routine-upper/exercise-order", async ({ request }) => {
        order = await request.json();
        return HttpResponse.json(ROUTINE);
      }),
    );
    const { user } = renderApp("/training/routine/routine-upper");
    await user.click(await screen.findByRole("button", { name: "Rudern am Kabel (sitzend) nach oben" }));
    await waitFor(() => {
      expect(order).toEqual({ ids: ["re-row", "re-bench"] });
    });
    await user.click(screen.getByRole("button", { name: "Bankdrücken entfernen" }));
    await waitFor(() => {
      expect(removed).toBe("re-bench");
    });
  });
});
