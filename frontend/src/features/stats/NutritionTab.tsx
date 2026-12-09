// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

import { BarSeriesChart, LineSeriesChart, Spinner } from "../../lib/ui";
import { useNutritionStats, type MicroAverage, type NutritionStats } from "./api";
import { formatDay, formatNumber, isoWeek, show } from "./format";
import { Section, Tiles } from "./Section";
import type { TabProps } from "./TrainingTab";

/** Daily points up to this range length; longer ranges show weekly averages in the kcal chart. */
const MAX_DAILY_POINTS = 120;
/** Below this share of logged days a micronutrient average is marked as uncertain. */
const UNCERTAIN_SHARE = 0.5;

/** Nutrition: kcal against budget, weekly averages, protein rate, macro split, logged days, micros, top foods. */
export function NutritionTab({ start }: TabProps) {
  const { t, i18n } = useTranslation("stats");
  const stats = useNutritionStats(start, true);

  if (stats.isPending) {
    return <Spinner label={t("common:loading")} />;
  }
  if (stats.data === undefined) {
    return <p className="text-sm text-danger">{t("error")}</p>;
  }
  const data = stats.data;
  const num = (value: number) => formatNumber(value, i18n.language);
  const pct = (value: number) => `${formatNumber(value, i18n.language)} %`;
  const weekLabel = (weekStart: string) => t("week", { week: isoWeek(weekStart) });
  const daily = data.days.length <= MAX_DAILY_POINTS;
  const weeks = data.weeks.map((week) => ({
    week: week.weekStart,
    avgKcal: week.avgKcal ?? null,
    avgKcalBudget: week.avgKcalBudget ?? null,
    protein: week.daysLogged === 0 ? null : (week.proteinGoalDays / week.daysLogged) * 100,
    logged: week.daysLogged,
  }));

  return (
    <div className="flex flex-col gap-4">
      <Tiles
        label={t("nutrition.summary")}
        tiles={[
          {
            key: "kcal",
            label: t("nutrition.avgKcal"),
            value: show(data.avgKcal, num),
            sub: show(data.avgKcalBudget, (value) => t("nutrition.budgetOf", { value: num(value) })) ?? undefined,
          },
          {
            key: "protein",
            label: t("nutrition.proteinRate"),
            value: show(data.proteinGoalRate, (value) => pct(value * 100)),
            sub: t("nutrition.proteinDays", { count: data.proteinGoalDays }),
          },
          {
            key: "logged",
            label: t("nutrition.logged"),
            value: t("nutrition.loggedOf", { logged: data.daysLogged, total: data.daysTotal }),
          },
          {
            key: "avgProtein",
            label: t("nutrition.avgProtein"),
            value: show(data.avgProtein, (value) => `${num(value)} g`),
          },
        ]}
      />

      {daily ? (
        <Section id="stats-kcal" title={t("nutrition.kcalChart")} hint={t("nutrition.kcalHint")}>
          <LineSeriesChart
            label={t("nutrition.kcalChart")}
            data={data.days.map((day) => ({
              day: day.day,
              kcal: day.logged ? day.kcal : null,
              budget: day.kcalBudget,
            }))}
            xKey="day"
            series={[
              { key: "kcal", label: t("nutrition.kcal"), mark: "line+dots" },
              { key: "budget", label: t("nutrition.budget"), dashed: true, color: "var(--halewise-text-subtle)" },
            ]}
            formatX={(day) => formatDay(day, i18n.language)}
            formatValue={num}
            emptyText={t("nutrition.empty")}
          />
        </Section>
      ) : null}

      <Section id="stats-kcal-weeks" title={t("nutrition.weekAvg")} hint={daily ? undefined : t("nutrition.kcalHint")}>
        <BarSeriesChart
          label={t("nutrition.weekAvg")}
          data={weeks}
          xKey="week"
          series={[
            { key: "avgKcal", label: t("nutrition.kcal") },
            { key: "avgKcalBudget", label: t("nutrition.budget"), color: "var(--halewise-text-subtle)" },
          ]}
          formatX={weekLabel}
          formatValue={num}
          emptyText={t("nutrition.empty")}
        />
      </Section>

      <Section id="stats-protein" title={t("nutrition.proteinChart")} hint={t("nutrition.proteinHint")}>
        <BarSeriesChart
          label={t("nutrition.proteinChart")}
          data={weeks}
          xKey="week"
          series={[{ key: "protein", label: t("nutrition.proteinRate"), color: "var(--halewise-protein)" }]}
          yDomain={[0, 100]}
          formatX={weekLabel}
          formatValue={pct}
          emptyText={t("nutrition.empty")}
        />
      </Section>

      <Section id="stats-macros" title={t("nutrition.macros")} hint={t("nutrition.macrosHint")}>
        <MacroSplitView stats={data} />
      </Section>

      <Section id="stats-logged" title={t("nutrition.loggedChart")}>
        <BarSeriesChart
          label={t("nutrition.loggedChart")}
          data={weeks}
          xKey="week"
          series={[{ key: "logged", label: t("nutrition.loggedDays") }]}
          target={{ value: 7, label: t("nutrition.allDays") }}
          yDomain={[0, 7]}
          formatX={weekLabel}
          formatValue={num}
          emptyText={t("nutrition.empty")}
        />
      </Section>

      <Section id="stats-micros" title={t("nutrition.micros")} hint={t("nutrition.microsHint")}>
        <MicroList micros={data.micros} daysLogged={data.daysLogged} />
      </Section>

      {data.topFoods.length === 0 ? null : (
        <Section id="stats-foods" title={t("nutrition.topFoods")}>
          <ol className="flex flex-col gap-1 text-sm">
            {data.topFoods.map((food) => (
              <li key={food.foodId} className="flex justify-between gap-3">
                <span className="truncate text-fg">
                  {food.name}
                  {food.brand === null || food.brand === undefined ? null : (
                    <span className="text-fg-subtle"> · {food.brand}</span>
                  )}
                </span>
                <span className="shrink-0 text-fg-muted">{t("nutrition.times", { count: food.count })}</span>
              </li>
            ))}
          </ol>
        </Section>
      )}
    </div>
  );
}

const MACROS = [
  { key: "proteinPct", label: "protein", color: "bg-protein" },
  { key: "carbsPct", label: "carbs", color: "bg-carbs" },
  { key: "fatPct", label: "fat", color: "bg-fat" },
] as const;

/** Eaten macro shares as a stacked bar, the budget's shares for comparison. */
function MacroSplitView({ stats }: { readonly stats: NutritionStats }) {
  const { t, i18n } = useTranslation("stats");
  const eaten = stats.macroSplit ?? null;
  if (eaten === null) {
    return <p className="text-sm text-fg-muted">{t("nutrition.empty")}</p>;
  }
  const budget = stats.budgetSplit ?? null;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex h-3 overflow-hidden rounded-full bg-surface" aria-hidden="true">
        {MACROS.map((macro) => (
          <div key={macro.key} className={macro.color} style={{ width: `${String(eaten[macro.key])}%` }} />
        ))}
      </div>
      <ul aria-label={t("nutrition.macros")} className="grid grid-cols-3 gap-2 text-xs">
        {MACROS.map((macro) => (
          <li key={macro.key} className="flex flex-col gap-0.5">
            <span className="flex items-center gap-1.5 text-fg-muted">
              <span className={clsx("size-2.5 rounded-sm", macro.color)} aria-hidden="true" />
              {t(`nutrition.macro.${macro.label}`)}
            </span>
            <span className="text-base text-fg">{formatNumber(eaten[macro.key], i18n.language)} %</span>
            {budget === null ? null : (
              <span className="text-[11px] text-fg-faint">
                {t("nutrition.budgetShare", { value: formatNumber(budget[macro.key], i18n.language) })}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Micronutrients in % of the DGE reference; uncertain averages (few known days) are marked. */
function MicroList({ micros, daysLogged }: { readonly micros: readonly MicroAverage[]; readonly daysLogged: number }) {
  const { t, i18n } = useTranslation("stats");
  if (micros.length === 0 || daysLogged === 0) {
    return <p className="text-sm text-fg-muted">{t("nutrition.empty")}</p>;
  }
  return (
    <ul aria-label={t("nutrition.micros")} className="flex flex-col gap-2">
      {micros.map((micro) => {
        const uncertain = micro.daysKnown < daysLogged * UNCERTAIN_SHARE;
        const bad = micro.upperLimit ? micro.pct > 100 : micro.pct < 100;
        return (
          <li key={micro.code} className="flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-2 text-[11px]">
              <span className="text-fg-muted">
                {micro.label}
                {micro.upperLimit ? <span className="text-fg-faint"> · {t("nutrition.max")}</span> : null}
              </span>
              <span className={clsx(bad && micro.upperLimit ? "text-danger" : "text-fg")}>
                {formatNumber(micro.pct, i18n.language)} %
                <span className="text-fg-faint">
                  {" "}
                  · {formatNumber(micro.avg, i18n.language, micro.avg < 10 ? 1 : 0)} {micro.unit}
                </span>
              </span>
            </div>
            <div
              role="progressbar"
              aria-label={micro.label}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(micro.pct)}
              className="h-1.5 overflow-hidden rounded-full bg-surface"
            >
              <div
                className={clsx(
                  "h-full rounded-full",
                  micro.upperLimit ? (bad ? "bg-danger" : "bg-success") : bad ? "bg-warning" : "bg-success",
                )}
                style={{ width: `${String(Math.min(micro.pct, 100))}%` }}
              />
            </div>
            {uncertain ? (
              <span className="text-[11px] text-fg-faint">
                {t("nutrition.uncertain", { known: micro.daysKnown, logged: daysLogged })}
              </span>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
