// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { Area, AreaChart, ResponsiveContainer, YAxis } from "recharts";

import { seriesColor } from "./theme";

/** Props of {@link Sparkline}. */
export interface SparklineProps {
  /** Accessible name including the meaning, e.g. "Gewicht der letzten 30 Tage". */
  readonly label: string;
  /** Values oldest first; `null` = gap. */
  readonly values: readonly (number | null)[];
  /** Height in pixels (default 40). */
  readonly height?: number;
  /** CSS colour (default: accent). */
  readonly color?: string;
  /** Faint fill below the line (default on). */
  readonly fill?: boolean;
  readonly className?: string;
}

/**
 * Tiny line without axes, grid or tooltip – for cards on the home page. The last value gets a dot. With fewer than
 * two values a flat dashed line stands in, so cards keep their height.
 */
export function Sparkline({
  label,
  values,
  height = 40,
  color = seriesColor(0),
  fill = true,
  className,
}: SparklineProps) {
  const numbers = values.filter((value): value is number => typeof value === "number" && Number.isFinite(value));
  const lastIndex = values.findLastIndex((value) => typeof value === "number" && Number.isFinite(value));
  const data = values.map((value, index) => ({ index, value }));
  return (
    <figure role="img" aria-label={label} className={clsx("w-full", className)} style={{ height }}>
      {numbers.length < 2 ? (
        <div className="flex h-full items-center" aria-hidden="true" data-testid="sparkline-empty">
          <span className="w-full border-t border-dashed border-line" />
        </div>
      ) : (
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 120, height }}>
          <AreaChart data={data} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
            <YAxis hide domain={["dataMin", "dataMax"]} />
            <Area
              type="monotone"
              dataKey="value"
              stroke={color}
              strokeWidth={2}
              fill={color}
              fillOpacity={fill ? 0.12 : 0}
              connectNulls
              isAnimationActive={false}
              dot={(props: { cx?: number; cy?: number; index?: number }) =>
                props.index === lastIndex && props.cx !== undefined && props.cy !== undefined ? (
                  <circle key="last" cx={props.cx} cy={props.cy} r={3} fill={color} stroke="none" />
                ) : (
                  <g key={`dot-${String(props.index)}`} />
                )
              }
              activeDot={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      )}
    </figure>
  );
}
