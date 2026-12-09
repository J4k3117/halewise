// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon, PageLayout, Spinner } from "../../lib/ui";
import { useDeleteWeight, useTrend, useWeeklyRate, useWeights } from "./api";
import { BodyFatCard } from "./BodyFatCard";
import { formatKg, formatPct, formatRate, isoDaysAgo } from "./format";
import { ProgressPhotos } from "./ProgressPhotos";
import { TrendChart } from "./TrendChart";
import { WeightImportButton } from "./WeightImportButton";
import { WeightForm } from "./WeightForm";

/** Ranges the user can pick (days back). */
const RANGES = [30, 90, 365] as const;

/** Body weight: quick entry, trend weight, chart and the list of measurements. */
export default function BodyPage() {
  const { t, i18n } = useTranslation("body");
  const [range, setRange] = useState<(typeof RANGES)[number]>(30);
  const from = isoDaysAgo(new Date(), range);
  const weights = useWeights(from);
  const trend = useTrend(from);
  const remove = useDeleteWeight();
  const rate = useWeeklyRate();
  const weeklyRate = rate.data?.weeklyRateKg;
  const outliers = new Set((trend.data ?? []).filter((point) => point.outlier).map((point) => point.day));
  const latest = trend.data?.at(-1);
  const first = trend.data?.[0];
  const change = latest !== undefined && first !== undefined ? latest.trendKg - first.trendKg : null;

  return (
    <PageLayout title={t("title")}>
      <div className="mx-auto flex max-w-content flex-col gap-6 px-4 py-6">
        <section className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs text-fg-muted">{t("trend")}</p>
            <p className="text-3xl text-fg" data-testid="trend-weight">
              {latest === undefined ? "–" : `${formatKg(latest.trendKg, i18n.language)} kg`}
            </p>
            {weeklyRate === null || weeklyRate === undefined ? null : (
              <p className="text-sm text-fg" data-testid="weekly-rate">
                {t("rate", {
                  rate: formatRate(weeklyRate, i18n.language),
                  days: rate.data?.days ?? 14,
                })}
              </p>
            )}
            {change === null ? null : (
              <p className="text-xs text-fg-subtle">
                {t("change", { change: formatKg(change, i18n.language), days: range })}
              </p>
            )}
          </div>
          <WeightForm />
        </section>

        <div role="group" aria-label={t("range.label")} className="flex gap-1">
          {RANGES.map((days) => (
            <button
              key={days}
              type="button"
              aria-pressed={range === days}
              onClick={() => {
                setRange(days);
              }}
              className="rounded-md px-2.5 py-1 text-xs text-fg-muted aria-pressed:bg-accent-active aria-pressed:text-fg"
            >
              {t("range.days", { count: days })}
            </button>
          ))}
        </div>

        {trend.isPending ? <Spinner label={t("common:loading")} /> : null}
        {trend.data !== undefined && trend.data.length > 0 ? <TrendChart points={trend.data} /> : null}
        {trend.data?.length === 0 ? <p className="text-sm text-fg-muted">{t("empty")}</p> : null}
        {trend.data === undefined ? null : <BodyFatCard points={trend.data} days={range} />}

        <section>
          <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
            <h2 id="weights-heading" className="text-xs text-fg-muted">
              {t("list.title")}
            </h2>
            <WeightImportButton />
          </div>
          <ul aria-labelledby="weights-heading" className="divide-y divide-line rounded-lg border border-line">
            {[...(weights.data ?? [])].reverse().map((item) => (
              <li key={item.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="w-24 text-fg-muted">{item.day}</span>
                <span className="flex flex-1 items-center gap-2 text-fg">
                  {formatKg(item.weightKg, i18n.language)} kg
                  {outliers.has(item.day) ? (
                    <span
                      title={t("list.outlierHint")}
                      className="flex items-center gap-1 rounded-full border border-warning px-1.5 text-[10px] text-warning"
                    >
                      <Icon name="triangle-alert" size={10} />
                      {t("list.outlier")}
                    </span>
                  ) : null}
                  {item.bodyFatPct === null || item.bodyFatPct === undefined ? null : (
                    <span title={t("bodyFat.hint")} className="text-[11px] text-fg-faint">
                      {t("list.bodyFat", { value: formatPct(item.bodyFatPct, i18n.language) })}
                    </span>
                  )}
                </span>
                <span className="text-[11px] text-fg-faint">{t(`source.${item.source}`)}</span>
                <button
                  type="button"
                  aria-label={t("list.delete", { day: item.day })}
                  onClick={() => {
                    remove.mutate(item.id);
                  }}
                  className="grid size-7 place-items-center rounded text-fg-subtle hover:bg-accent-hover hover:text-danger"
                >
                  <Icon name="trash" size={14} />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <ProgressPhotos />
      </div>
    </PageLayout>
  );
}
