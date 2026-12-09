// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Icon } from "../../lib/ui";
import type { WorkoutSummary } from "./api";
import { IconButton } from "./IconButton";
import { useWorkouts } from "./workoutApi";

/** The most recent workouts; a tap opens one to look at or correct it, "Alle anzeigen" opens the history. */
export function WorkoutHistory() {
  const { t } = useTranslation("training");
  const workouts = useWorkouts();
  const items = workouts.data ?? [];
  if (items.length === 0) {
    return null;
  }
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h3 id="history-heading" className="text-xs text-fg-muted">
          {t("history.title")}
        </h3>
        <Link
          to="/training/history"
          className="flex min-h-11 items-center gap-1 rounded-lg px-2 text-xs text-fg-muted hover:bg-accent-hover hover:text-fg"
        >
          {t("history.all")}
          <Icon name="chevron-right" size={14} />
        </Link>
      </div>
      <WorkoutList items={items} labelledBy="history-heading" />
    </section>
  );
}

/** Workouts as a list of links; with `onDelete` every row gets a trash button. */
export function WorkoutList({
  items,
  labelledBy,
  onDelete,
}: {
  readonly items: readonly WorkoutSummary[];
  readonly labelledBy: string;
  readonly onDelete?: (workout: WorkoutSummary) => void;
}) {
  const { t } = useTranslation("training");
  return (
    <ul aria-labelledby={labelledBy} className="divide-y divide-line rounded-xl border border-line">
      {items.map((workout) => (
        <li key={workout.id} className="flex items-center gap-1 pr-1">
          <Link
            to={`/training/workout/${workout.id}`}
            aria-label={t("history.open", { name: workout.name, day: workout.day })}
            className="flex min-h-12 min-w-0 flex-1 items-center gap-3 px-3 py-2 text-sm hover:bg-accent-hover"
          >
            <span className="w-24 shrink-0 text-fg-muted">{workout.day}</span>
            <span className="min-w-0 flex-1 truncate text-fg">{workout.name}</span>
            <span className="shrink-0 text-[11px] text-fg-faint">
              {workout.finishedAt === null || workout.finishedAt === undefined
                ? t("history.running")
                : t("history.sets", { count: workout.doneSets })}
            </span>
            {onDelete === undefined ? <Icon name="chevron-right" size={16} className="text-fg-muted" /> : null}
          </Link>
          {onDelete === undefined ? null : (
            <IconButton
              icon="trash"
              danger
              label={t("history.delete", { name: workout.name, day: workout.day })}
              onClick={() => {
                onDelete(workout);
              }}
            />
          )}
        </li>
      ))}
    </ul>
  );
}
