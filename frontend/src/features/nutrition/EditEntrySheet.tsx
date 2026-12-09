// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { describeError } from "../../lib/api";
import { Button, NumberStepper, Sheet, Tabs } from "../../lib/ui";
import { MEALS, useDeleteEntry, useUpdateEntry, type DiaryEntry, type EntryUpdate, type Meal } from "./api";
import { formatNumber } from "./format";

/** Props of {@link EditEntrySheet}. */
export interface EditEntrySheetProps {
  readonly entry: DiaryEntry;
  readonly onClose: () => void;
}

/** Rounds grams to one decimal (like the backend). */
function grams(value: number): number {
  return Math.round(value * 10) / 10;
}

/**
 * Change the amount (in grams) or the meal of an entry, or delete it. A dish (entry with ingredients) can also get
 * new grams per ingredient: then only that ingredient's nutrients change and the entry becomes their sum.
 */
export function EditEntrySheet({ entry, onClose }: EditEntrySheetProps) {
  const { t, i18n } = useTranslation("nutrition");
  const ingredients = entry.ingredients ?? [];
  const [amount, setAmount] = useState(entry.amountG);
  const [parts, setParts] = useState<readonly number[]>(ingredients.map((item) => item.amountG));
  // true once a single ingredient was changed (then the grams per ingredient are sent, not a common factor)
  const [partsChanged, setPartsChanged] = useState(false);
  const [meal, setMeal] = useState<Meal>(entry.meal);
  const update = useUpdateEntry();
  const remove = useDeleteEntry();
  const factor = entry.amountG > 0 ? amount / entry.amountG : 1;
  const kcalValue = partsChanged
    ? ingredients.reduce(
        (sum, item, index) =>
          sum + (item.amountG > 0 ? ((item.nutrients.kcal ?? 0) * (parts[index] ?? 0)) / item.amountG : 0),
        0,
      )
    : (entry.nutrients.kcal ?? 0) * factor;
  const kcal = formatNumber(kcalValue, i18n.language);
  const error = update.error ?? remove.error;

  function changeAmount(value: number) {
    setAmount(value);
    setParts(ingredients.map((item) => grams(item.amountG * (entry.amountG > 0 ? value / entry.amountG : 1))));
    setPartsChanged(false);
  }

  function changePart(index: number, value: number) {
    const next = parts.map((part, position) => (position === index ? value : part));
    setParts(next);
    setAmount(grams(next.reduce((sum, part) => sum + part, 0)));
    setPartsChanged(true);
  }

  function save() {
    const changes: EntryUpdate = {};
    if (partsChanged && parts.some((part, index) => part !== ingredients[index]?.amountG)) {
      changes.ingredientAmounts = [...parts];
    } else if (amount !== entry.amountG) {
      changes.amountG = amount;
    }
    if (meal !== entry.meal) {
      changes.meal = meal;
    }
    if (Object.keys(changes).length === 0) {
      onClose();
      return;
    }
    update.mutate({ id: entry.id, changes }, { onSuccess: onClose });
  }

  return (
    <Sheet
      title={t("edit.title")}
      onClose={onClose}
      footer={
        <>
          <Button
            variant="danger"
            size="md"
            disabled={remove.isPending}
            onClick={() => {
              remove.mutate(entry.id, { onSuccess: onClose });
            }}
          >
            {t("edit.delete")}
          </Button>
          <Button variant="primary" size="md" disabled={update.isPending} onClick={save}>
            {t("edit.save")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <div>
          <p className="text-base text-fg">{entry.foodName}</p>
          <p className="text-xs text-fg-subtle">
            {kcal} {t("common:kcal")}
            {entry.estimated ? <span className="text-fg-faint"> · {t("estimated.label")}</span> : null}
          </p>
        </div>
        <NumberStepper
          label={t("edit.amount")}
          showLabel
          locale={i18n.language}
          value={amount}
          onChange={changeAmount}
          step={10}
          min={1}
          max={5000}
          decimals={1}
          unit="g"
        />
        {ingredients.length === 0 ? null : (
          <section aria-label={t("edit.ingredients")} className="flex flex-col gap-2">
            <h3 className="text-[11px] text-fg-muted">{t("edit.ingredients")}</h3>
            {ingredients.map((item, index) => (
              <NumberStepper
                key={`${item.foodId ?? item.foodName}-${String(index)}`}
                label={
                  item.estimated
                    ? t("edit.ingredientEstimated", { name: item.foodName })
                    : t("edit.ingredient", { name: item.foodName })
                }
                showLabel
                locale={i18n.language}
                value={parts[index] ?? item.amountG}
                onChange={(value) => {
                  changePart(index, value);
                }}
                step={5}
                min={1}
                max={5000}
                decimals={1}
                unit="g"
              />
            ))}
          </section>
        )}
        <Tabs
          label={t("add.meal")}
          value={meal}
          onChange={setMeal}
          items={MEALS.map((item) => ({ id: item, label: t(`meal.${item}`) }))}
        />
        {error === null ? null : (
          <p role="alert" className="text-xs text-danger">
            {describeError(error, t)}
          </p>
        )}
      </div>
    </Sheet>
  );
}
