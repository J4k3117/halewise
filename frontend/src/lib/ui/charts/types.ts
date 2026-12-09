// SPDX-License-Identifier: AGPL-3.0-only

/** One row of chart data: the x value (e.g. a day) and one number per series; `null` = no value that day. */
export type ChartDatum = Readonly<Record<string, string | number | null | undefined>>;

/** One series of a line or bar chart. */
export interface ChartSeries {
  /** Field of the data rows holding this series. */
  readonly key: string;
  /** Name in legend and tooltip. */
  readonly label: string;
  /** CSS colour (default: the theme colour of the series' position, see `CHART_COLORS`). */
  readonly color?: string;
  /** Line chart only: `line` (default), `dots` (points only, e.g. raw scale weights) or `line+dots`. */
  readonly mark?: "line" | "dots" | "line+dots";
  /** Line chart only: dashed line, e.g. for a plan or forecast. */
  readonly dashed?: boolean;
}

/** Y-axis range: numbers or recharts expressions like `"dataMin - 1"`, `"auto"`. */
export type ChartDomain = readonly [number | string, number | string];

/**
 * Whether no row has a number for any of the given keys.
 *
 * @param data - Chart rows.
 * @param keys - Fields to look at.
 * @returns `true` when there is nothing to draw.
 */
export function hasNoValues(data: readonly ChartDatum[], keys: readonly string[]): boolean {
  return !data.some((row) => keys.some((key) => typeof row[key] === "number" && Number.isFinite(row[key])));
}
