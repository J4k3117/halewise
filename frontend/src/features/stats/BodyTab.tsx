// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { BarSeriesChart, Icon, LineSeriesChart, Spinner } from "../../lib/ui";
import { useBodyPhotos, useBodyStats, type BodyStats } from "./api";
import { formatDay, formatNumber, isoWeek, show } from "./format";
import { photoDays, photoUrl } from "./photos";
import { Section, Tiles } from "./Section";
import type { TabProps } from "./TrainingTab";

/** Most photo days shown in the timeline (newest first); the weight page has all of them. */
const MAX_PHOTO_DAYS = 12;

/** Body: long-term trend, rate per week, photo timeline, body fat range from photos and the scale's trend. */
export function BodyTab({ start }: TabProps) {
  const { t, i18n } = useTranslation("stats");
  const stats = useBodyStats(start, true);

  if (stats.isPending) {
    return <Spinner label={t("common:loading")} />;
  }
  if (stats.data === undefined) {
    return <p className="text-sm text-danger">{t("error")}</p>;
  }
  const data = stats.data;
  const kg = (value: number) => formatNumber(value, i18n.language, 1);
  const rate = (value: number) => formatNumber(value, i18n.language, 2, true);
  const weekLabel = (weekStart: string) => t("week", { week: isoWeek(weekStart) });

  return (
    <div className="flex flex-col gap-4">
      <Tiles
        label={t("body.summary")}
        tiles={[
          { key: "trend", label: t("body.trend"), value: show(data.endKg, (value) => `${kg(value)} kg`) },
          {
            key: "change",
            label: t("body.change"),
            value: show(data.changeKg, (value) => `${formatNumber(value, i18n.language, 1, true)} kg`),
            sub: show(data.startKg, (value) => t("body.from", { value: kg(value) })) ?? undefined,
          },
          {
            key: "rate",
            label: t("body.rate"),
            value: show(data.rateKgWeek, (value) => t("body.perWeek", { value: rate(value) })),
          },
          { key: "measurements", label: t("body.measurements"), value: formatNumber(data.measurements, i18n.language) },
        ]}
      />

      <Section id="stats-weight" title={t("body.trendChart")} hint={t("body.trendHint")}>
        <LineSeriesChart
          label={t("body.trendChart")}
          data={data.days.map((day) => ({ day: day.day, scale: day.scaleKg, trend: day.trendKg }))}
          xKey="day"
          series={[
            { key: "trend", label: t("body.trend") },
            { key: "scale", label: t("body.scale"), mark: "dots", color: "var(--halewise-text-subtle)" },
          ]}
          yDomain={["dataMin - 1", "dataMax + 1"]}
          formatX={(day) => formatDay(day, i18n.language)}
          formatValue={kg}
          emptyText={t("body.empty")}
        />
      </Section>

      <Section id="stats-rate" title={t("body.rateChart")} hint={t("body.rateHint")}>
        <BarSeriesChart
          label={t("body.rateChart")}
          data={data.weeks.map((week) => ({ week: week.weekStart, rate: week.rateKgWeek ?? null }))}
          xKey="week"
          series={[{ key: "rate", label: t("body.rate") }]}
          yDomain={["auto", "auto"]}
          formatX={weekLabel}
          formatValue={rate}
          emptyText={t("body.empty")}
        />
      </Section>

      <BodyFat stats={data} />

      <PhotoStrip start={start} />
    </div>
  );
}

/** Body fat: the range estimated from the photos as a band, the scale's body fat trend as a grey line. */
function BodyFat({ stats }: { readonly stats: BodyStats }) {
  const { t, i18n } = useTranslation("stats");
  const byDay = new Map<string, { day: string; low?: number; high?: number; scale?: number }>();
  for (const day of stats.days) {
    const scale = day.bodyFatTrendPct ?? null;
    if (scale !== null) {
      byDay.set(day.day, { day: day.day, scale });
    }
  }
  for (const item of stats.photoAssessments ?? []) {
    const low = item.bodyFatFromPct ?? null;
    const high = item.bodyFatToPct ?? null;
    if (low !== null && high !== null) {
      const row = byDay.get(item.day) ?? { day: item.day };
      byDay.set(item.day, { ...row, low, high });
    }
  }
  const rows = [...byDay.values()].sort((a, b) => a.day.localeCompare(b.day));
  const pct = (value: number) => `${formatNumber(value, i18n.language, 1)} %`;
  const hasPhotos = rows.some((row) => row.low !== undefined);

  return (
    <Section
      id="stats-bodyfat"
      title={t("body.bodyFat")}
      hint={
        <>
          {t("body.scaleHint")}
          {hasPhotos ? null : <> {t("body.photoHint")}</>}
        </>
      }
    >
      <LineSeriesChart
        label={t("body.bodyFat")}
        data={rows}
        xKey="day"
        series={[{ key: "scale", label: t("body.scaleFat"), color: "var(--halewise-text-subtle)" }]}
        band={{ lowKey: "low", highKey: "high", label: t("body.photoFat") }}
        legend
        yDomain={["dataMin - 1", "dataMax + 1"]}
        formatX={(day) => formatDay(day, i18n.language)}
        formatValue={pct}
        emptyText={t("body.bodyFatEmpty")}
      />
    </Section>
  );
}

/** Light photo timeline: one picture per photo day (front preferred), newest first; details on the weight page. */
function PhotoStrip({ start }: { readonly start: string | null }) {
  const { t, i18n } = useTranslation("stats");
  const photos = useBodyPhotos(start, true);
  const days = photoDays(photos.data ?? []).slice(0, MAX_PHOTO_DAYS);

  return (
    <Section
      id="stats-photos"
      title={t("body.photos")}
      actions={
        <Link
          to="/weight"
          className="flex min-h-10 items-center gap-1 rounded-lg px-2 text-xs text-fg-muted hover:bg-accent-hover hover:text-fg"
        >
          {t("body.allPhotos")}
          <Icon name="chevron-right" size={14} />
        </Link>
      }
    >
      {photos.isPending ? <Spinner label={t("common:loading")} /> : null}
      {photos.data !== undefined && days.length === 0 ? (
        <p className="text-sm text-fg-muted">{t("body.noPhotos")}</p>
      ) : null}
      {days.length === 0 ? null : (
        <ul aria-label={t("body.photos")} className="-mx-1 flex snap-x gap-2 overflow-x-auto px-1 pb-1">
          {days.map((photo) => (
            <li key={photo.day} className="w-24 shrink-0 snap-start">
              <img
                src={photoUrl(photo.id)}
                alt={t("body.photoAlt", { day: formatDay(photo.day, i18n.language) })}
                loading="lazy"
                className="aspect-[3/4] w-full rounded-md bg-black object-cover"
              />
              <p className="mt-1 text-center text-[11px] text-fg-subtle">{formatDay(photo.day, i18n.language)}</p>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
