// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon, Sheet, Spinner, Tabs } from "../../lib/ui";
import {
  MUSCLE_GROUPS,
  useCreateExercise,
  useExercises,
  useRecentExercises,
  type Exercise,
  type MuscleGroup,
} from "./api";
import { ExerciseEditForm } from "./ExerciseEditForm";
import { IconButton } from "./IconButton";

/** Props of {@link ExercisePicker}. */
export interface ExercisePickerProps {
  /** Called with the chosen (or newly created) exercise. */
  readonly onPick: (exercise: Exercise) => void;
  readonly onClose: () => void;
}

/**
 * Two-step exercise picker in a bottom sheet: first the muscle group, then the exercise. Typing searches all
 * exercises (or the chosen group); "zuletzt benutzt" lists recent ones; a custom exercise can be created inline.
 */
export function ExercisePicker({ onPick, onClose }: ExercisePickerProps) {
  const { t } = useTranslation("training");
  const searchId = useId();
  const [group, setGroup] = useState<MuscleGroup | null>(null);
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Exercise | null>(null);
  const searching = query.trim() !== "";
  const showList = searching || group !== null;
  const list = useExercises(group, query, showList);
  const recent = useRecentExercises();

  if (editing !== null) {
    return (
      <Sheet title={t("edit.title")} onClose={onClose}>
        <ExerciseEditForm
          exercise={editing}
          onDone={() => {
            setEditing(null);
          }}
        />
      </Sheet>
    );
  }

  return (
    <Sheet title={t("picker.title")} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <div>
          <label htmlFor={searchId} className="sr-only">
            {t("picker.search")}
          </label>
          <div className="flex items-center gap-2 rounded-lg border border-line bg-surface px-3">
            <Icon name="search" size={16} className="text-fg-muted" />
            <input
              id={searchId}
              type="search"
              autoComplete="off"
              placeholder={t("picker.searchPlaceholder")}
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
              }}
              className="h-11 min-w-0 flex-1 bg-transparent text-base text-fg"
            />
          </div>
        </div>

        {group === null ? null : (
          <button
            type="button"
            onClick={() => {
              setGroup(null);
            }}
            className="flex h-10 items-center gap-1 self-start rounded-lg px-2 text-sm text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="chevron-left" size={16} />
            {t("picker.back")}
          </button>
        )}

        {showList ? (
          <section className="flex flex-col gap-2">
            <h3 className="text-xs text-fg-muted">{group === null ? t("picker.results") : t(`groups.${group}`)}</h3>
            {list.isPending ? <Spinner label={t("common:loading")} /> : null}
            {list.data?.length === 0 ? <p className="text-sm text-fg-muted">{t("picker.noResults")}</p> : null}
            <ExerciseList exercises={list.data ?? []} label={t("picker.results")} onPick={onPick} onEdit={setEditing} />
          </section>
        ) : (
          <>
            {recent.data !== undefined && recent.data.length > 0 ? (
              <section className="flex flex-col gap-2">
                <h3 className="text-xs text-fg-muted">{t("picker.recent")}</h3>
                <ExerciseList exercises={recent.data} label={t("picker.recent")} onPick={onPick} onEdit={setEditing} />
              </section>
            ) : null}
            <section className="flex flex-col gap-2">
              <h3 className="text-xs text-fg-muted">{t("picker.groups")}</h3>
              <ul aria-label={t("picker.groups")} className="grid grid-cols-2 gap-2">
                {MUSCLE_GROUPS.map((id) => (
                  <li key={id}>
                    <button
                      type="button"
                      onClick={() => {
                        setGroup(id);
                      }}
                      className="flex min-h-12 w-full items-center justify-between rounded-xl border border-line px-3 text-left text-fg hover:bg-accent-hover"
                    >
                      {t(`groups.${id}`)}
                      <Icon name="chevron-right" size={16} className="text-fg-muted" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}

        {creating ? (
          <CustomExerciseForm
            initialName={query.trim()}
            initialGroup={group ?? "chest"}
            onCreated={onPick}
            onCancel={() => {
              setCreating(false);
            }}
          />
        ) : (
          <Button
            size="md"
            className="h-11 self-start"
            onClick={() => {
              setCreating(true);
            }}
          >
            <Icon name="plus" size={16} />
            {t("picker.custom.open")}
          </Button>
        )}
      </div>
    </Sheet>
  );
}

function ExerciseList({
  exercises,
  label,
  onPick,
  onEdit,
}: {
  readonly exercises: readonly Exercise[];
  readonly label: string;
  readonly onPick: (exercise: Exercise) => void;
  /** Opens the edit form; offered for custom exercises only. */
  readonly onEdit: (exercise: Exercise) => void;
}) {
  const { t } = useTranslation("training");
  return (
    <ul aria-label={label} className="flex flex-col divide-y divide-line rounded-xl border border-line">
      {exercises.map((exercise) => (
        <li key={exercise.id} className="flex items-center">
          <button
            type="button"
            aria-label={t("picker.pick", { name: exercise.name })}
            onClick={() => {
              onPick(exercise);
            }}
            className="flex min-h-12 min-w-0 flex-1 items-center justify-between gap-2 px-3 py-2 text-left hover:bg-accent-hover"
          >
            <span className="text-fg">{exercise.name}</span>
            <span className="shrink-0 text-[11px] text-fg-faint">{t(`groups.${exercise.primaryGroup}`)}</span>
          </button>
          {exercise.custom ? (
            <IconButton
              icon="pen-line"
              label={t("edit.open", { name: exercise.name })}
              onClick={() => {
                onEdit(exercise);
              }}
            />
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function CustomExerciseForm({
  initialName,
  initialGroup,
  onCreated,
  onCancel,
}: {
  readonly initialName: string;
  readonly initialGroup: MuscleGroup;
  readonly onCreated: (exercise: Exercise) => void;
  readonly onCancel: () => void;
}) {
  const { t } = useTranslation("training");
  const nameId = useId();
  const [name, setName] = useState(initialName);
  const [group, setGroup] = useState<MuscleGroup>(initialGroup);
  const create = useCreateExercise();

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (name.trim() === "") {
      return;
    }
    create.mutate({ name: name.trim(), primaryGroup: group }, { onSuccess: onCreated });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 rounded-xl border border-line p-3">
      <h3 className="text-sm text-fg">{t("picker.custom.title")}</h3>
      <label htmlFor={nameId} className="text-[11px] text-fg-muted">
        {t("picker.custom.name")}
      </label>
      <input
        id={nameId}
        autoComplete="off"
        maxLength={100}
        value={name}
        onChange={(event) => {
          setName(event.target.value);
        }}
        className="h-11 rounded-lg border border-line bg-surface px-3 text-base text-fg"
      />
      <Tabs
        label={t("picker.custom.group")}
        items={MUSCLE_GROUPS.map((id) => ({ id, label: t(`groups.${id}`) }))}
        value={group}
        onChange={setGroup}
      />
      {create.error === null ? null : <p className="text-sm text-danger">{create.error.message}</p>}
      <div className="flex gap-2">
        <Button
          type="submit"
          variant="primary"
          size="md"
          className="h-11"
          disabled={name.trim() === "" || create.isPending}
        >
          {t("picker.custom.create")}
        </Button>
        <Button variant="ghost" size="md" className="h-11" onClick={onCancel}>
          {t("common:cancel")}
        </Button>
      </div>
    </form>
  );
}
