// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";

import type { TrendPoint } from "./api";
import { formatKg } from "./format";

/** Props of {@link TrendChart}. */
export interface TrendChartProps {
  readonly points: readonly TrendPoint[];
}

/** Scale weights as faint dots and the smoothed trend as a line (like MacroFactor). */
export function TrendChart({ points }: TrendChartProps) {
  const { t, i18n } = useTranslation("body");
  const data = points.map((point) => ({ ...point }));
  return (
    <figure aria-label={t("chart.label")} className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid stroke="var(--halewise-border)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="day" tick={{ fill: "var(--halewise-text-subtle)", fontSize: 10 }} tickMargin={6} />
          <YAxis
            domain={["dataMin - 0.5", "dataMax + 0.5"]}
            tick={{ fill: "var(--halewise-text-subtle)", fontSize: 10 }}
            tickFormatter={(value: number) => formatKg(value, i18n.language)}
          />
          <Tooltip
            contentStyle={{ background: "var(--halewise-panel)", border: "1px solid var(--halewise-border)" }}
            formatter={(value) => `${formatKg(Number(value), i18n.language)} kg`}
          />
          <Scatter dataKey="scaleKg" name={t("chart.scale")} fill="var(--halewise-text-faint)" />
          <Line
            type="monotone"
            dataKey="trendKg"
            name={t("chart.trend")}
            stroke="var(--halewise-accent)"
            strokeWidth={2}
            dot={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}
