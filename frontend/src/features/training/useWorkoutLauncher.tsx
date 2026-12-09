// SPDX-License-Identifier: AGPL-3.0-only

import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { Button, Sheet } from "../../lib/ui";
import type { Workout } from "./api";
import { useFinishWorkout, useOpenWorkout, useStartWorkout } from "./workoutApi";

/** What to train: a routine of the plan. */
export interface LaunchTarget {
  readonly routineId: string;
  readonly name: string;
}

/** Whether the open workout is the one the target would start. */
export function isRunning(open: Workout | null | undefined, target: LaunchTarget): boolean {
  return open?.routineId === target.routineId;
}

/**
 * Starts or continues workouts from the training page.
 *
 * Without an open workout the target starts at once; the same workout in progress is continued. If another
 * workout is still running (workouts of earlier days are finished by the backend), a sheet asks whether to
 * continue it or to finish it and start the target.
 *
 * @returns `launch`, the open workout and the sheet element to render.
 */
export function useWorkoutLauncher(): {
  readonly launch: (target: LaunchTarget) => void;
  readonly open: Workout | null;
  readonly pending: boolean;
  readonly sheet: ReactNode;
} {
  const { t } = useTranslation("training");
  const navigate = useNavigate();
  const openWorkout = useOpenWorkout();
  const start = useStartWorkout();
  const finish = useFinishWorkout();
  const [asking, setAsking] = useState<LaunchTarget | null>(null);
  const open = openWorkout.data ?? null;

  function goTo(workoutId: string) {
    void navigate(`/training/workout/${workoutId}`);
  }

  function startNow(target: LaunchTarget) {
    start.mutate(
      { routineId: target.routineId },
      {
        onSuccess: (workout) => {
          goTo(workout.id);
        },
      },
    );
  }

  function launch(target: LaunchTarget) {
    if (open === null) {
      startNow(target);
    } else if (isRunning(open, target)) {
      goTo(open.id);
    } else {
      setAsking(target);
    }
  }

  const targetName = asking?.name ?? "";
  const sheet =
    asking === null || open === null ? null : (
      <Sheet
        title={t("running.title", { name: open.name })}
        onClose={() => {
          setAsking(null);
        }}
      >
        <div className="flex flex-col gap-2">
          <p className="text-sm text-fg-muted">{t("running.text")}</p>
          <Button
            variant="primary"
            size="md"
            className="h-12"
            onClick={() => {
              setAsking(null);
              goTo(open.id);
            }}
          >
            {t("running.continue")}
          </Button>
          <Button
            size="md"
            className="h-12"
            disabled={finish.isPending || start.isPending}
            onClick={() => {
              const target = asking;
              finish.mutate(open.id, {
                onSuccess: () => {
                  setAsking(null);
                  startNow(target);
                },
              });
            }}
          >
            {t("running.switch", { name: targetName })}
          </Button>
          <Button
            variant="ghost"
            size="md"
            className="h-12"
            onClick={() => {
              setAsking(null);
            }}
          >
            {t("common:cancel")}
          </Button>
        </div>
      </Sheet>
    );

  return { launch, open, pending: start.isPending || finish.isPending, sheet };
}
