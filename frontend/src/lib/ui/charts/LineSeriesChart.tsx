// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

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

/** A shaded range between two fields, e.g. a target corridor or min–max. */
export interface ChartBand {
  readonly lowKey: string;
  readonly highKey: string;
  /** Name in legend and tooltip. */
  readonly label: string;
  /** CSS colour (default: accent). */
  readonly color?: string;
}

/** Props of {@link LineSeriesChart}. */
export interface LineSeriesChartProps {
  /** Accessible name of the chart. */
  readonly label: string;
  readonly data: readonly ChartDatum[];
  /** Field of the x value (e.g. `day`). */
  readonly xKey: string;
  readonly series: readonly ChartSeries[];
  /** Optional shaded band behind the lines. */
  readonly band?: ChartBand;
  /** Height in pixels (default 224). */
  readonly height?: number;
  /** Number format of axis and tooltip (default: up to one decimal). */
  readonly formatValue?: ValueFormatter;
  /** Text of an x value, e.g. `2026-11-13` → `13.11.` */
  readonly formatX?: (value: string) => string;
  /** Y-axis range (default: `auto`). */
  readonly yDomain?: ChartDomain;
  /** Show the legend (default: with more than one series or a band). */
  readonly legend?: boolean;
  /** Text when there is nothing to draw. */
  readonly emptyText?: string;
  readonly className?: string;
}

const BAND_KEY = "__band";

/** Line chart over time: several series, each as line, points or both, optionally with a shaded band. */
export function LineSeriesChart({
  label,
  data,
  xKey,
  series,
  band,
  height = 224,
  formatValue,
  formatX,
  yDomain = ["auto", "auto"],
  legend,
  emptyText,
  className,
}: LineSeriesChartProps) {
  const { i18n } = useTranslation();
  const format = formatValue ?? defaultValueFormatter(i18n.language);
  const keys = series.map((item) => item.key);
  const empty = hasNoValues(data, band === undefined ? keys : [...keys, band.lowKey, band.highKey]);
  const rows = data.map((row) => (band === undefined ? { ...row } : { ...row, [BAND_KEY]: bandValue(row, band) }));
  const showLegend = legend ?? series.length + (band === undefined ? 0 : 1) > 1;
  const bandColor = band?.color ?? seriesColor(0);

  return (
    <ChartFrame label={label} height={height} empty={empty} emptyText={emptyText} className={className}>
      <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: CHART_INITIAL_WIDTH, height }}>
        <ComposedChart data={rows} margin={CHART_MARGIN}>
          <CartesianGrid {...CHART_GRID} />
          <XAxis
            dataKey={xKey}
            tick={CHART_AXIS_TICK}
            tickMargin={6}
            minTickGap={16}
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
            cursor={{ stroke: CHART_TOOLTIP.cursor.stroke }}
            labelFormatter={formatX === undefined ? undefined : (value: unknown) => formatX(String(value))}
            formatter={(value: unknown) => formatChartValue(value, format)}
          />
          {showLegend ? <Legend {...CHART_LEGEND} formatter={legendText} /> : null}
          {band === undefined ? null : (
            <Area
              type="monotone"
              dataKey={BAND_KEY}
              name={band.label}
              fill={bandColor}
              fillOpacity={0.15}
              stroke="none"
              legendType="square"
              activeDot={false}
              connectNulls
            />
          )}
          {series.map((item, index) => {
            const color = item.color ?? seriesColor(index);
            const mark = item.mark ?? "line";
            return (
              <Line
                key={item.key}
                type="monotone"
                dataKey={item.key}
                name={item.label}
                stroke={mark === "dots" ? "none" : color}
                strokeWidth={2}
                strokeDasharray={item.dashed === true ? "5 4" : undefined}
                dot={mark === "line" ? false : { r: mark === "dots" ? 2.5 : 3, fill: color, stroke: "none" }}
                activeDot={{ r: 4, fill: color, stroke: "var(--halewise-panel)", strokeWidth: 2 }}
                legendType={mark === "dots" ? "circle" : "line"}
                connectNulls
              />
            );
          })}
        </ComposedChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

/** `[low, high]` of a row, or `null` when one end is missing. */
function bandValue(row: ChartDatum, band: ChartBand): [number, number] | null {
  const low = row[band.lowKey];
  const high = row[band.highKey];
  return typeof low === "number" && typeof high === "number" ? [low, high] : null;
}
