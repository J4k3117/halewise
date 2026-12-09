// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import { parseWeight } from "./format";

describe("body page", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/body/photos", () => HttpResponse.json([])),
      http.get("/api/body/photos/status", () => HttpResponse.json({ due: true, intervalDays: 7 })),
    );
  });

  it("shows the trend weight and the measurements, newest first", async () => {
    renderApp("/weight");
    const trend = await screen.findByTestId("trend-weight");
    await waitFor(() => {
      expect(trend).toHaveTextContent("82,3 kg");
    });
    const items = within(await screen.findByRole("list", { name: "Messungen" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("2026-10-29");
    expect(items[0]).toHaveTextContent("Samsung Health");
  });

  it("shows the weekly rate and marks outlier days", async () => {
    server.use(
      http.get("/api/body/rate", () => HttpResponse.json({ weeklyRateKg: -0.35, days: 14 })),
      http.get("/api/body/trend", () =>
        HttpResponse.json([
          { day: "2026-10-28", scaleKg: 82.4, trendKg: 82.4 },
          { day: "2026-10-29", scaleKg: 81.9, trendKg: 82.3, outlier: true },
        ]),
      ),
    );
    renderApp("/weight");
    expect(await screen.findByTestId("weekly-rate")).toHaveTextContent("-0,35 kg pro Woche (Trend, letzte 14 Tage)");
    const items = within(await screen.findByRole("list", { name: "Messungen" })).getAllByRole("listitem");
    await waitFor(() => {
      expect(items[0]).toHaveTextContent("Ausreißer");
    });
    expect(items[1]).not.toHaveTextContent("Ausreißer");
  });

  it("shows the body fat trend subtly with the hint that only the trend counts", async () => {
    server.use(
      http.get("/api/body/trend", () =>
        HttpResponse.json([
          { day: "2026-10-27", scaleKg: 82.5, trendKg: 82.5, bodyFatPct: 22.0, bodyFatTrendPct: 22.0 },
          { day: "2026-10-28", scaleKg: 82.4, trendKg: 82.4 },
          { day: "2026-10-29", scaleKg: 81.9, trendKg: 82.3, bodyFatPct: 19.0, bodyFatTrendPct: 21.4 },
        ]),
      ),
      http.get("/api/body/weights", () =>
        HttpResponse.json([
          {
            id: "01a0c450-6c00-7000-8000-000000000003",
            weightKg: 81.9,
            measuredAt: "2026-10-29T06:30:00Z",
            day: "2026-10-29",
            source: "withings",
            bodyFatPct: 19.0,
          },
        ]),
      ),
    );
    renderApp("/weight");
    expect(await screen.findByTestId("body-fat-trend")).toHaveTextContent("Trend 21,4 %");
    const card = screen.getByRole("region", { name: "Körperfett (Waage)" });
    expect(card).toHaveTextContent("-0,6 % in 30 Tagen");
    expect(card).toHaveTextContent("Waagen-Schätzung, schwankt stark – nur der Trend zählt");
    const items = within(await screen.findByRole("list", { name: "Messungen" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("19,0 % Fett");
    expect(items[0]).toHaveTextContent("Withings");
  });

  it("hides the body fat card without body fat estimates", async () => {
    renderApp("/weight");
    const trend = await screen.findByTestId("trend-weight");
    await waitFor(() => {
      expect(trend).toHaveTextContent("82,3 kg");
    });
    expect(screen.queryByTestId("body-fat-trend")).not.toBeInTheDocument();
  });

  it("imports a CSV export and reports the result", async () => {
    let posted: unknown = null;
    server.use(
      http.post("/api/body/weights/import", async ({ request }) => {
        posted = await request.json();
        return HttpResponse.json({
          format: "openscale",
          imported: 120,
          duplicates: 3,
          invalid: 1,
          firstDay: "2026-03-01",
          lastDay: "2026-10-31",
        });
      }),
    );
    const { user } = renderApp("/weight");
    const file = new File(['"dateTime","weight"\n"2026-10-31 08:41","85.1"\n'], "openScale.csv", { type: "text/csv" });
    await user.upload(await screen.findByLabelText("CSV-Datei mit Gewichten"), file);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "openScale: 120 importiert, 3 schon vorhanden, 1 unlesbar.",
    );
    expect(posted).toEqual({ csv: '"dateTime","weight"\n"2026-10-31 08:41","85.1"\n' });
  });

  it("logs a weight typed with a decimal comma", async () => {
    let posted: unknown = null;
    server.use(
      http.post("/api/body/weights", async ({ request }) => {
        posted = await request.json();
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const { user } = renderApp("/weight");
    await user.type(await screen.findByLabelText("Gewicht in kg"), "81,7");
    await user.click(screen.getByRole("button", { name: "Eintragen" }));
    await waitFor(() => {
      expect(posted).toEqual({ weightKg: 81.7, source: "manual" });
    });
  });
});

describe("parseWeight", () => {
  it.each([
    ["82,4", 82.4],
    [" 82.4 ", 82.4],
    ["5", null],
    ["abc", null],
  ])("parses %s", (text, expected) => {
    expect(parseWeight(text)).toBe(expected);
  });
});
