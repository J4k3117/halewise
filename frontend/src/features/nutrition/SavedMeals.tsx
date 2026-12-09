// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { describeError } from "../../lib/api";
import { Button, Icon, NumberStepper, Spinner, Tabs, useConfirm } from "../../lib/ui";
import { FoodPicker } from "./AddFoodSheet";
import {
  MEALS,
  useCreateMeal,
  useDeleteMeal,
  useSavedMeals,
  useUpdateMeal,
  type Food,
  type Meal,
  type SavedMeal,
} from "./api";
import { formatNumber } from "./format";

/** Saved meals to pick from, each with kcal per portion and a pencil; plus "Neue Mahlzeit". */
export function MealPicker({
  onPick,
  onEdit,
  onNew,
}: {
  readonly onPick: (meal: SavedMeal) => void;
  readonly onEdit: (meal: SavedMeal) => void;
  readonly onNew: () => void;
}) {
  const { t, i18n } = useTranslation("nutrition");
  const meals = useSavedMeals();
  return (
    <div className="flex flex-col gap-3">
      {meals.isPending ? <Spinner label={t("common:loading")} /> : null}
      {meals.data?.length === 0 ? <p className="py-4 text-center text-xs text-fg-muted">{t("meals.none")}</p> : null}
      {meals.data !== undefined && meals.data.length > 0 ? (
        <ul aria-label={t("meals.title")} className="divide-y divide-line rounded-lg border border-line">
          {meals.data.map((meal) => (
            <li key={meal.id} className="flex items-center">
              <button
                type="button"
                onClick={() => {
                  onPick(meal);
                }}
                className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2.5 text-left hover:bg-accent-hover"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate text-sm text-fg">{meal.name}</span>
                  <span className="truncate text-[11px] text-fg-subtle">
                    {meal.items.map((item) => item.foodName).join(", ")}
                  </span>
                </span>
                <span className="shrink-0 text-[11px] text-fg-muted">
                  {t("meals.perPortion", { kcal: formatNumber(meal.nutrients.kcal ?? 0, i18n.language) })}
                </span>
              </button>
              <button
                type="button"
                aria-label={t("meals.edit", { name: meal.name })}
                onClick={() => {
                  onEdit(meal);
                }}
                className="grid size-11 shrink-0 place-items-center rounded-lg text-fg-subtle hover:bg-accent-hover hover:text-fg"
              >
                <Icon name="pen-line" size={16} />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <Button size="md" className="h-11 self-start" onClick={onNew}>
        <Icon name="plus" size={16} />
        {t("meals.new")}
      </Button>
    </div>
  );
}

/** Portions (1 = the whole recipe) and meal for logging a saved meal, with a kcal/macro preview. */
export function MealLogForm({
  id,
  meal: saved,
  slot,
  error,
  onSubmit,
}: {
  readonly id: string;
  readonly meal: SavedMeal;
  readonly slot: Meal;
  readonly error: string | null;
  readonly onSubmit: (value: { portions: number; meal: Meal }) => void;
}) {
  const { t, i18n } = useTranslation("nutrition");
  const [portions, setPortions] = useState(1);
  const [meal, setMeal] = useState<Meal>(slot);
  const scaled = (code: string) => formatNumber((saved.nutrients[code] ?? 0) * portions, i18n.language);
  return (
    <form
      id={id}
      className="flex flex-col gap-4"
      onSubmit={(event: SyntheticEvent<HTMLFormElement>) => {
        event.preventDefault();
        onSubmit({ portions, meal });
      }}
    >
      <div>
        <p className="text-base text-fg">{saved.name}</p>
        <p className="text-xs text-fg-subtle">
          {t("meals.portionIs", { grams: formatNumber(saved.totalG, i18n.language) })}
        </p>
      </div>
      <NumberStepper
        label={t("meals.portions")}
        showLabel
        locale={i18n.language}
        value={portions}
        onChange={setPortions}
        step={0.25}
        min={0.25}
        max={20}
        decimals={2}
        unit={t("meals.portionUnit")}
      />
      <p className="text-center text-xs text-fg-muted" data-testid="meal-preview">
        {t("add.preview", {
          kcal: scaled("kcal"),
          protein: scaled("protein"),
          carbs: scaled("carbs"),
          fat: scaled("fat"),
        })}
      </p>
      <Tabs
        label={t("add.meal")}
        value={meal}
        onChange={setMeal}
        items={MEALS.map((item) => ({ id: item, label: t(`meal.${item}`) }))}
      />
      {error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </form>
  );
}

interface Item {
  readonly foodId: string;
  readonly name: string;
  readonly kcalPer100: number | null;
  readonly amountG: number;
}

/** Create or edit a saved meal: name, ingredients with grams (one portion = the whole recipe), delete. */
export function MealEditor({ meal, onDone }: { readonly meal: SavedMeal | null; readonly onDone: () => void }) {
  const { t, i18n } = useTranslation("nutrition");
  const nameId = useId();
  const [name, setName] = useState(meal?.name ?? "");
  const [items, setItems] = useState<readonly Item[]>(
    // a saved meal is made of stored foods; parts without one (estimates) cannot be saved again
    meal?.items.flatMap((item) =>
      item.foodId
        ? [
            {
              foodId: item.foodId,
              name: item.foodName,
              kcalPer100:
                item.amountG > 0 && item.nutrients.kcal !== undefined
                  ? (item.nutrients.kcal / item.amountG) * 100
                  : null,
              amountG: item.amountG,
            },
          ]
        : [],
    ) ?? [],
  );
  const [picking, setPicking] = useState(meal === null);
  const create = useCreateMeal();
  const update = useUpdateMeal();
  const remove = useDeleteMeal();
  const { confirm, dialog } = useConfirm();
  const saving = create.isPending || update.isPending;
  const error = create.error ?? update.error;
  const kcal = items.reduce((sum, item) => sum + ((item.kcalPer100 ?? 0) * item.amountG) / 100, 0);

  function addFood(food: Food, amountG: number) {
    setItems((value) => [
      ...value,
      { foodId: food.id, name: food.name, kcalPer100: food.nutrients?.kcal ?? null, amountG },
    ]);
    setPicking(false);
  }

  function save() {
    const body = { name: name.trim(), items: items.map((item) => ({ foodId: item.foodId, amountG: item.amountG })) };
    if (meal === null) {
      create.mutate(body, { onSuccess: onDone });
    } else {
      update.mutate({ id: meal.id, meal: body }, { onSuccess: onDone });
    }
  }

  async function deleteMeal() {
    if (meal === null) {
      return;
    }
    const ok = await confirm({
      message: t("meals.deleteConfirm", { name: meal.name }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(meal.id, { onSuccess: onDone });
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <label htmlFor={nameId} className="flex flex-col gap-1 text-xs text-fg-muted">
        {t("meals.name")}
        <input
          id={nameId}
          value={name}
          maxLength={100}
          placeholder={t("meals.namePlaceholder")}
          onChange={(event) => {
            setName(event.target.value);
          }}
          className="h-11 rounded-lg border border-line bg-main px-3 text-base text-fg"
        />
      </label>

      <section aria-label={t("meals.ingredients")} className="flex flex-col gap-2">
        <h3 className="text-xs text-fg-muted">{t("meals.ingredients")}</h3>
        {items.length === 0 ? <p className="text-xs text-fg-faint">{t("meals.noIngredients")}</p> : null}
        <ul className="flex flex-col gap-2">
          {items.map((item, index) => (
            <li key={`${item.foodId}-${String(index)}`} className="flex items-center gap-2">
              <span className="min-w-0 flex-1 truncate text-sm text-fg">{item.name}</span>
              <NumberStepper
                label={t("meals.amount", { name: item.name })}
                locale={i18n.language}
                value={item.amountG}
                onChange={(value) => {
                  setItems((list) => list.map((entry, at) => (at === index ? { ...entry, amountG: value } : entry)));
                }}
                step={10}
                min={1}
                max={5000}
                decimals={1}
                unit="g"
                className="w-44"
              />
              <button
                type="button"
                aria-label={t("meals.removeIngredient", { name: item.name })}
                onClick={() => {
                  setItems((list) => list.filter((_, at) => at !== index));
                }}
                className="grid size-9 shrink-0 place-items-center rounded text-fg-subtle hover:bg-accent-hover hover:text-danger"
              >
                <Icon name="trash" size={14} />
              </button>
            </li>
          ))}
        </ul>
        <p className="text-xs text-fg-muted">{t("meals.total", { kcal: formatNumber(kcal, i18n.language) })}</p>
        {picking ? (
          <div className="rounded-lg border border-line p-2">
            <FoodPicker
              onPick={(choice) => {
                addFood(choice.food, choice.amountG ?? 100);
              }}
            />
          </div>
        ) : (
          <Button
            size="md"
            className="h-10 self-start"
            onClick={() => {
              setPicking(true);
            }}
          >
            <Icon name="plus" size={16} />
            {t("meals.addIngredient")}
          </Button>
        )}
      </section>

      {error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {describeError(error, t)}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          size="md"
          className="h-11"
          disabled={saving || name.trim() === "" || items.length === 0}
          onClick={save}
        >
          {t("common:save")}
        </Button>
        <Button size="md" className="h-11" onClick={onDone}>
          {t("common:cancel")}
        </Button>
        {meal === null ? null : (
          <Button
            variant="ghost"
            size="md"
            className="ml-auto h-11 text-danger"
            onClick={() => {
              void deleteMeal();
            }}
          >
            <Icon name="trash" size={16} />
            {t("meals.delete")}
          </Button>
        )}
      </div>
      {dialog}
    </div>
  );
}
