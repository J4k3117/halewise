// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { LineSeriesChart, Spinner } from "../../lib/ui";
import { useRelationStats } from "./api";
import { formatDay, formatNumber, isoWeek, show } from "./format";
import { Section, Tiles } from "./Section";
import type { TabProps } from "./TrainingTab";

/** Relations: intake against the weight trend → the actual maintenance calories. */
export function RelationsTab({ start }: TabProps) {
  const { t, i18n } = useTranslation("stats");
  const stats = useRelationStats(start, true);

  if (stats.isPending) {
    return <Spinner label={t("common:loading")} />;
  }
  if (stats.data === undefined) {
    return <p className="text-sm text-danger">{t("error")}</p>;
  }
  const data = stats.data;
  const num = (value: number) => formatNumber(value, i18n.language);
  const kg = (value: number) => formatNumber(value, i18n.language, 1);
  const maintenance = data.maintenanceKcal ?? null;
  const intake = data.avgKcal ?? null;
  const gap = maintenance === null || intake === null ? null : intake - maintenance;

  return (
    <div className="flex flex-col gap-4">
      <Tiles
        label={t("relations.summary")}
        tiles={[
          {
            key: "maintenance",
            label: t("relations.maintenance"),
            value: show(maintenance, (value) => `${num(value)} kcal`),
          },
          {
            key: "intake",
            label: t("relations.intake"),
            value: show(intake, (value) => `${num(value)} kcal`),
            sub: t("relations.days", { count: data.daysLogged }),
          },
          {
            key: "balance",
            label: t("relations.balance"),
            value: gap === null ? null : `${formatNumber(gap, i18n.language, 0, true)} kcal`,
          },
          {
            key: "change",
            label: t("relations.change"),
            value: show(data.changeKg, (value) => `${formatNumber(value, i18n.language, 1, true)} kg`),
            sub: show(data.trendDays, (count) => t("relations.inDays", { count })) ?? undefined,
          },
        ]}
      />

      <Section id="stats-maintenance" title={t("relations.weekChart")} hint={t("relations.formula")}>
        <LineSeriesChart
          label={t("relations.weekChart")}
          data={data.weeks.map((week) => ({
            week: week.weekStart,
            maintenance: week.maintenanceKcal ?? null,
            intake: week.avgKcal ?? null,
            budget: week.avgKcalBudget ?? null,
          }))}
          xKey="week"
          series={[
            { key: "maintenance", label: t("relations.maintenance"), mark: "line+dots" },
            { key: "intake", label: t("relations.intake"), color: "var(--halewise-protein)" },
            { key: "budget", label: t("relations.budget"), dashed: true, color: "var(--halewise-text-subtle)" },
          ]}
          formatX={(weekStart) => t("week", { week: isoWeek(weekStart) })}
          formatValue={num}
          emptyText={t("relations.empty")}
        />
      </Section>

      <Section id="stats-relation-trend" title={t("relations.trendChart")} hint={t("relations.trendHint")}>
        <LineSeriesChart
          label={t("relations.trendChart")}
          data={data.days.map((day) => ({ day: day.day, trend: day.trendKg ?? null }))}
          xKey="day"
          series={[{ key: "trend", label: t("relations.trend") }]}
          yDomain={["dataMin - 1", "dataMax + 1"]}
          formatX={(day) => formatDay(day, i18n.language)}
          formatValue={kg}
          emptyText={t("relations.empty")}
        />
      </Section>
    </div>
  );
}
