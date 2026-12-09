// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon, Sheet, useConfirm } from "../../lib/ui";
import {
  EQUIPMENT,
  MUSCLE_GROUPS,
  useDeleteExercise,
  useUpdateExercise,
  type Equipment,
  type Exercise,
  type MuscleGroup,
} from "./api";

/** Muscle groups per body region, in display order (labels from i18n). */
const REGIONS: readonly (readonly [string, readonly MuscleGroup[]])[] = [
  ["chest", ["chest"]],
  ["back", ["back", "upper_back", "lower_back"]],
  ["shoulders", ["shoulders", "side_delts", "rear_delts"]],
  ["arms", ["biceps", "triceps", "forearms"]],
  ["legs", ["quads", "hamstrings", "glutes", "adductors", "calves"]],
  ["core", ["abs"]],
];

/** Props of {@link ExerciseEditForm}. */
export interface ExerciseEditFormProps {
  readonly exercise: Exercise;
  /** Called after saving or deleting, and on "Abbrechen". */
  readonly onDone: () => void;
}

/**
 * Edits a custom exercise: name, primary muscle group (grouped by body region), secondary groups and equipment;
 * deleting asks first. Built-in exercises are not editable.
 */
export function ExerciseEditForm({ exercise, onDone }: ExerciseEditFormProps) {
  const { t } = useTranslation("training");
  const nameId = useId();
  const equipmentId = useId();
  const [name, setName] = useState(exercise.name);
  const [primary, setPrimary] = useState<MuscleGroup>(exercise.primaryGroup);
  const [secondary, setSecondary] = useState<readonly MuscleGroup[]>(exercise.secondaryGroups ?? []);
  const [equipment, setEquipment] = useState<Equipment>(exercise.equipment);
  const update = useUpdateExercise();
  const remove = useDeleteExercise();
  const { confirm, dialog } = useConfirm();

  function toggleSecondary(group: MuscleGroup) {
    setSecondary((value) => (value.includes(group) ? value.filter((item) => item !== group) : [...value, group]));
  }

  async function deleteExercise() {
    const ok = await confirm({
      message: t("edit.deleteConfirm", { name: exercise.name }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(exercise.id, { onSuccess: onDone });
    }
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        update.mutate(
          {
            id: exercise.id,
            name: name.trim(),
            primaryGroup: primary,
            secondaryGroups: MUSCLE_GROUPS.filter((group) => secondary.includes(group) && group !== primary),
            equipment,
          },
          { onSuccess: onDone },
        );
      }}
    >
      <label htmlFor={nameId} className="flex flex-col gap-1 text-xs text-fg-muted">
        {t("edit.name")}
        <input
          id={nameId}
          required
          maxLength={100}
          value={name}
          onChange={(event) => {
            setName(event.target.value);
          }}
          className="h-11 rounded-lg border border-line bg-surface px-3 text-base text-fg"
        />
      </label>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-xs text-fg-muted">{t("edit.primary")}</legend>
        {REGIONS.map(([region, groups]) => (
          <div key={region} className="flex flex-col gap-1">
            <span className="text-[11px] text-fg-faint">{t(`regions.${region}`)}</span>
            <div className="flex flex-wrap gap-1.5">
              {groups.map((group) => (
                <button
                  key={group}
                  type="button"
                  aria-pressed={primary === group}
                  onClick={() => {
                    setPrimary(group);
                  }}
                  className={clsx(
                    "min-h-9 rounded-full border px-3 text-xs",
                    primary === group ? "border-accent bg-accent text-on-accent" : "border-line text-fg",
                  )}
                >
                  {t(`groups.${group}`)}
                </button>
              ))}
            </div>
          </div>
        ))}
      </fieldset>

      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 text-xs text-fg-muted">{t("edit.secondary")}</legend>
        <div className="flex flex-wrap gap-1.5">
          {MUSCLE_GROUPS.filter((group) => group !== primary).map((group) => (
            <button
              key={group}
              type="button"
              aria-pressed={secondary.includes(group)}
              onClick={() => {
                toggleSecondary(group);
              }}
              className={clsx(
                "min-h-9 rounded-full border px-3 text-xs",
                secondary.includes(group) ? "border-accent text-accent" : "border-line text-fg-muted",
              )}
            >
              {t(`groups.${group}`)}
            </button>
          ))}
        </div>
      </fieldset>

      <label htmlFor={equipmentId} className="flex flex-col gap-1 text-xs text-fg-muted">
        {t("edit.equipment")}
        <select
          id={equipmentId}
          value={equipment}
          onChange={(event) => {
            setEquipment(event.target.value as Equipment);
          }}
          className="h-11 rounded-lg border border-line bg-panel px-3 text-sm text-fg"
        >
          {EQUIPMENT.map((item) => (
            <option key={item} value={item}>
              {t(`equipment.${item}`)}
            </option>
          ))}
        </select>
      </label>

      {update.error === null ? null : <p className="text-sm text-danger">{update.error.message}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="primary" size="md" className="h-11" disabled={update.isPending}>
          {t("common:save")}
        </Button>
        <Button size="md" className="h-11" onClick={onDone}>
          {t("common:cancel")}
        </Button>
        <Button
          variant="ghost"
          size="md"
          className="ml-auto h-11 text-danger"
          onClick={() => {
            void deleteExercise();
          }}
        >
          <Icon name="trash" size={16} />
          {t("edit.delete")}
        </Button>
      </div>
      {dialog}
    </form>
  );
}

/** {@link ExerciseEditForm} in a bottom sheet (used from the routine editor). */
export function ExerciseEditSheet({ exercise, onDone }: ExerciseEditFormProps) {
  const { t } = useTranslation("training");
  return (
    <Sheet title={t("edit.title")} onClose={onDone}>
      <ExerciseEditForm exercise={exercise} onDone={onDone} />
    </Sheet>
  );
}
