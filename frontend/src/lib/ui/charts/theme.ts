// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Shared chart style: every colour comes from the theme variables (`--halewise-*`), so charts follow the active
 * preset (dark, light, previews) without extra code.
 */

/** Series colours in fixed order: series 1 is always the accent, series 2 always blue, and so on (never cycled). */
export const CHART_COLORS = [
  "var(--halewise-accent)",
  "var(--halewise-protein)",
  "var(--halewise-text-subtle)",
  "var(--halewise-fat)",
] as const;

/**
 * Colour of the n-th series.
 *
 * @param index - Zero-based position of the series.
 * @returns A theme colour; beyond the palette the last (neutral) step is reused instead of inventing a hue.
 */
export function seriesColor(index: number): string {
  return CHART_COLORS[Math.min(Math.max(index, 0), CHART_COLORS.length - 1)] ?? CHART_COLORS[0];
}

/** Axis tick text: subtle text colour, readable on a phone. */
export const CHART_AXIS_TICK = { fill: "var(--halewise-text-subtle)", fontSize: 11 } as const;

/** Recessive horizontal grid lines. */
export const CHART_GRID = { stroke: "var(--halewise-border)", strokeDasharray: "3 3", vertical: false } as const;

/** Tooltip box like a panel; text stays in text colours (the series colour only marks identity). */
export const CHART_TOOLTIP = {
  contentStyle: {
    background: "var(--halewise-panel)",
    border: "1px solid var(--halewise-border)",
    borderRadius: 8,
    fontSize: 12,
    color: "var(--halewise-text)",
  },
  labelStyle: { color: "var(--halewise-text-muted)", marginBottom: 2 },
  itemStyle: { color: "var(--halewise-text)", padding: 0 },
  cursor: { stroke: "var(--halewise-border)", fill: "var(--halewise-accent-hover)" },
} as const;

/** Plot margins: small, the y axis brings its own width. */
export const CHART_MARGIN = { top: 8, right: 8, bottom: 0, left: 0 } as const;

/** Size the charts start with before the container is measured (also used in tests without ResizeObserver). */
export const CHART_INITIAL_WIDTH = 320;

/** Legend style of all charts: small, below the plot. */
export const CHART_LEGEND = { wrapperStyle: { fontSize: 11, paddingTop: 4 }, iconSize: 10 } as const;

/** Formats a number for axes and tooltips. */
export type ValueFormatter = (value: number) => string;

/**
 * Tooltip text of a value: a number, or "low – high" for a band (recharts passes ranges as arrays).
 *
 * @param value - What recharts hands to the tooltip formatter.
 * @param format - Number formatter of the chart.
 * @returns Display text.
 */
export function formatChartValue(value: unknown, format: ValueFormatter): string {
  if (Array.isArray(value)) {
    return value.map((item: unknown) => formatChartValue(item, format)).join(" – ");
  }
  const number = typeof value === "number" ? value : Number(value);
  return Number.isFinite(number) ? format(number) : "–";
}

/**
 * Default number format: up to one decimal in the given locale.
 *
 * @param language - Locale, e.g. `de`.
 * @returns A formatter.
 */
export function defaultValueFormatter(language: string): ValueFormatter {
  const format = new Intl.NumberFormat(language, { maximumFractionDigits: 1 });
  return (value) => format.format(value);
}
