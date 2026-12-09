// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartFrame } from "./ChartFrame";
import { legendText } from "./legend";
import {
  CHART_AXIS_TICK,
  CHART_GRID,
  CHART_INITIAL_WIDTH,
  CHART_LEGEND,
  CHART_MARGIN,
  CHART_TOOLTIP,
  defaultValueFormatter,
  formatChartValue,
  seriesColor,
  type ValueFormatter,
} from "./theme";
import { hasNoValues, type ChartDatum, type ChartDomain, type ChartSeries } from "./types";

/** A horizontal target line across the bars, e.g. "Ziel 10 000 Schritte". */
export interface ChartTarget {
  readonly value: number;
  /** Short name shown at the line and read by screen readers (default: "Ziel"). */
  readonly label?: string;
}

/** Props of {@link BarSeriesChart}. */
export interface BarSeriesChartProps {
  /** Accessible name of the chart. */
  readonly label: string;
  readonly data: readonly ChartDatum[];
  /** Field of the x value (e.g. `week`). */
  readonly xKey: string;
  /** One or more bar series side by side (`mark`/`dashed` are ignored). */
  readonly series: readonly ChartSeries[];
  /** Optional target line; the y axis grows to include it. */
  readonly target?: ChartTarget;
  /** Height in pixels (default 192). */
  readonly height?: number;
  /** Number format of axis and tooltip (default: up to one decimal). */
  readonly formatValue?: ValueFormatter;
  /** Text of an x value, e.g. `2026-11-09` → `KW 46`. */
  readonly formatX?: (value: string) => string;
  /** Y-axis range (default: from 0). */
  readonly yDomain?: ChartDomain;
  /** Show the legend (default: with more than one series). */
  readonly legend?: boolean;
  /** Text when there is nothing to draw. */
  readonly emptyText?: string;
  readonly className?: string;
}

/** Bar chart (e.g. per week), one or more series, optionally with a dashed target line. */
export function BarSeriesChart({
  label,
  data,
  xKey,
  series,
  target,
  height = 192,
  formatValue,
  formatX,
  yDomain = [0, "auto"],
  legend,
  emptyText,
  className,
}: BarSeriesChartProps) {
  const { t, i18n } = useTranslation("common");
  const format = formatValue ?? defaultValueFormatter(i18n.language);
  const empty = hasNoValues(
    data,
    series.map((item) => item.key),
  );
  const showLegend = legend ?? series.length > 1;
  const targetLabel = target?.label ?? t("charts.target");

  return (
    <ChartFrame label={label} height={height} empty={empty} emptyText={emptyText} className={className}>
      <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: CHART_INITIAL_WIDTH, height }}>
        <BarChart data={data.map((row) => ({ ...row }))} margin={CHART_MARGIN} barGap={2} barCategoryGap="20%">
          <CartesianGrid {...CHART_GRID} />
          <XAxis
            dataKey={xKey}
            tick={CHART_AXIS_TICK}
            tickMargin={6}
            minTickGap={8}
            tickFormatter={formatX === undefined ? undefined : (value: unknown) => formatX(String(value))}
          />
          <YAxis
            width="auto"
            domain={[...yDomain]}
            tick={CHART_AXIS_TICK}
            tickFormatter={(value: number) => format(value)}
          />
          <Tooltip
            contentStyle={CHART_TOOLTIP.contentStyle}
            labelStyle={CHART_TOOLTIP.labelStyle}
            itemStyle={CHART_TOOLTIP.itemStyle}
            cursor={{ fill: CHART_TOOLTIP.cursor.fill }}
            labelFormatter={formatX === undefined ? undefined : (value: unknown) => formatX(String(value))}
            formatter={(value: unknown) => formatChartValue(value, format)}
          />
          {showLegend ? <Legend {...CHART_LEGEND} formatter={legendText} /> : null}
          {series.map((item, index) => (
            <Bar
              key={item.key}
              dataKey={item.key}
              name={item.label}
              fill={item.color ?? seriesColor(index)}
              radius={[4, 4, 0, 0]}
              maxBarSize={32}
            />
          ))}
          {target === undefined ? null : (
            <ReferenceLine
              y={target.value}
              ifOverflow="extendDomain"
              stroke="var(--halewise-text-muted)"
              strokeDasharray="4 4"
              strokeWidth={1.5}
              label={{
                value: `${targetLabel} ${format(target.value)}`,
                position: "insideTopRight",
                fill: "var(--halewise-text-muted)",
                fontSize: 11,
              }}
            />
          )}
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}
