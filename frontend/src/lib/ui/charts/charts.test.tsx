// SPDX-License-Identifier: AGPL-3.0-only

import { screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../../test/render";
import { BarSeriesChart } from "./BarSeriesChart";
import { LineSeriesChart } from "./LineSeriesChart";
import { CHART_RANGES, rangeStartDay, type ChartRange } from "./range";
import { RangeTabs } from "./RangeTabs";
import { Sparkline } from "./Sparkline";
import { StatusHeatmap } from "./StatusHeatmap";
import { formatChartValue, seriesColor } from "./theme";

const WEIGHT = [
  { day: "2026-11-10", scale: 82.4, trend: 82.4, low: 81, high: 83 },
  { day: "2026-11-11", scale: null, trend: 82.3, low: 81, high: 83 },
  { day: "2026-11-12", scale: 81.9, trend: 82.1, low: 81, high: 83 },
];

describe("LineSeriesChart", () => {
  it("draws every series with a band and a legend in text colour", () => {
    const { container } = renderWithProviders(
      <LineSeriesChart
        label="Gewichtsverlauf"
        data={WEIGHT}
        xKey="day"
        series={[
          { key: "trend", label: "Trend" },
          { key: "scale", label: "Waage", mark: "dots" },
        ]}
        band={{ lowKey: "low", highKey: "high", label: "Zielbereich" }}
      />,
    );
    const figure = screen.getByRole("figure", { name: "Gewichtsverlauf" });
    expect(figure.querySelectorAll(".recharts-line")).toHaveLength(2);
    expect(figure.querySelector(".recharts-area")).not.toBeNull();
    expect(within(figure).getByText("Trend")).toHaveStyle({ color: "var(--halewise-text-muted)" });
    expect(within(figure).getByText("Zielbereich")).toBeInTheDocument();
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("shows a quiet hint instead of an empty plot", () => {
    renderWithProviders(
      <LineSeriesChart label="Gewichtsverlauf" data={[]} xKey="day" series={[{ key: "trend", label: "Trend" }]} />,
    );
    const figure = screen.getByRole("figure", { name: "Gewichtsverlauf" });
    expect(figure).toHaveTextContent("Noch keine Daten.");
    expect(figure.querySelector("svg")).toBeNull();
  });

  it("treats rows without numbers as empty and uses a custom text", () => {
    renderWithProviders(
      <LineSeriesChart
        label="1RM"
        data={[{ day: "2026-11-10", oneRm: null }]}
        xKey="day"
        series={[{ key: "oneRm", label: "1RM" }]}
        emptyText="Noch kein Training."
      />,
    );
    expect(screen.getByRole("figure", { name: "1RM" })).toHaveTextContent("Noch kein Training.");
  });
});

describe("BarSeriesChart", () => {
  it("draws the bars and a labelled target line", () => {
    renderWithProviders(
      <BarSeriesChart
        label="Schritte pro Woche"
        data={[
          { week: "KW 45", steps: 52000 },
          { week: "KW 46", steps: 71000 },
        ]}
        xKey="week"
        series={[{ key: "steps", label: "Schritte" }]}
        target={{ value: 70000 }}
      />,
    );
    const figure = screen.getByRole("figure", { name: "Schritte pro Woche" });
    expect(figure.querySelector(".recharts-bar")).not.toBeNull();
    expect(figure.querySelector(".recharts-reference-line")).not.toBeNull();
    expect(within(figure).getByText("Ziel 70.000")).toBeInTheDocument();
  });

  it("shows the empty hint without data", () => {
    renderWithProviders(<BarSeriesChart label="Tonnage" data={[]} xKey="week" series={[{ key: "kg", label: "kg" }]} />);
    expect(screen.getByRole("figure", { name: "Tonnage" })).toHaveTextContent("Noch keine Daten.");
  });
});

describe("Sparkline", () => {
  it("draws a line without axes", () => {
    renderWithProviders(<Sparkline label="Gewicht, 7 Tage" values={[82.4, null, 82.1, 81.9]} />);
    const figure = screen.getByRole("img", { name: "Gewicht, 7 Tage" });
    expect(figure.querySelector(".recharts-area")).not.toBeNull();
    expect(figure.querySelector(".recharts-xAxis")).toBeNull();
  });

  it("keeps its height with fewer than two values", () => {
    renderWithProviders(<Sparkline label="Gewicht, 7 Tage" values={[82.4]} height={32} />);
    const figure = screen.getByRole("img", { name: "Gewicht, 7 Tage" });
    expect(figure).toHaveStyle({ height: "32px" });
    expect(within(figure).getByTestId("sparkline-empty")).toBeInTheDocument();
  });
});

describe("StatusHeatmap", () => {
  it("names row, column, value and status of every cell", () => {
    renderWithProviders(
      <StatusHeatmap
        label="Sätze pro Muskelgruppe und Woche"
        columns={[
          { id: "2026-11-02", label: "KW 45" },
          { id: "2026-11-09", label: "KW 46" },
        ]}
        rows={[
          {
            id: "chest",
            label: "Brust",
            cells: [
              { value: 6, status: "low" },
              { value: 14, status: "ok" },
            ],
          },
          { id: "back", label: "Rücken", cells: [{ value: 24, status: "high" }] },
        ]}
      />,
    );
    const table = screen.getByRole("table", { name: "Sätze pro Muskelgruppe und Woche" });
    expect(within(table).getByRole("rowheader", { name: "Brust" })).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: "KW 46" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "Brust, KW 46: 14 – im Ziel" })).toHaveAttribute(
      "data-status",
      "ok",
    );
    expect(within(table).getByRole("cell", { name: "Rücken, KW 45: 24 – zu viel" })).toHaveTextContent("24");
    expect(within(table).getByRole("cell", { name: "Rücken, KW 46: keine Daten" })).toHaveAttribute(
      "data-status",
      "none",
    );
    const legend = screen.getByRole("list", { name: "Legende" });
    expect(
      within(legend)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["zu wenig", "im Ziel", "zu viel"]);
  });

  it("shows the empty hint without rows", () => {
    renderWithProviders(<StatusHeatmap label="Volumen" rows={[]} columns={[]} />);
    expect(screen.getByRole("figure", { name: "Volumen" })).toHaveTextContent("Noch keine Daten.");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

function Ranges() {
  const [range, setRange] = useState<ChartRange>("12w");
  return <RangeTabs value={range} onChange={setRange} />;
}

describe("RangeTabs", () => {
  it("offers 4W · 12W · 6M · 1J · Alles and switches", async () => {
    const { user } = renderWithProviders(<Ranges />);
    const tabs = screen.getByRole("tablist", { name: "Zeitraum" });
    expect(
      within(tabs)
        .getAllByRole("tab")
        .map((tab) => tab.textContent),
    ).toEqual(["4W", "12W", "6M", "1J", "Alles"]);
    expect(within(tabs).getByRole("tab", { name: "12W" })).toHaveAttribute("aria-selected", "true");
    await user.click(within(tabs).getByRole("tab", { name: "Alles" }));
    expect(within(tabs).getByRole("tab", { name: "Alles" })).toHaveAttribute("aria-selected", "true");
  });
});

describe("rangeStartDay", () => {
  it("counts back from today, inclusive", () => {
    expect(rangeStartDay("4w", "2026-11-13")).toBe("2026-10-17");
    expect(rangeStartDay("12w", "2026-11-13")).toBe("2026-08-22");
    expect(rangeStartDay("6m", "2026-11-13")).toBe("2026-05-14");
    expect(rangeStartDay("1y", "2026-11-13")).toBe("2025-11-14");
    expect(rangeStartDay("6m", "2026-08-31")).toBe("2026-03-01");
    expect(rangeStartDay("all", "2026-11-13")).toBeNull();
    expect(CHART_RANGES).toEqual(["4w", "12w", "6m", "1y", "all"]);
  });
});

describe("chart theme", () => {
  it("formats bands and keeps series colours in fixed order", () => {
    const format = (value: number) => value.toFixed(1);
    expect(formatChartValue([81, 83], format)).toBe("81.0 – 83.0");
    expect(formatChartValue("x", format)).toBe("–");
    expect(seriesColor(0)).toBe("var(--halewise-accent)");
    expect(seriesColor(9)).toBe(seriesColor(3));
  });
});
