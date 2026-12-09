// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Spinner } from "../../lib/ui";
import { useWeek, type MuscleVolume } from "./api";
import { Card } from "./Card";

/** Days of a week (the goals count against the whole week). */
const WEEK_DAYS = 7;

/** One number of the week, e.g. "3/4 Trainings". */
function Stat({ label, value, testId }: { readonly label: string; readonly value: string; readonly testId: string }) {
  return (
    <div className="rounded-xl bg-main px-3 py-2" data-testid={testId}>
      <dt className="text-[11px] text-fg-muted">{label}</dt>
      <dd className="text-lg text-fg">{value}</dd>
    </div>
  );
}

/** Muscle groups below or above their target as small chips. */
function Groups({
  label,
  groups,
  tone,
}: {
  readonly label: string;
  readonly groups: MuscleVolume[];
  readonly tone: string;
}) {
  if (groups.length === 0) {
    return null;
  }
  return (
    <div className="flex flex-col gap-1">
      <p className="text-[11px] text-fg-muted">{label}</p>
      <ul aria-label={label} className="flex flex-wrap gap-1.5">
        {groups.map((group) => (
          <li key={group.group} className={`rounded-full border border-line px-2.5 py-1 text-xs ${tone}`}>
            {group.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** "Konstanz der Woche": workouts done/planned, days with food logged, protein goal days, groups off target. */
export function WeekCard() {
  const { t } = useTranslation("home");
  const week = useWeek();
  if (week.isPending) {
    return <Spinner label={t("common:loading")} />;
  }
  const data = week.data;
  const training = data?.training ?? null;
  const nutrition = data?.nutrition ?? null;
  if (training === null && nutrition === null) {
    return null;
  }
  const low = training?.volume.filter((group) => group.status === "low") ?? [];
  const high = training?.volume.filter((group) => group.status === "high") ?? [];

  return (
    <Card id="home-week" title={t("week.title")} icon="list-checks">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {training === null ? null : (
          <Stat
            testId="home-week-workouts"
            label={t("week.workouts")}
            value={
              (training.planned ?? null) === null
                ? String(training.workouts)
                : t("week.ofTotal", { value: training.workouts, total: training.planned })
            }
          />
        )}
        {nutrition === null ? null : (
          <>
            <Stat
              testId="home-week-logged"
              label={t("week.logged")}
              value={t("week.ofTotal", { value: nutrition.daysLogged, total: WEEK_DAYS })}
            />
            <Stat
              testId="home-week-protein"
              label={t("week.protein")}
              value={t("week.ofTotal", { value: nutrition.proteinGoalDays, total: WEEK_DAYS })}
            />
          </>
        )}
      </dl>
      {training === null ? null : (
        <div className="mt-3 flex flex-col gap-2">
          <Groups label={t("week.low")} groups={low} tone="text-warning" />
          <Groups label={t("week.high")} groups={high} tone="text-danger" />
          {low.length === 0 && high.length === 0 ? (
            <p className="text-xs text-success">{t("week.allOnTarget")}</p>
          ) : null}
        </div>
      )}
    </Card>
  );
}
