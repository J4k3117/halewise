// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Shared charts (recharts) in the Halewise style: line, bars, sparkline, status heatmap and the range switch.
 *
 * @packageDocumentation
 */
export { BarSeriesChart, type BarSeriesChartProps, type ChartTarget } from "./BarSeriesChart";
export { ChartFrame, type ChartFrameProps } from "./ChartFrame";
export { LineSeriesChart, type ChartBand, type LineSeriesChartProps } from "./LineSeriesChart";
export { CHART_RANGES, rangeStartDay, type ChartRange } from "./range";
export { RangeTabs, type RangeTabsProps } from "./RangeTabs";
export { Sparkline, type SparklineProps } from "./Sparkline";
export {
  StatusHeatmap,
  type HeatCell,
  type HeatColumn,
  type HeatRow,
  type HeatStatus,
  type StatusHeatmapProps,
} from "./StatusHeatmap";
export {
  CHART_AXIS_TICK,
  CHART_COLORS,
  CHART_GRID,
  CHART_LEGEND,
  CHART_MARGIN,
  CHART_TOOLTIP,
  defaultValueFormatter,
  formatChartValue,
  seriesColor,
  type ValueFormatter,
} from "./theme";
export type { ChartDatum, ChartDomain, ChartSeries } from "./types";
