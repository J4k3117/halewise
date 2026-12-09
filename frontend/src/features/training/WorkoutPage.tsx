// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router";

import { Button, Icon, NumberStepper, PageLayout, Spinner, useConfirm } from "../../lib/ui";
import type { Workout, WorkoutExercise, WorkoutSet } from "./api";
import { ExercisePicker } from "./ExercisePicker";
import { formatKg, formatRange, formatSets, setNumbers } from "./format";
import { IconButton } from "./IconButton";
import { TrendIcon } from "./ProgressionBadge";
import { useWakeLock } from "./useWakeLock";
import { useAddSet, useDeleteSet, useDeleteWorkout, useFinishWorkout, useUpdateSet, useWorkout } from "./workoutApi";

/**
 * Workout in the gym: all exercises as a list, one opened at a time with big steppers for its sets. Finishing
 * counts every set; the screen stays on while training.
 */
export default function WorkoutPage() {
  const { t } = useTranslation("training");
  const { workoutId = "" } = useParams();
  const navigate = useNavigate();
  const workout = useWorkout(workoutId);
  const remove = useDeleteWorkout();
  const { confirm, dialog } = useConfirm();
  const finished = workout.data?.finishedAt !== null && workout.data?.finishedAt !== undefined;

  /** Deletes the workout after confirming: "Delete" for a finished one, "Discard" for a running one. */
  async function deleteWorkout(discard: boolean) {
    const ok = await confirm({
      message: discard ? t("workout.cancelConfirm") : t("workout.deleteConfirm"),
      confirmLabel: discard ? t("workout.cancelAction") : t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(workoutId, {
        onSuccess: () => {
          void navigate("/training");
        },
      });
    }
  }

  return (
    <PageLayout
      title={workout.data?.name ?? t("title")}
      backTo="/training"
      actions={
        workout.data === undefined || !finished ? null : (
          <IconButton
            icon="trash"
            danger
            label={t("workout.delete")}
            onClick={() => {
              void deleteWorkout(false);
            }}
          />
        )
      }
    >
      {workout.isPending ? <Spinner label={t("common:loading")} /> : null}
      {workout.isError ? <p className="px-4 py-6 text-sm text-fg-muted">{t("workout.notFound")}</p> : null}
      {workout.data === undefined ? null : (
        <WorkoutView
          key={workout.data.id}
          workout={workout.data}
          onCancel={() => {
            void deleteWorkout(true);
          }}
        />
      )}
      {dialog}
    </PageLayout>
  );
}

function WorkoutView({ workout, onCancel }: { readonly workout: Workout; readonly onCancel: () => void }) {
  const { t, i18n } = useTranslation("training");
  const navigate = useNavigate();
  const finished = workout.finishedAt !== null && workout.finishedAt !== undefined;
  const [expanded, setExpanded] = useState<number | null>(0);
  const [picking, setPicking] = useState(false);
  const addSet = useAddSet(workout.id);
  const finish = useFinishWorkout();
  useWakeLock(!finished);

  const count = workout.exercises.length;

  return (
    <div className="mx-auto flex w-full max-w-content flex-col gap-4 px-4 py-4">
      {finished ? (
        <span className="self-start rounded-full border border-line px-2 py-0.5 text-xs text-fg-muted">
          {t("workout.finished")}
        </span>
      ) : null}

      {count === 0 ? <p className="text-sm text-fg-muted">{t("workout.empty")}</p> : null}
      <ul aria-label={t("workout.exercises")} className="flex flex-col gap-2">
        {workout.exercises.map((exercise, index) => (
          <ExerciseItem
            key={exercise.position}
            workoutId={workout.id}
            exercise={exercise}
            locale={i18n.language}
            finished={finished}
            open={expanded === index}
            onToggle={() => {
              setExpanded((value) => (value === index ? null : index));
            }}
          />
        ))}
      </ul>

      <div className="flex flex-col gap-3 pt-2">
        <Button
          size="md"
          className="h-12 text-base"
          onClick={() => {
            setPicking(true);
          }}
        >
          <Icon name="dumbbell" size={18} />
          {t("workout.addExercise")}
        </Button>
        {finished ? (
          <Link
            to="/training"
            className="inline-flex h-14 items-center justify-center rounded-lg bg-accent text-base font-medium text-on-accent"
          >
            {t("workout.done")}
          </Link>
        ) : (
          <div className="grid grid-cols-[1fr_2fr] gap-3">
            <Button size="md" className="h-14 text-base" onClick={onCancel}>
              {t("workout.cancel")}
            </Button>
            <Button
              variant="primary"
              size="md"
              className="h-14 text-base"
              disabled={finish.isPending}
              onClick={() => {
                finish.mutate(workout.id, {
                  onSuccess: () => {
                    void navigate("/training");
                  },
                });
              }}
            >
              <Icon name="flag" size={18} />
              {t("workout.finish")}
            </Button>
          </div>
        )}
      </div>

      {picking ? (
        <ExercisePicker
          onPick={(exercise) => {
            setPicking(false);
            const existing = workout.exercises.findIndex((item) => item.exerciseId === exercise.id);
            if (existing !== -1) {
              setExpanded(existing);
              return;
            }
            addSet.mutate(
              { exerciseId: exercise.id },
              {
                onSuccess: () => {
                  setExpanded(count);
                },
              },
            );
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </div>
  );
}

function ExerciseItem({
  workoutId,
  exercise,
  locale,
  finished,
  open,
  onToggle,
}: {
  readonly workoutId: string;
  readonly exercise: WorkoutExercise;
  readonly locale: string;
  readonly finished: boolean;
  readonly open: boolean;
  readonly onToggle: () => void;
}) {
  const { t } = useTranslation("training");
  const addSet = useAddSet(workoutId);
  const update = useUpdateSet(workoutId);
  const suggestion = exercise.progression?.suggestedWeightKg ?? null;
  const pending =
    suggestion === null ? [] : exercise.sets.filter((item) => !item.warmup && item.weightKg !== suggestion);
  const target =
    exercise.targetSets !== null &&
    exercise.targetSets !== undefined &&
    exercise.repMin !== null &&
    exercise.repMin !== undefined
      ? t("workout.target", {
          sets: exercise.targetSets,
          reps: formatRange(exercise.repMin, exercise.repMax ?? exercise.repMin),
        })
      : null;
  const last = exercise.last;
  const numbers = setNumbers(exercise.sets);
  const panelId = `exercise-panel-${String(exercise.position)}`;

  return (
    <li className={clsx("rounded-xl border bg-panel", open ? "border-accent" : "border-line")}>
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={onToggle}
          className="flex min-h-16 w-full items-center gap-3 rounded-xl px-4 py-3 text-left hover:bg-accent-hover"
        >
          <span className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="flex items-center gap-1.5">
              <span className="truncate text-lg text-fg">{exercise.exerciseName}</span>
              <TrendIcon progression={exercise.progression} />
            </span>
            <span className="truncate text-xs text-fg-muted">
              {[
                exercise.primaryGroup ? t(`groups.${exercise.primaryGroup}`) : null,
                target,
                t("workout.setCount", { count: exercise.sets.filter((item) => !item.warmup).length }),
              ]
                .filter((part) => part !== null)
                .join(" · ")}
            </span>
            <span className="truncate text-xs text-fg-subtle" data-testid="last-time">
              {last === null || last === undefined
                ? t("workout.lastNone")
                : t("workout.last", { summary: formatSets(last.sets, locale) })}
            </span>
            {suggestion === null ? null : (
              <span className="truncate text-xs text-accent">
                {t("progression.suggest", { weight: formatKg(suggestion, locale) })}
              </span>
            )}
          </span>
          <Icon name={open ? "chevron-up" : "chevron-down"} size={20} className="shrink-0 text-fg-muted" />
        </button>
      </h2>
      {open ? (
        <div id={panelId} className="flex flex-col gap-3 px-3 pb-3">
          {suggestion === null || finished || pending.length === 0 ? null : (
            <Button
              variant="primary"
              size="md"
              className="h-11"
              onClick={() => {
                for (const item of pending) {
                  update.mutate({ setId: item.id, weightKg: suggestion });
                }
              }}
            >
              <Icon name="trending-up" size={16} />
              {t("progression.apply", { weight: formatKg(suggestion, locale) })}
            </Button>
          )}
          <ul aria-label={t("workout.sets")} className="flex flex-col gap-2">
            {exercise.sets.map((item, position) => {
              const number = numbers[position] ?? 0;
              return (
                <SetRow
                  key={item.id}
                  workoutId={workoutId}
                  item={item}
                  label={item.warmup ? t("workout.warmup") : t("workout.set", { n: number })}
                  showWeight={exercise.kind !== "reps"}
                  locale={locale}
                />
              );
            })}
          </ul>
          <Button
            size="md"
            className="h-12 text-base"
            disabled={addSet.isPending}
            onClick={() => {
              addSet.mutate({ exerciseId: exercise.exerciseId });
            }}
          >
            <Icon name="plus" size={18} />
            {t("workout.addSet")}
          </Button>
        </div>
      ) : null}
    </li>
  );
}

function SetRow({
  workoutId,
  item,
  label,
  showWeight,
  locale,
}: {
  readonly workoutId: string;
  readonly item: WorkoutSet;
  readonly label: string;
  readonly showWeight: boolean;
  readonly locale: string;
}) {
  const { t } = useTranslation("training");
  const update = useUpdateSet(workoutId);
  const remove = useDeleteSet(workoutId);

  return (
    <li className="flex flex-col gap-2 rounded-xl border border-line bg-main p-3">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 text-sm text-fg">{label}</span>
        <button
          type="button"
          aria-pressed={item.warmup}
          onClick={() => {
            update.mutate({ setId: item.id, warmup: !item.warmup });
          }}
          className="h-9 rounded-lg border border-line px-2 text-[11px] text-fg-muted aria-pressed:border-accent aria-pressed:text-fg"
        >
          {t("workout.warmupToggle", { set: label })}
        </button>
        <IconButton
          icon="trash"
          danger
          label={t("workout.removeSet", { set: label })}
          onClick={() => {
            remove.mutate(item.id);
          }}
        />
      </div>
      <div className={clsx("grid gap-2", showWeight ? "grid-cols-2" : "grid-cols-1")}>
        {showWeight ? (
          <NumberStepper
            label={`${t("workout.weight")} – ${label}`}
            value={item.weightKg}
            step={2.5}
            decimals={2}
            max={1000}
            unit="kg"
            locale={locale}
            onChange={(value) => {
              update.mutate({ setId: item.id, weightKg: value });
            }}
          />
        ) : null}
        <NumberStepper
          label={`${t("workout.reps")} – ${label}`}
          value={item.reps}
          max={1000}
          unit={t("workout.repsUnit")}
          locale={locale}
          onChange={(value) => {
            update.mutate({ setId: item.id, reps: value });
          }}
        />
      </div>
    </li>
  );
}
