// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

/** Props of {@link ChartFrame}. */
export interface ChartFrameProps {
  /** Accessible name of the chart, e.g. "Gewichtsverlauf". */
  readonly label: string;
  /** Height in pixels. */
  readonly height: number;
  /** No data: shows `emptyText` instead of the chart. */
  readonly empty?: boolean;
  /** Text for empty data (default: "Noch keine Daten."). */
  readonly emptyText?: string;
  readonly className?: string;
  readonly children: ReactNode;
}

/** Labelled `<figure>` of fixed height around a chart, with a quiet empty state. */
export function ChartFrame({ label, height, empty = false, emptyText, className, children }: ChartFrameProps) {
  const { t } = useTranslation("common");
  return (
    <figure aria-label={label} className={clsx("w-full", className)} style={{ height }}>
      {empty ? (
        <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-line px-4 text-center text-sm text-fg-muted">
          {emptyText ?? t("charts.empty")}
        </div>
      ) : (
        children
      )}
    </figure>
  );
}
