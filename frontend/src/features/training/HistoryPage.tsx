// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, PageLayout, Spinner, useConfirm } from "../../lib/ui";
import type { WorkoutSummary } from "./api";
import { useDeleteWorkout, useWorkouts } from "./workoutApi";
import { WorkoutList } from "./WorkoutHistory";

/** Workouts loaded per page ("Mehr laden" adds another page). */
const PAGE_SIZE = 30;
/** Most workouts the API returns in one request. */
const MAX_WORKOUTS = 500;

/** All workouts, newest first, loaded page by page; each can be opened or deleted (e.g. test workouts). */
export default function HistoryPage() {
  const { t } = useTranslation("training");
  const [limit, setLimit] = useState(PAGE_SIZE);
  const workouts = useWorkouts(limit);
  const remove = useDeleteWorkout();
  const { confirm, dialog } = useConfirm();
  const items = workouts.data ?? [];
  const more = items.length >= limit && limit < MAX_WORKOUTS;

  async function deleteWorkout(workout: WorkoutSummary) {
    const ok = await confirm({
      message: t("history.deleteConfirm", { name: workout.name, day: workout.day }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(workout.id);
    }
  }

  return (
    <PageLayout title={t("history.pageTitle")} backTo="/training">
      <div className="mx-auto flex max-w-content flex-col gap-4 px-4 py-6">
        <h2 id="all-workouts" className="sr-only">
          {t("history.pageTitle")}
        </h2>
        {workouts.isPending ? <Spinner label={t("common:loading")} /> : null}
        {workouts.isSuccess && items.length === 0 ? (
          <p className="text-sm text-fg-muted">{t("history.empty")}</p>
        ) : null}
        {items.length > 0 ? (
          <WorkoutList
            items={items}
            labelledBy="all-workouts"
            onDelete={(workout) => {
              void deleteWorkout(workout);
            }}
          />
        ) : null}
        {more ? (
          <Button
            size="md"
            className="h-11 self-center"
            disabled={workouts.isFetching}
            onClick={() => {
              setLimit((value) => Math.min(value + PAGE_SIZE, MAX_WORKOUTS));
            }}
          >
            {t("history.more")}
          </Button>
        ) : null}
      </div>
      {dialog}
    </PageLayout>
  );
}
