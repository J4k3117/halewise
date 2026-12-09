// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams } from "react-router";

import { Button, Icon, NumberStepper, PageLayout, Spinner, useConfirm } from "../../lib/ui";
import {
  moveItem,
  useAddRoutineExercise,
  useDeleteRoutine,
  useExercisesByIds,
  useRemoveRoutineExercise,
  useRenameRoutine,
  useReorderRoutineExercises,
  useRoutine,
  useRoutineVolume,
  useUpdateRoutineExercise,
  type Exercise,
  type Routine,
  type RoutineExercise,
} from "./api";
import { ExerciseEditSheet } from "./ExerciseEditForm";
import { ExercisePicker } from "./ExercisePicker";
import { formatKg } from "./format";
import { IconButton } from "./IconButton";
import { NameForm } from "./NameForm";
import { TrendIcon } from "./ProgressionBadge";
import { VolumePanel } from "./VolumePanel";

/** Routine editor: exercises with sets and repetition range, order, add via the two-step picker. */
export default function RoutinePage() {
  const { t } = useTranslation("training");
  const { routineId = "" } = useParams();
  const routine = useRoutine(routineId);

  return (
    <PageLayout title={routine.data?.name ?? t("title")} backTo="/training">
      <div className="mx-auto flex max-w-content flex-col gap-5 px-4 py-6">
        {routine.isPending ? <Spinner label={t("common:loading")} /> : null}
        {routine.isError ? <p className="text-sm text-fg-muted">{t("routine.notFound")}</p> : null}
        {routine.data === undefined ? null : <RoutineEditor routine={routine.data} />}
      </div>
    </PageLayout>
  );
}

function RoutineEditor({ routine }: { readonly routine: Routine }) {
  const { t } = useTranslation("training");
  const [renaming, setRenaming] = useState(false);
  const [picking, setPicking] = useState(false);
  const navigate = useNavigate();
  const rename = useRenameRoutine();
  const remove = useDeleteRoutine();
  const { confirm, dialog } = useConfirm();
  const add = useAddRoutineExercise();
  const reorder = useReorderRoutineExercises();
  const ids = routine.exercises.map((item) => item.id);
  const details = useExercisesByIds(routine.exercises.map((item) => item.exerciseId));
  const [editing, setEditing] = useState<Exercise | null>(null);

  function move(index: number, direction: -1 | 1) {
    const next = moveItem(ids, index, direction);
    if (next !== null) {
      reorder.mutate({ routineId: routine.id, ids: next });
    }
  }

  async function deleteRoutine() {
    const ok = await confirm({
      message: t("routine.deleteConfirm", { name: routine.name }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(routine.id, {
        onSuccess: () => {
          void navigate("/training");
        },
      });
    }
  }

  return (
    <>
      {renaming ? (
        <NameForm
          label={t("routine.nameLabel")}
          submitLabel={t("common:save")}
          initialValue={routine.name}
          autoFocus
          onSubmit={(name) => {
            rename.mutate({ routineId: routine.id, name });
            setRenaming(false);
          }}
          onCancel={() => {
            setRenaming(false);
          }}
          cancelLabel={t("common:cancel")}
        />
      ) : (
        <div className="flex items-center gap-1">
          <h2 className="min-w-0 flex-1 truncate text-2xl text-fg">{routine.name}</h2>
          <IconButton
            icon="pen-line"
            label={t("routine.rename")}
            onClick={() => {
              setRenaming(true);
            }}
          />
          <IconButton
            icon="trash"
            danger
            label={t("routine.delete", { name: routine.name })}
            onClick={() => {
              void deleteRoutine();
            }}
          />
        </div>
      )}

      {routine.exercises.length === 0 ? <p className="text-sm text-fg-muted">{t("editor.empty")}</p> : null}
      <ul aria-label={t("editor.list")} className="flex flex-col gap-3">
        {routine.exercises.map((item, index) => (
          <RoutineExerciseRow
            key={item.id}
            item={item}
            custom={details.data?.find((exercise) => exercise.id === item.exerciseId) ?? null}
            onEditExercise={setEditing}
            first={index === 0}
            last={index === routine.exercises.length - 1}
            onMove={(direction) => {
              move(index, direction);
            }}
          />
        ))}
      </ul>

      <RoutineVolume routineId={routine.id} />
      {editing === null ? null : (
        <ExerciseEditSheet
          exercise={editing}
          onDone={() => {
            setEditing(null);
          }}
        />
      )}

      <Button
        variant="primary"
        size="md"
        className="h-12 text-base"
        onClick={() => {
          setPicking(true);
        }}
      >
        <Icon name="plus" size={18} />
        {t("editor.addExercise")}
      </Button>

      {picking ? (
        <ExercisePicker
          onPick={(exercise) => {
            add.mutate({ routineId: routine.id, exerciseId: exercise.id });
            setPicking(false);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
      {dialog}
    </>
  );
}

function RoutineVolume({ routineId }: { readonly routineId: string }) {
  const volume = useRoutineVolume(routineId);
  return volume.data === undefined ? null : <VolumePanel volume={volume.data} id="routine-volume" />;
}

function RoutineExerciseRow({
  item,
  custom,
  onEditExercise,
  first,
  last,
  onMove,
}: {
  readonly item: RoutineExercise;
  /** The library entry of the exercise; a pencil to edit it shows for custom exercises only. */
  readonly custom: Exercise | null;
  readonly onEditExercise: (exercise: Exercise) => void;
  readonly first: boolean;
  readonly last: boolean;
  readonly onMove: (direction: -1 | 1) => void;
}) {
  const { t, i18n } = useTranslation("training");
  const update = useUpdateRoutineExercise();
  const remove = useRemoveRoutineExercise();
  // local values keep the steppers responsive while the request is on its way
  const [sets, setSets] = useState(item.targetSets);
  const [repMin, setRepMin] = useState(item.repMin);
  const [repMax, setRepMax] = useState(item.repMax);
  const [step, setStep] = useState(item.weightStepKg ?? 2.5);
  const suggestion = item.progression?.suggestedWeightKg;

  return (
    <li className="flex flex-col gap-3 rounded-xl border border-line bg-panel p-3">
      <div className="flex items-center gap-1">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1.5 text-fg">
            <span className="truncate">{item.exerciseName}</span>
            <TrendIcon progression={item.progression} />
            {custom?.custom === true ? (
              <IconButton
                icon="pen-line"
                label={t("edit.open", { name: item.exerciseName })}
                className="-my-2"
                onClick={() => {
                  onEditExercise(custom);
                }}
              />
            ) : null}
          </p>
          {item.primaryGroup === null || item.primaryGroup === undefined ? null : (
            <p className="text-[11px] text-fg-faint">{t(`groups.${item.primaryGroup}`)}</p>
          )}
          {suggestion === null || suggestion === undefined ? null : (
            <p className="text-xs text-accent">
              {t("progression.suggest", { weight: formatKg(suggestion, i18n.language) })}
            </p>
          )}
        </div>
        <IconButton
          icon="chevron-up"
          label={t("editor.moveUp", { name: item.exerciseName })}
          disabled={first}
          onClick={() => {
            onMove(-1);
          }}
        />
        <IconButton
          icon="chevron-down"
          label={t("editor.moveDown", { name: item.exerciseName })}
          disabled={last}
          onClick={() => {
            onMove(1);
          }}
        />
        <IconButton
          icon="trash"
          danger
          label={t("editor.remove", { name: item.exerciseName })}
          onClick={() => {
            remove.mutate(item.id);
          }}
        />
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <NumberStepper
          label={`${t("editor.sets")} – ${item.exerciseName}`}
          showLabel={false}
          value={sets}
          min={1}
          max={20}
          locale={i18n.language}
          unit={t("editor.sets")}
          onChange={(value) => {
            setSets(value);
            update.mutate({ id: item.id, targetSets: value });
          }}
        />
        <NumberStepper
          label={`${t("editor.repMin")} – ${item.exerciseName}`}
          value={repMin}
          min={1}
          max={100}
          locale={i18n.language}
          unit={t("editor.repMin")}
          onChange={(value) => {
            setRepMin(value);
            if (value > repMax) {
              setRepMax(value);
            }
            update.mutate({ id: item.id, repMin: value });
          }}
        />
        <NumberStepper
          label={`${t("editor.repMax")} – ${item.exerciseName}`}
          value={repMax}
          min={1}
          max={100}
          locale={i18n.language}
          unit={t("editor.repMax")}
          onChange={(value) => {
            setRepMax(value);
            if (value < repMin) {
              setRepMin(value);
            }
            update.mutate({ id: item.id, repMax: value });
          }}
        />
        <NumberStepper
          label={`${t("editor.step")} – ${item.exerciseName}`}
          value={step}
          step={1.25}
          min={1.25}
          max={20}
          decimals={2}
          locale={i18n.language}
          unit={t("editor.stepUnit")}
          onChange={(value) => {
            setStep(value);
            update.mutate({ id: item.id, weightStepKg: value });
          }}
        />
      </div>
    </li>
  );
}
