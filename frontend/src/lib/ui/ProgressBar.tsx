// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";

/** Props of {@link ProgressBar}. */
export interface ProgressBarProps {
  /** Accessible name, e.g. "Protein". */
  readonly label: string;
  readonly value: number;
  /** Target (budget); the bar is full at this value. */
  readonly max: number;
  /** Tailwind background class of the filled part, e.g. `bg-protein` (default `bg-accent`). */
  readonly colorClass?: string;
  /** Text right of the label, e.g. "92 / 160 g". */
  readonly valueText?: string;
  readonly className?: string;
}

/** Horizontal bar against a target; above the target it turns red (over budget). */
export function ProgressBar({ label, value, max, colorClass = "bg-accent", valueText, className }: ProgressBarProps) {
  const ratio = max > 0 ? value / max : 0;
  const over = ratio > 1;
  return (
    <div className={clsx("flex flex-col gap-1", className)}>
      <div className="flex items-baseline justify-between gap-2 text-[11px]">
        <span className="text-fg-muted">{label}</span>
        {valueText === undefined ? null : <span className={over ? "text-danger" : "text-fg"}>{valueText}</span>}
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={Math.round(max)}
        aria-valuenow={Math.round(value)}
        className="h-2 overflow-hidden rounded-full bg-surface"
      >
        <div
          className={clsx("h-full rounded-full transition-[width]", over ? "bg-danger" : colorClass)}
          style={{ width: `${String(Math.min(ratio, 1) * 100)}%` }}
        />
      </div>
    </div>
  );
}
