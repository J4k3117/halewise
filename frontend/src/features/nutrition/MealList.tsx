// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon, Sheet, useConfirm } from "../../lib/ui";
import { useExplodeEntry, useMealFromDay, type DaySummary, type DiaryEntry, type Meal } from "./api";
import { EntryDetails } from "./EntryDetails";
import { entryAmount, formatNumber } from "./format";

/** Props of {@link MealList}. */
export interface MealListProps {
  readonly summary: DaySummary;
  readonly onAdd: (meal: Meal) => void;
  readonly onEdit: (entry: DiaryEntry) => void;
  readonly onDelete: (entry: DiaryEntry) => void;
}

/** The four meals with their entries, kcal per meal and a "+" button each; a tap on an entry shows its details. */
export function MealList({ summary, onAdd, onEdit, onDelete }: MealListProps) {
  const { t, i18n } = useTranslation("nutrition");
  const [open, setOpen] = useState<string | null>(null);
  const [saving, setSaving] = useState<Meal | null>(null);
  const explode = useExplodeEntry();
  const { confirm, dialog } = useConfirm();

  async function explodeEntry(entry: DiaryEntry) {
    const ok = await confirm({ message: t("meals.explodeConfirm"), confirmLabel: t("meals.explode") });
    if (ok) {
      explode.mutate(entry.id);
    }
  }
  const n = (value: number | undefined) => formatNumber(value ?? 0, i18n.language);
  return (
    <div className="flex flex-col gap-4">
      {summary.meals.map(({ meal, entries, totals }) => {
        const headingId = `meal-${meal}`;
        return (
          <section key={meal} aria-labelledby={headingId} className="rounded-lg border border-line">
            <header className="flex items-center gap-2 border-b border-line px-3 py-2">
              <h2 id={headingId} className="flex-1 text-sm text-fg">
                {t(`meal.${meal}`)}
              </h2>
              <span className="text-xs text-fg-muted">
                {n(totals.kcal)} {t("common:kcal")}
              </span>
              {entries.length === 0 ? null : (
                <button
                  type="button"
                  aria-label={t("meals.saveFromMeal", { meal: t(`meal.${meal}`) })}
                  title={t("meals.saveFromMeal", { meal: t(`meal.${meal}`) })}
                  onClick={() => {
                    setSaving(meal);
                  }}
                  className="grid size-9 place-items-center rounded-lg text-fg-subtle hover:bg-accent-hover hover:text-fg"
                >
                  <Icon name="utensils" size={16} />
                </button>
              )}
              <button
                type="button"
                aria-label={t("meal.add", { meal: t(`meal.${meal}`) })}
                onClick={() => {
                  onAdd(meal);
                }}
                className="grid size-9 place-items-center rounded-lg text-accent hover:bg-accent-hover"
              >
                <Icon name="plus" size={18} />
              </button>
            </header>
            {entries.length === 0 ? (
              <p className="px-3 py-2 text-xs text-fg-faint">{t("meal.empty")}</p>
            ) : (
              <ul aria-labelledby={headingId} className="divide-y divide-line">
                {entries.map((entry) => (
                  <li key={entry.id}>
                    <div className="flex items-center gap-1 pr-2">
                      <button
                        type="button"
                        aria-label={t("entry.details", { name: entry.foodName })}
                        aria-expanded={open === entry.id}
                        aria-controls={`entry-details-${entry.id}`}
                        onClick={() => {
                          setOpen((value) => (value === entry.id ? null : entry.id));
                        }}
                        className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2 text-left hover:bg-accent-hover"
                      >
                        <span className="flex min-w-0 flex-1 flex-col">
                          <span className="truncate text-sm text-fg">{entry.foodName}</span>
                          <span className="truncate text-[11px] text-fg-subtle">
                            {entryAmount(entry, i18n.language)}
                            {entry.foodBrand ? ` · ${entry.foodBrand}` : ""}
                            {entry.estimated ? <span className="text-fg-faint"> · {t("estimated.label")}</span> : null}
                          </span>
                        </span>
                        <span className="flex flex-col items-end">
                          <span className="text-sm text-fg">
                            {n(entry.nutrients.kcal)} {t("common:kcal")}
                          </span>
                          <span className="text-[11px] text-fg-faint">
                            {t("entry.macros", {
                              protein: n(entry.nutrients.protein),
                              carbs: n(entry.nutrients.carbs),
                              fat: n(entry.nutrients.fat),
                            })}
                          </span>
                        </span>
                      </button>
                      <button
                        type="button"
                        aria-label={t("entry.delete", { name: entry.foodName })}
                        onClick={() => {
                          onDelete(entry);
                        }}
                        className="grid size-9 shrink-0 place-items-center rounded text-fg-subtle hover:bg-accent-hover hover:text-danger"
                      >
                        <Icon name="trash" size={14} />
                      </button>
                    </div>
                    {open === entry.id ? (
                      <div id={`entry-details-${entry.id}`}>
                        <EntryDetails
                          entry={entry}
                          onEdit={() => {
                            onEdit(entry);
                          }}
                          onExplode={() => {
                            void explodeEntry(entry);
                          }}
                        />
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
      {saving === null ? null : (
        <SaveMealSheet
          day={summary.day}
          meal={saving}
          onClose={() => {
            setSaving(null);
          }}
        />
      )}
      {dialog}
    </div>
  );
}

/** Asks for a name and saves all entries of a day's meal as a saved meal. */
function SaveMealSheet({
  day,
  meal,
  onClose,
}: {
  readonly day: string;
  readonly meal: Meal;
  readonly onClose: () => void;
}) {
  const { t } = useTranslation("nutrition");
  const nameId = useId();
  const [name, setName] = useState("");
  const save = useMealFromDay();
  return (
    <Sheet title={t("meals.saveFromMealTitle")} onClose={onClose}>
      <form
        className="flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate({ day, meal, name: name.trim() }, { onSuccess: onClose });
        }}
      >
        <p className="text-xs text-fg-muted">{t("meals.saveFromMealHint", { meal: t(`meal.${meal}`) })}</p>
        <label htmlFor={nameId} className="flex flex-col gap-1 text-xs text-fg-muted">
          {t("meals.name")}
          <input
            id={nameId}
            autoFocus
            required
            maxLength={100}
            value={name}
            placeholder={t("meals.namePlaceholder")}
            onChange={(event) => {
              setName(event.target.value);
            }}
            className="h-11 rounded-lg border border-line bg-main px-3 text-base text-fg"
          />
        </label>
        <Button type="submit" variant="primary" size="md" className="h-11 self-start" disabled={save.isPending}>
          {t("common:save")}
        </Button>
      </form>
    </Sheet>
  );
}
