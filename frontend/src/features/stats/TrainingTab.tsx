// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { BarSeriesChart, LineSeriesChart, Spinner, StatusHeatmap } from "../../lib/ui";
import {
  useActivePlan,
  useExerciseStats,
  usePlanVolume,
  useTrainedExercises,
  useWeeklyTraining,
  type ExerciseStats,
  type MuscleGroup,
  type VolumeAnalysis,
} from "./api";
import { formatDay, formatNumber, isoWeek, weeksInRange } from "./format";
import { Section, Tiles } from "./Section";
import { buildVolume, trimLeadingEmptyWeeks } from "./volume";

/** Props of the statistics tabs. */
export interface TabProps {
  /** First day of the range, `null` = everything. */
  readonly start: string | null;
  /** The user's today. */
  readonly today: string;
}

/** Training: workouts and tonnage per week, sets per muscle group × week, plan adherence, exercise history. */
export function TrainingTab({ start, today }: TabProps) {
  const { t, i18n } = useTranslation("stats");
  const weekly = useWeeklyTraining(weeksInRange(start, today), true);
  const plan = useActivePlan(true);
  const volume = usePlanVolume(plan.data?.id ?? null);

  if (weekly.isPending || plan.isPending || ((plan.data ?? null) !== null && volume.isPending)) {
    return <Spinner label={t("common:loading")} />;
  }
  if (weekly.data === undefined) {
    return <p className="text-sm text-danger">{t("error")}</p>;
  }

  const weeks = start === null ? trimLeadingEmptyWeeks(weekly.data) : weekly.data;
  const analysis = volume.data ?? null;
  const overview = buildVolume(weeks, analysis, (group) => t(`groups.${group}`));
  const weekLabel = (weekStart: string) => t("week", { week: isoWeek(weekStart) });
  const rows = weeks.map((week, index) => ({
    week: week.weekStart,
    workouts: week.workouts,
    tonnage: week.tonnageKg,
    adherence: overview.adherence[index]?.pct ?? null,
  }));
  const workouts = weeks.reduce((sum, week) => sum + week.workouts, 0);
  const tonnage = weeks.reduce((sum, week) => sum + week.tonnageKg, 0);
  const routines = plan.data?.routines.length ?? 0;
  const kg = (value: number) => formatNumber(value, i18n.language);
  const pct = (value: number) => `${formatNumber(value, i18n.language)} %`;

  return (
    <div className="flex flex-col gap-4">
      <Tiles
        label={t("training.summary")}
        tiles={[
          { key: "workouts", label: t("training.workouts"), value: formatNumber(workouts, i18n.language) },
          {
            key: "perWeek",
            label: t("training.perWeek"),
            value: weeks.length === 0 ? null : formatNumber(workouts / weeks.length, i18n.language, 1),
            sub: routines > 0 ? t("training.planned", { count: routines }) : undefined,
          },
          { key: "tonnage", label: t("training.tonnage"), value: `${kg(tonnage)} kg` },
          {
            key: "adherence",
            label: t("training.adherence"),
            value: overview.adherenceTotal === null ? null : pct(overview.adherenceTotal),
          },
        ]}
      />

      <Section id="stats-workouts" title={t("training.workoutsChart")}>
        <BarSeriesChart
          label={t("training.workoutsChart")}
          data={rows}
          xKey="week"
          series={[{ key: "workouts", label: t("training.workouts") }]}
          target={routines > 0 ? { value: routines, label: t("training.plan") } : undefined}
          formatX={weekLabel}
          formatValue={(value) => formatNumber(value, i18n.language)}
          emptyText={t("training.empty")}
        />
      </Section>

      <Section id="stats-tonnage" title={t("training.tonnageChart")} hint={t("training.tonnageHint")}>
        <BarSeriesChart
          label={t("training.tonnageChart")}
          data={rows}
          xKey="week"
          series={[{ key: "tonnage", label: t("training.tonnage") }]}
          formatX={weekLabel}
          formatValue={kg}
          emptyText={t("training.empty")}
        />
      </Section>

      <Section
        id="stats-heatmap"
        title={t("training.heatmap")}
        plain
        hint={analysis === null ? t("training.heatmapNoPlan") : t("training.heatmapHint")}
      >
        <StatusHeatmap
          label={t("training.heatmap")}
          rows={overview.rows.map((row) => ({
            ...row,
            label: row.band === null ? row.label : `${row.label} ${bandText(row.band.min, row.band.max)}`,
          }))}
          columns={weeks.map((week) => ({ id: week.weekStart, label: String(isoWeek(week.weekStart)) }))}
          formatValue={(value) => formatNumber(value, i18n.language, Number.isInteger(value) ? 0 : 1)}
          emptyText={t("training.empty")}
        />
      </Section>

      {analysis === null ? null : (
        <Section id="stats-adherence" title={t("training.adherence")} hint={t("training.adherenceHint")}>
          <BarSeriesChart
            label={t("training.adherenceChart")}
            data={rows}
            xKey="week"
            series={[{ key: "adherence", label: t("training.adherenceShort") }]}
            yDomain={[0, 100]}
            formatX={weekLabel}
            formatValue={pct}
          />
          <CurrentWeek analysis={analysis} label={(group) => t(`groups.${group}`)} />
        </Section>
      )}

      <ExerciseHistory start={start} />
    </div>
  );
}

/** "(10–20)" for a target band. */
function bandText(min: number | null, max: number | null): string {
  return `(${min === null ? "0" : String(min)}–${max === null ? "∞" : String(max)})`;
}

const DONE_TEXT: Readonly<Record<string, string>> = {
  low: "text-warning",
  optimal: "text-success",
  high: "text-danger",
};

/** Sets done this week against the plan, per muscle group. */
function CurrentWeek({
  analysis,
  label,
}: {
  readonly analysis: VolumeAnalysis;
  readonly label: (group: MuscleGroup) => string;
}) {
  const { t, i18n } = useTranslation("stats");
  const groups = analysis.groups.filter((item) => item.doneSets !== null && item.doneSets !== undefined);
  if (groups.length === 0) {
    return null;
  }
  return (
    <div className="flex flex-col gap-1.5">
      <h3 id="stats-current-week" className="text-xs text-fg-muted">
        {t("training.thisWeek")}
      </h3>
      <ul aria-labelledby="stats-current-week" className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
        {groups.map((item) => (
          <li key={item.group} className="flex justify-between gap-2">
            <span className="truncate text-fg-muted">{label(item.group)}</span>
            <span className={clsx(DONE_TEXT[item.doneRating ?? ""] ?? "text-fg")}>
              {t("training.doneOf", {
                done: formatNumber(item.doneSets ?? 0, i18n.language, Number.isInteger(item.doneSets) ? 0 : 1),
                planned: formatNumber(item.sets, i18n.language, Number.isInteger(item.sets) ? 0 : 1),
              })}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Picker and chart of one exercise: estimated 1RM and best set over time, all-time records. */
function ExerciseHistory({ start }: { readonly start: string | null }) {
  const { t } = useTranslation("stats");
  const trained = useTrainedExercises(true);
  const [chosen, setChosen] = useState<string | null>(null);
  const exerciseId = chosen ?? trained.data?.[0]?.exerciseId ?? null;
  const stats = useExerciseStats(exerciseId);

  return (
    <Section id="stats-exercise" title={t("training.exercise")}>
      {trained.isPending ? <Spinner label={t("common:loading")} /> : null}
      {trained.data?.length === 0 ? <p className="text-sm text-fg-muted">{t("training.noExercises")}</p> : null}
      {trained.data === undefined || trained.data.length === 0 ? null : (
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          {t("training.pick")}
          <select
            value={exerciseId ?? ""}
            onChange={(event) => {
              setChosen(event.target.value);
            }}
            className="h-11 rounded-lg border border-line bg-main px-3 text-sm text-fg"
          >
            {trained.data.map((item) => (
              <option key={item.exerciseId} value={item.exerciseId}>
                {item.exerciseName}
              </option>
            ))}
          </select>
        </label>
      )}
      {stats.data === undefined ? null : <ExerciseChart stats={stats.data} start={start} />}
    </Section>
  );
}

function ExerciseChart({ stats, start }: { readonly stats: ExerciseStats; readonly start: string | null }) {
  const { t, i18n } = useTranslation("stats");
  const kg = (value: number) => `${formatNumber(value, i18n.language, Number.isInteger(value) ? 0 : 1)} kg`;
  const points = stats.points.filter((point) => start === null || point.day >= start);
  const records = [
    { key: "oneRm", record: stats.best1Rm },
    { key: "volume", record: stats.bestVolume },
    { key: "heaviest", record: stats.heaviest },
  ] as const;
  return (
    <div className="flex flex-col gap-3">
      <ul aria-label={t("training.records")} className="grid grid-cols-3 gap-2">
        {records.map(({ key, record }) => (
          <li key={key} className="flex flex-col gap-0.5 rounded-xl border border-line p-2.5">
            <span className="text-[11px] text-fg-muted">{t(`training.record.${key}`)}</span>
            <span className="text-base text-fg">
              {record === null || record === undefined ? "–" : kg(record.value)}
            </span>
            {record === null || record === undefined ? null : (
              <span className="text-[11px] text-fg-faint">{formatDay(record.day, i18n.language)}</span>
            )}
          </li>
        ))}
      </ul>
      <LineSeriesChart
        label={t("training.historyChart", { name: stats.exerciseName })}
        data={points.map((point) => ({ day: point.day, oneRm: point.estimated1RmKg, best: point.bestWeightKg }))}
        xKey="day"
        series={[
          { key: "oneRm", label: t("training.oneRm") },
          { key: "best", label: t("training.bestSet"), mark: "line+dots", color: "var(--halewise-text-subtle)" },
        ]}
        yDomain={["dataMin - 5", "dataMax + 5"]}
        formatX={(day) => formatDay(day, i18n.language)}
        formatValue={kg}
        emptyText={t("training.noPoints")}
      />
    </div>
  );
}
