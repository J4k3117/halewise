// SPDX-License-Identifier: AGPL-3.0-only

import { http, HttpResponse } from "msw";

import type { components as BodySchemas } from "../lib/api/gen/body";
import type { components as CoreSchemas } from "../lib/api/gen/core";
import type { components as InsightSchemas } from "../lib/api/gen/insights";

/** Every backend module (layer order), as `/api/system/capabilities` reports them by default. */
export const ALL_MODULES = [
  "settings",
  "llm",
  "jobs",
  "exercises",
  "foods",
  "training",
  "nutrition",
  "body",
  "activities",
  "goals",
  "integrations",
  "insights",
  "coach",
] as const;

/**
 * Capabilities of a complete installation; pass fewer modules to test hiding.
 *
 * @param modules - Enabled modules.
 * @returns The response body.
 */
export function testCapabilities(modules: readonly string[] = ALL_MODULES): CoreSchemas["schemas"]["Capabilities"] {
  return { version: "0.1.0", profile: "demo", modules: [...modules], ports: [], tools: [] };
}

/** Build of the default health check (sidebar shows "dev · fcc2af7"). */
export const TEST_BUILD: CoreSchemas["schemas"]["BuildInfo"] = {
  branch: "dev",
  commit: "fcc2af7d5e0b4c3a2f1e0d9c8b7a6f5e4d3c2b1a",
  builtAt: "2026-10-23T16:55:00Z",
};

/**
 * Health check of a running installation.
 *
 * @param build - Build information (`{}` = a local run without build information).
 * @returns The response body.
 */
export function testHealth(build: CoreSchemas["schemas"]["BuildInfo"] = TEST_BUILD): CoreSchemas["schemas"]["Health"] {
  return { status: "ok", version: "0.1.0", profile: "demo", database: true, build };
}

/** Two measurements of the default handlers. */
export const TEST_WEIGHTS: BodySchemas["schemas"]["WeightMeasurement"][] = [
  {
    id: "01a0c450-6c00-7000-8000-000000000001",
    weightKg: 82.4,
    measuredAt: "2026-10-28T06:30:00Z",
    day: "2026-10-28",
    source: "manual",
  },
  {
    id: "01a0c450-6c00-7000-8000-000000000002",
    weightKg: 81.9,
    measuredAt: "2026-10-29T06:30:00Z",
    day: "2026-10-29",
    source: "health_connect",
  },
];

/** Trend of {@link TEST_WEIGHTS}. */
export const TEST_TREND: BodySchemas["schemas"]["TrendPoint"][] = [
  { day: "2026-10-28", scaleKg: 82.4, trendKg: 82.4 },
  { day: "2026-10-29", scaleKg: 81.9, trendKg: 82.3 },
];

/** Start page data of the default handlers. */
export const TEST_TODAY: InsightSchemas["schemas"]["Today"] = {
  day: "2026-10-29",
  kcal: { eaten: 1250, budget: 2200 },
  protein: { eaten: 92, budget: 150 },
  carbs: { eaten: 130, budget: 250 },
  fat: { eaten: 40, budget: 70 },
  nextRoutine: { id: "01a0c450-6c00-7000-8000-0000000000r1", name: "Oberkörper A", planName: "4er-Split" },
  trendKg: 82.3,
  trendChangeWeekKg: -0.4,
};

/** Handlers every test starts with (override per test with `server.use(...)`). */
export const defaultHandlers = [
  http.get("/api/system/capabilities", () => HttpResponse.json(testCapabilities())),
  http.get("/api/system/health", () => HttpResponse.json(testHealth())),
  http.get("/api/body/weights", () => HttpResponse.json(TEST_WEIGHTS)),
  http.get("/api/body/trend", () => HttpResponse.json(TEST_TREND)),
  http.get("/api/integrations/withings", () => HttpResponse.json({ configured: false, connected: false, imported: 0 })),
  http.get("/api/insights/today", () => HttpResponse.json(TEST_TODAY)),
  http.get("/api/settings", () => HttpResponse.json({ language: "de" })),
  http.get("/api/llm/endpoints", () => HttpResponse.json([])),
  http.get("/api/llm/roles", () =>
    HttpResponse.json(["coach", "fast", "transcribe"].map((role) => ({ role, endpointId: null }))),
  ),
  http.get("/api/llm/status/:role", ({ params }) =>
    HttpResponse.json({ role: params.role, available: true, model: "fake:regeln" }),
  ),
  http.patch("/api/settings", async ({ request }) => HttpResponse.json(await request.json())),
];
