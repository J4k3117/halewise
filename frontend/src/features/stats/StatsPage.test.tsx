// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import type { components as BodySchemas } from "../../lib/api/gen/body";
import type { components as InsightSchemas } from "../../lib/api/gen/insights";
import type { components as TrainingSchemas } from "../../lib/api/gen/training";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import { weeksInRange } from "./format";
import { photoDays } from "./photos";
import { buildVolume, heatStatus, trimLeadingEmptyWeeks } from "./volume";

type Insights = InsightSchemas["schemas"];
type Training = TrainingSchemas["schemas"];

/** The default handlers serve `/api/insights/today` with the day 2026-10-29; 12 weeks back = 2026-08-07. */
const START_12W = "2026-08-07";

const WEEKS: Training["WeekStats"][] = [
  {
    weekStart: "2026-10-19",
    workouts: 3,
    tonnageKg: 12500,
    groups: [
      { group: "chest", sets: 12 },
      { group: "quads", sets: 6 },
      { group: "biceps", sets: 4 },
    ],
  },
  { weekStart: "2026-10-26", workouts: 2, tonnageKg: 8000, groups: [{ group: "chest", sets: 24 }] },
];

const VOLUME: Training["VolumeAnalysis"] = {
  per: "week",
  minSets: 10,
  maxSets: 20,
  groups: [
    {
      group: "chest",
      sets: 14,
      tonnageKg: 0,
      rating: "optimal",
      doneSets: 24,
      doneRating: "high",
      minSets: 10,
      maxSets: 20,
    },
    {
      group: "quads",
      sets: 12,
      tonnageKg: 0,
      rating: "optimal",
      doneSets: 0,
      doneRating: "low",
      minSets: 10,
      maxSets: 20,
    },
  ],
};

const PLAN = { id: "plan-1", name: "4er-Split", active: true, routines: [{}, {}, {}, {}] };

const EXERCISE: Training["ExerciseStats"] = {
  exerciseId: "ex-1",
  exerciseName: "Bankdrücken",
  points: [
    { workoutId: "w1", day: "2026-01-10", bestWeightKg: 70, bestReps: 8, estimated1RmKg: 88.7, volumeKg: 1600 },
    { workoutId: "w2", day: "2026-10-20", bestWeightKg: 80, bestReps: 6, estimated1RmKg: 96, volumeKg: 1900 },
    { workoutId: "w3", day: "2026-10-27", bestWeightKg: 82.5, bestReps: 5, estimated1RmKg: 96.3, volumeKg: 2000 },
  ],
  best1Rm: { value: 96.3, day: "2026-10-27", workoutId: "w3" },
  bestVolume: { value: 2000, day: "2026-10-27", workoutId: "w3" },
  heaviest: { value: 82.5, day: "2026-10-27", workoutId: "w3" },
};

const NUTRITION: Insights["NutritionStats"] = {
  start: START_12W,
  end: "2026-10-29",
  daysTotal: 84,
  daysLogged: 20,
  proteinGoalDays: 15,
  proteinGoalRate: 0.75,
  avgKcal: 2150,
  avgKcalBudget: 2200,
  avgProtein: 155,
  avgCarbs: 230,
  avgFat: 70,
  macroSplit: { proteinPct: 29, carbsPct: 43, fatPct: 28 },
  budgetSplit: { proteinPct: 27, carbsPct: 45, fatPct: 28 },
  days: [
    {
      day: "2026-10-28",
      logged: true,
      kcal: 2100,
      protein: 160,
      carbs: 220,
      fat: 70,
      kcalBudget: 2200,
      proteinBudget: 150,
    },
    { day: "2026-10-29", logged: false, kcal: 0, protein: 0, carbs: 0, fat: 0, kcalBudget: 2200, proteinBudget: 150 },
  ],
  weeks: [{ weekStart: "2026-10-26", days: 4, daysLogged: 3, proteinGoalDays: 2, avgKcal: 2100, avgKcalBudget: 2200 }],
  micros: [
    {
      code: "vitamin_d",
      label: "Vitamin D",
      unit: "µg",
      group: "vitamin",
      reference: 20,
      upperLimit: false,
      avg: 4,
      pct: 20,
      daysKnown: 3,
    },
    {
      code: "salt",
      label: "Salz",
      unit: "g",
      group: "macro",
      reference: 6,
      upperLimit: true,
      avg: 7.2,
      pct: 120,
      daysKnown: 20,
    },
  ],
  topFoods: [{ foodId: "f1", name: "Skyr", brand: "Arla", count: 12 }],
};

const BODY: Insights["BodyStats"] = {
  start: START_12W,
  end: "2026-10-29",
  measurements: 2,
  startKg: 83.1,
  endKg: 82.3,
  changeKg: -0.8,
  rateKgWeek: -0.35,
  bodyFatStartPct: 22,
  bodyFatEndPct: 21.4,
  bodyFatChangePct: -0.6,
  days: [
    { day: "2026-10-28", scaleKg: 82.4, trendKg: 82.4, bodyFatPct: 22, bodyFatTrendPct: 21.6 },
    { day: "2026-10-29", scaleKg: 81.9, trendKg: 82.3, bodyFatPct: 19, bodyFatTrendPct: 21.4 },
  ],
  weeks: [{ weekStart: "2026-10-26", measurements: 2, endKg: 82.3, changeKg: -0.3, rateKgWeek: -0.3 }],
  photoDays: ["2026-10-27"],
  photoAssessments: null,
};

const PHOTOS: BodySchemas["schemas"]["ProgressPhoto"][] = [
  { id: "p-side", day: "2026-10-27", pose: "side", mediaType: "image/jpeg", createdAt: "2026-10-27T07:00:00Z" },
  { id: "p-front", day: "2026-10-27", pose: "front", mediaType: "image/jpeg", createdAt: "2026-10-27T07:01:00Z" },
];

const RELATIONS: Insights["RelationStats"] = {
  start: START_12W,
  end: "2026-10-29",
  daysLogged: 20,
  maintenanceKcal: 2480,
  avgKcal: 2150,
  changeKg: -0.8,
  trendDays: 21,
  days: [{ day: "2026-10-28", kcal: 2100, kcalBudget: 2200, trendKg: 82.4 }],
  weeks: [
    { weekStart: "2026-10-19", daysLogged: 6, avgKcal: 2200, avgKcalBudget: 2200, maintenanceKcal: 2500 },
    { weekStart: "2026-10-26", daysLogged: 3, avgKcal: 2100, avgKcalBudget: 2200 },
  ],
};

/** Every request URL the statistics page made (to check the range parameters). */
let requests: URL[] = [];

beforeEach(() => {
  requests = [];
  const log = (request: Request) => {
    requests.push(new URL(request.url));
  };
  server.use(
    http.get("/api/training/stats/weekly", ({ request }) => {
      log(request);
      return HttpResponse.json(WEEKS);
    }),
    http.get("/api/training/plans/active", () => HttpResponse.json(PLAN)),
    http.get("/api/training/plans/:planId/volume", () => HttpResponse.json(VOLUME)),
    http.get("/api/training/stats/exercises", () =>
      HttpResponse.json([{ exerciseId: "ex-1", exerciseName: "Bankdrücken", sessions: 3, lastDay: "2026-10-27" }]),
    ),
    http.get("/api/training/stats/exercises/:id", () => HttpResponse.json(EXERCISE)),
    http.get("/api/insights/stats/nutrition", ({ request }) => {
      log(request);
      return HttpResponse.json(NUTRITION);
    }),
    http.get("/api/insights/stats/body", ({ request }) => {
      log(request);
      return HttpResponse.json(BODY);
    }),
    http.get("/api/insights/stats/relations", ({ request }) => {
      log(request);
      return HttpResponse.json(RELATIONS);
    }),
    http.get("/api/body/photos", ({ request }) => {
      log(request);
      return HttpResponse.json(PHOTOS);
    }),
  );
});

function lastRequest(path: string): URL | undefined {
  return requests.findLast((url) => url.pathname === path);
}

describe("statistics page", () => {
  it("is in the sidebar and opens on the training tab with 12 weeks", async () => {
    renderApp("/statistics");
    expect(await screen.findByRole("link", { name: "Statistiken" })).toHaveAttribute("href", "/statistics");
    expect(await screen.findByRole("tab", { name: "Training", selected: true })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "12W", selected: true })).toBeInTheDocument();
    const tiles = await screen.findByRole("list", { name: "Training im Zeitraum" });
    expect(within(tiles).getByText("5")).toBeInTheDocument();
    expect(within(tiles).getByText("Plan: 4 Routinen")).toBeInTheDocument();
    expect(lastRequest("/api/training/stats/weekly")?.searchParams.get("weeks")).toBe("13");
  });

  it("colours the sets per muscle group against the plan's target range", async () => {
    renderApp("/statistics?tab=training");
    const heatmap = await screen.findByRole("table", { name: "Sätze pro Muskelgruppe und Woche" });
    expect(within(heatmap).getByRole("rowheader", { name: "Brust (10–20)" })).toBeInTheDocument();
    expect(within(heatmap).getByRole("rowheader", { name: "Bizeps" })).toBeInTheDocument();
    expect(within(heatmap).getByLabelText("Brust (10–20), 43: 12 – im Ziel")).toHaveAttribute("data-status", "ok");
    expect(within(heatmap).getByLabelText("Brust (10–20), 44: 24 – zu viel")).toHaveAttribute("data-status", "high");
    expect(within(heatmap).getByLabelText("Quadrizeps (10–20), 43: 6 – zu wenig")).toHaveAttribute(
      "data-status",
      "low",
    );
    expect(within(heatmap).getByLabelText("Bizeps, 43: 4")).toHaveAttribute("data-status", "none");
    const thisWeek = screen.getByRole("list", { name: "Diese Woche: erledigt / geplant" });
    expect(within(thisWeek).getByText("24 / 14")).toHaveClass("text-danger");
  });

  it("shows the records and the exercise history", async () => {
    renderApp("/statistics?tab=training");
    const records = await screen.findByRole("list", { name: "Rekorde" });
    expect(within(records).getByText("96,3 kg")).toBeInTheDocument();
    expect(within(records).getByText("82,5 kg")).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "Verlauf Bankdrücken" })).toBeInTheDocument();
  });

  it("switches the tab through the URL and loads nutrition for the range", async () => {
    const { router, user } = renderApp("/statistics");
    await user.click(await screen.findByRole("tab", { name: "Ernährung" }));
    await waitFor(() => {
      expect(router.state.location.search).toContain("tab=nutrition");
    });
    const tiles = await screen.findByRole("list", { name: "Ernährung im Zeitraum" });
    expect(within(tiles).getByText("75 %")).toBeInTheDocument();
    expect(within(tiles).getByText("20 / 84")).toBeInTheDocument();
    expect(lastRequest("/api/insights/stats/nutrition")?.searchParams.get("from")).toBe(START_12W);

    const micros = screen.getByRole("list", { name: "Mikronährstoffe" });
    expect(within(micros).getByText("Unsicher: nur an 3 von 20 Tagen bekannt")).toBeInTheDocument();
    expect(within(micros).getByText(/^120 %/)).toHaveClass("text-danger");
    expect(screen.getByRole("list", { name: "Makro-Anteile" })).toHaveTextContent("Budget 27 %");
    expect(screen.getByText("Skyr")).toBeInTheDocument();
  });

  it("loads everything without a lower bound for the range 'Alles'", async () => {
    const { router, user } = renderApp("/statistics?tab=nutrition");
    await screen.findByRole("list", { name: "Ernährung im Zeitraum" });
    await user.click(screen.getByRole("tab", { name: "Alles" }));
    await waitFor(() => {
      expect(router.state.location.search).toContain("range=all");
    });
    await waitFor(() => {
      expect(lastRequest("/api/insights/stats/nutrition")?.searchParams.has("from")).toBe(false);
    });
  });

  it("shows trend, rate, the scale's body fat with its hint and the photo timeline", async () => {
    renderApp("/statistics?tab=body&range=4w");
    const tiles = await screen.findByRole("list", { name: "Körper im Zeitraum" });
    expect(within(tiles).getByText("82,3 kg")).toBeInTheDocument();
    expect(within(tiles).getByText("-0,35 kg/Wo.")).toBeInTheDocument();
    expect(lastRequest("/api/insights/stats/body")?.searchParams.get("from")).toBe("2026-10-02");
    expect(screen.getByText(/Waagen-Schätzung, schwankt stark – nur der Trend zählt/)).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "Körperfett" })).toBeInTheDocument();

    const photos = await screen.findByRole("list", { name: "Foto-Zeitleiste" });
    const images = within(photos).getAllByRole("img");
    expect(images).toHaveLength(1);
    expect(images[0]).toHaveAttribute("src", "/api/body/photos/p-front/image");
    expect(screen.getByRole("link", { name: "Alle Fotos" })).toHaveAttribute("href", "/weight");
  });

  it("shows the actual maintenance calories from intake and weight trend", async () => {
    renderApp("/statistics?tab=relations");
    const tiles = await screen.findByRole("list", { name: "Zusammenhänge im Zeitraum" });
    expect(within(tiles).getByText("2.480 kcal")).toBeInTheDocument();
    expect(within(tiles).getByText("-330 kcal")).toBeInTheDocument();
    expect(within(tiles).getByText("in 21 Tagen")).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "Aufnahme und Erhaltungsbedarf pro Woche" })).toBeInTheDocument();
  });
});

describe("statistics helpers", () => {
  it("rates sets against a target band", () => {
    expect(heatStatus(9, { min: 10, max: 20 })).toBe("low");
    expect(heatStatus(10, { min: 10, max: 20 })).toBe("ok");
    expect(heatStatus(21, { min: 10, max: 20 })).toBe("high");
    expect(heatStatus(3, { min: null, max: 20 })).toBe("ok");
    expect(heatStatus(3, null)).toBeNull();
  });

  it("computes plan adherence per week without the running week in the total", () => {
    const overview = buildVolume(WEEKS, VOLUME, (group) => group);
    expect(overview.rows.map((row) => row.group)).toEqual(["chest", "quads", "biceps"]);
    expect(overview.adherence.map((week) => week.pct)).toEqual([50, 0]);
    expect(overview.adherenceTotal).toBe(50);
    expect(buildVolume(WEEKS, null, (group) => group).adherenceTotal).toBeNull();
  });

  it("drops leading empty weeks and counts the weeks of a range", () => {
    const empty = { weekStart: "2026-10-12", workouts: 0, tonnageKg: 0, groups: [] };
    expect(trimLeadingEmptyWeeks([empty, ...WEEKS])).toEqual(WEEKS);
    expect(trimLeadingEmptyWeeks([empty])).toEqual([empty]);
    expect(weeksInRange("2026-10-26", "2026-10-29")).toBe(1);
    expect(weeksInRange("2026-08-07", "2026-10-29")).toBe(13);
    expect(weeksInRange(null, "2026-10-29")).toBe(104);
  });

  it("keeps one photo per day, the front one first, newest day first", () => {
    const older = { ...PHOTOS[0], id: "p-old", day: "2026-10-20" } as BodySchemas["schemas"]["ProgressPhoto"];
    expect(photoDays([older, ...PHOTOS]).map((photo) => photo.id)).toEqual(["p-front", "p-old"]);
  });
});
