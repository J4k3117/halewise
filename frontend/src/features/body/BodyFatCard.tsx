// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Icon, Sparkline } from "../../lib/ui";
import type { TrendPoint } from "./api";
import { formatPct } from "./format";

/** Props of {@link BodyFatCard}. */
export interface BodyFatCardProps {
  /** Trend points of the selected range (oldest first). */
  readonly points: readonly TrendPoint[];
  /** Length of the range in days (for the change text). */
  readonly days: number;
}

/**
 * The scale's body fat estimate, deliberately low-key: only the smoothed trend, a sparkline and the hint that single
 * values are unreliable. Renders nothing without a body fat estimate in the range.
 */
export function BodyFatCard({ points, days }: BodyFatCardProps) {
  const { t, i18n } = useTranslation("body");
  const trend = points.flatMap((point) =>
    point.bodyFatTrendPct === null || point.bodyFatTrendPct === undefined ? [] : [point.bodyFatTrendPct],
  );
  const latest = trend.at(-1);
  const first = trend[0];
  if (latest === undefined || first === undefined) {
    return null;
  }
  return (
    <section aria-labelledby="body-fat-heading" className="rounded-lg border border-line px-3 py-2">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 id="body-fat-heading" className="text-xs text-fg-muted">
            {t("bodyFat.title")}
          </h2>
          <p className="text-base text-fg-muted" data-testid="body-fat-trend">
            {t("bodyFat.trend", { value: formatPct(latest, i18n.language) })}
          </p>
          {trend.length > 1 ? (
            <p className="text-[11px] text-fg-subtle">
              {t("bodyFat.change", { change: formatPct(latest - first, i18n.language, true), days })}
            </p>
          ) : null}
        </div>
        <Sparkline
          label={t("bodyFat.chart")}
          values={points.map((point) => point.bodyFatTrendPct ?? null)}
          color="var(--halewise-text-subtle)"
          fill={false}
          height={36}
          className="max-w-32"
        />
      </div>
      <p className="mt-1 flex items-center gap-1 text-[11px] text-fg-faint">
        <Icon name="circle-alert" size={11} />
        {t("bodyFat.hint")}
      </p>
    </section>
  );
}
