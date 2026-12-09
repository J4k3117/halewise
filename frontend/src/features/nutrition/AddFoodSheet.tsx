// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect, useId, useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, describeError } from "../../lib/api";
import { openCoach } from "../../lib/chat";
import { Button, Icon, NumberStepper, Sheet, Spinner, Tabs } from "../../lib/ui";
import {
  MEALS,
  useAddComposite,
  useAddEntry,
  useBarcodeLookup,
  useFoodSearch,
  useFrequentFoods,
  useLogMeal,
  useRecentFoods,
  type Food,
  type FoodUsage,
  type Meal,
  type PhotoEstimate,
  type SavedMeal,
} from "./api";
import { BarcodeScanner } from "./BarcodeScanner";
import { formatNumber } from "./format";
import { PhotoCapture, PhotoReview } from "./PhotoMeal";
import { MealEditor, MealLogForm, MealPicker } from "./SavedMeals";
import { UnknownProduct } from "./UnknownProduct";

/** A picked food plus the amount to start with (from the last time it was logged). */
export interface FoodChoice {
  readonly food: Food;
  readonly amountG?: number;
  readonly servings?: number | null;
  readonly servingLabel?: string | null;
}

/** What the sheet offers first: search foods, saved meals, the barcode scanner or a photo estimate. */
export type AddMode = "foods" | "meals" | "scan" | "photo";

/** Props of {@link AddFoodSheet}. */
export interface AddFoodSheetProps {
  /** Diary day (`YYYY-MM-DD`). */
  readonly day: string;
  readonly meal: Meal;
  /** The tab to open with (default: foods). */
  readonly startMode?: AddMode;
  readonly onClose: () => void;
}

type ListTab = "recent" | "frequent" | "search";

/** Unit of the amount: grams or the label of one of the food's servings. */
const GRAMS = "g";

/**
 * Returns `value` once it stopped changing for `delay` milliseconds.
 *
 * @param value - The changing value.
 * @param delay - Quiet time in milliseconds.
 * @returns The settled value.
 */
function useDebounced<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettled(value);
    }, delay);
    return () => {
      clearTimeout(timer);
    };
  }, [value, delay]);
  return settled;
}

/**
 * Add flow in a sheet: pick a food (recent, frequent or search), a saved meal or scan a barcode, then the amount
 * (grams or servings) and the meal. With "Recent" it takes three taps: "+", the food, "Add". A scanned
 * product the database does not know can be handed to the coach, who looks it up on the web.
 */
export function AddFoodSheet({ day, meal, startMode = "foods", onClose }: AddFoodSheetProps) {
  const { t } = useTranslation("nutrition");
  const formId = useId();
  const [mode, setMode] = useState<AddMode>(startMode);
  const [choice, setChoice] = useState<FoodChoice | null>(null);
  const [saved, setSaved] = useState<SavedMeal | null>(null);
  const [editing, setEditing] = useState<SavedMeal | "new" | null>(null);
  const [unknown, setUnknown] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [photo, setPhoto] = useState<{ image: string; estimate: PhotoEstimate } | null>(null);
  const add = useAddEntry();
  const log = useLogMeal();
  const composite = useAddComposite();
  const lookup = useBarcodeLookup();
  const picked = choice !== null || saved !== null || unknown !== null || photo !== null;
  const pending = add.isPending || log.isPending || composite.isPending;

  function back() {
    setChoice(null);
    setSaved(null);
    setUnknown(null);
    setPhoto(null);
    composite.reset();
    lookup.reset();
  }

  function scanned(barcode: string) {
    lookup.mutate(barcode, {
      onSuccess: (food) => {
        setChoice({ food });
      },
      onError: (error) => {
        if (error instanceof ApiError && error.status === 404) {
          setUnknown(barcode);
        } else {
          setAttempt((count) => count + 1);
        }
      },
    });
  }

  let body;
  if (editing !== null) {
    body = (
      <MealEditor
        meal={editing === "new" ? null : editing}
        onDone={() => {
          setEditing(null);
        }}
      />
    );
  } else if (photo !== null) {
    body = (
      <PhotoReview
        id={formId}
        image={photo.image}
        estimate={photo.estimate}
        meal={meal}
        error={composite.error === null ? null : describeError(composite.error, t)}
        onSubmit={(entry) => {
          composite.mutate({ ...entry, day }, { onSuccess: onClose });
        }}
      />
    );
  } else if (saved !== null) {
    body = (
      <MealLogForm
        id={formId}
        meal={saved}
        slot={meal}
        error={log.error === null ? null : describeError(log.error, t)}
        onSubmit={({ portions, meal: slot }) => {
          log.mutate({ id: saved.id, portions, day, meal: slot }, { onSuccess: onClose });
        }}
      />
    );
  } else if (unknown !== null) {
    body = (
      <UnknownProduct
        id={formId}
        barcode={unknown}
        day={day}
        meal={meal}
        onSubmit={(message, image) => {
          onClose();
          openCoach(image === undefined ? { message } : { message, image });
        }}
      />
    );
  } else if (choice !== null) {
    body = (
      <AmountForm
        id={formId}
        choice={choice}
        meal={meal}
        error={add.error === null ? null : describeError(add.error, t)}
        onSubmit={(entry) => {
          add.mutate({ ...entry, day }, { onSuccess: onClose });
        }}
      />
    );
  } else {
    body = (
      <div className="flex flex-col gap-3">
        <Tabs
          label={t("add.mode")}
          value={mode}
          onChange={setMode}
          items={[
            { id: "foods", label: t("add.foods") },
            { id: "meals", label: t("meals.title") },
            { id: "scan", label: t("scan.tab") },
            { id: "photo", label: t("photo.tab") },
          ]}
        />
        {mode === "foods" ? <FoodPicker onPick={setChoice} /> : null}
        {mode === "scan" ? (
          <>
            {lookup.isPending ? (
              <Spinner label={t("scan.looking")} />
            ) : (
              <BarcodeScanner key={attempt} onDetected={scanned} />
            )}
            {lookup.error === null ? null : (
              <p role="alert" className="text-xs text-danger">
                {describeError(lookup.error, t)}
              </p>
            )}
          </>
        ) : null}
        {mode === "photo" ? (
          <PhotoCapture
            onEstimated={(image, estimate) => {
              setPhoto({ image, estimate });
            }}
          />
        ) : null}
        {mode === "meals" ? (
          <MealPicker
            onPick={setSaved}
            onEdit={setEditing}
            onNew={() => {
              setEditing("new");
            }}
          />
        ) : null}
      </div>
    );
  }

  return (
    <Sheet
      title={
        editing === null
          ? t("add.title", { meal: t(`meal.${meal}`) })
          : editing === "new"
            ? t("meals.newTitle")
            : t("meals.editTitle")
      }
      onClose={onClose}
      footer={
        !picked || editing !== null ? undefined : (
          <>
            <Button size="md" onClick={back}>
              {unknown !== null ? t("scan.again") : photo !== null ? t("photo.retake") : t("add.back")}
            </Button>
            <Button type="submit" form={formId} variant="primary" size="md" disabled={pending}>
              {unknown !== null ? t("scan.askCoach") : photo !== null ? t("photo.save") : t("add.submit")}
            </Button>
          </>
        )
      }
    >
      {body}
    </Sheet>
  );
}

/** Props of {@link FoodPicker}. */
export interface FoodPickerProps {
  readonly onPick: (choice: FoodChoice) => void;
}

/** Search field plus the lists "Recent", "Frequent" and "Search". */
export function FoodPicker({ onPick }: FoodPickerProps) {
  const { t, i18n } = useTranslation("nutrition");
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<ListTab>("recent");
  const settled = useDebounced(query, 300);
  const recent = useRecentFoods(tab === "recent");
  const frequent = useFrequentFoods(tab === "frequent");
  const search = useFoodSearch(tab === "search" ? settled : "");

  const fromUsage = (usage: FoodUsage): FoodChoice => ({
    food: usage.food,
    amountG: usage.lastAmountG,
    servings: usage.lastServings ?? null,
    servingLabel: usage.lastServingLabel ?? null,
  });
  let items: { choice: FoodChoice; hint?: string }[];
  let pending: boolean;
  let empty: string;
  if (tab === "search") {
    items = (search.data ?? []).map((food) => ({ choice: { food } }));
    pending = search.isFetching || query.trim() !== settled.trim();
    empty = settled.trim().length < 2 ? t("add.empty.typeMore") : t("add.empty.search");
  } else {
    const list = tab === "recent" ? recent : frequent;
    items = (list.data ?? []).map((usage) => ({
      choice: fromUsage(usage),
      hint: t("add.last", { amount: `${formatNumber(usage.lastAmountG, i18n.language)} g` }),
    }));
    pending = list.isPending;
    empty = t(`add.empty.${tab}`);
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="flex items-center gap-2 rounded-lg border border-line bg-main px-3">
        <Icon name="search" size={16} className="text-fg-muted" />
        <span className="sr-only">{t("add.search")}</span>
        <input
          type="search"
          value={query}
          placeholder={t("add.searchPlaceholder")}
          autoComplete="off"
          onChange={(event) => {
            setQuery(event.target.value);
            if (event.target.value.trim() !== "") {
              setTab("search");
            }
          }}
          className="h-11 min-w-0 flex-1 bg-transparent text-base text-fg placeholder:text-fg-faint focus:outline-none"
        />
      </label>
      <Tabs
        label={t("add.lists")}
        value={tab}
        onChange={setTab}
        items={[
          { id: "recent", label: t("add.recent") },
          { id: "frequent", label: t("add.frequent") },
          { id: "search", label: t("add.results") },
        ]}
      />
      {pending && items.length === 0 ? <Spinner label={t("common:loading")} /> : null}
      {!pending && items.length === 0 ? <p className="py-4 text-center text-xs text-fg-muted">{empty}</p> : null}
      {items.length > 0 ? (
        <ul className="divide-y divide-line rounded-lg border border-line">
          {items.map(({ choice, hint }) => (
            <li key={choice.food.id}>
              <button
                type="button"
                onClick={() => {
                  onPick(choice);
                }}
                className="flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-accent-hover"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate text-sm text-fg">{choice.food.name}</span>
                  <span className="truncate text-[11px] text-fg-subtle">
                    {[choice.food.brand, hint].filter(Boolean).join(" · ")}
                  </span>
                </span>
                <span className="shrink-0 text-[11px] text-fg-muted">
                  {t("add.per100", { kcal: formatNumber(choice.food.nutrients?.kcal ?? 0, i18n.language) })}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** Props of {@link AmountForm}. */
interface AmountFormProps {
  readonly id: string;
  readonly choice: FoodChoice;
  readonly meal: Meal;
  readonly error: string | null;
  readonly onSubmit: (entry: {
    foodId: string;
    meal: Meal;
    amountG?: number;
    servings?: number;
    servingLabel?: string;
  }) => void;
}

/** Start values: the last amount (grams or servings), else one serving, else 100 g. */
function startAmount(choice: FoodChoice): { unit: string; value: number } {
  const servings = choice.food.servings ?? [];
  const last = servings.find((serving) => serving.label === choice.servingLabel);
  if (last !== undefined && choice.servings) {
    return { unit: last.label, value: choice.servings };
  }
  if (choice.amountG !== undefined) {
    return { unit: GRAMS, value: choice.amountG };
  }
  const first = servings[0];
  return first === undefined ? { unit: GRAMS, value: 100 } : { unit: first.label, value: 1 };
}

/** Amount (grams or servings with a stepper), meal and a preview of kcal and macros. */
function AmountForm({ id, choice, meal: initialMeal, error, onSubmit }: AmountFormProps) {
  const { t, i18n } = useTranslation("nutrition");
  const { food } = choice;
  const servings = food.servings ?? [];
  const [amount, setAmount] = useState(() => startAmount(choice));
  const [meal, setMeal] = useState<Meal>(initialMeal);
  const serving = servings.find((item) => item.label === amount.unit);
  const grams = serving === undefined ? amount.value : amount.value * serving.grams;
  const per100 = food.nutrients ?? {};
  const scaled = (code: string) => formatNumber(((per100[code] ?? 0) * grams) / 100, i18n.language);

  function changeUnit(unit: string) {
    const next = servings.find((item) => item.label === unit);
    if (next === undefined) {
      setAmount({ unit: GRAMS, value: Math.max(1, Math.round(grams)) });
    } else {
      setAmount({ unit, value: Math.max(0.5, Math.round((grams / next.grams) * 2) / 2) });
    }
  }

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (serving === undefined) {
      onSubmit({ foodId: food.id, meal, amountG: amount.value });
    } else {
      onSubmit({ foodId: food.id, meal, servings: amount.value, servingLabel: serving.label });
    }
  }

  return (
    <form id={id} onSubmit={submit} className="flex flex-col gap-4">
      <div>
        <p className="text-base text-fg">{food.name}</p>
        {food.brand ? <p className="text-xs text-fg-subtle">{food.brand}</p> : null}
      </div>
      {servings.length > 0 ? (
        <Tabs
          label={t("add.unit")}
          value={amount.unit}
          onChange={changeUnit}
          items={[
            { id: GRAMS, label: t("add.grams") },
            ...servings.map((item) => ({
              id: item.label,
              label: `${item.label} (${formatNumber(item.grams, i18n.language)} g)`,
            })),
          ]}
        />
      ) : null}
      <NumberStepper
        label={t("add.amount")}
        showLabel
        locale={i18n.language}
        value={amount.value}
        onChange={(value) => {
          setAmount((current) => ({ ...current, value }));
        }}
        step={serving === undefined ? 10 : 0.5}
        min={serving === undefined ? 1 : 0.5}
        max={serving === undefined ? 5000 : 100}
        decimals={serving === undefined ? 1 : 2}
        unit={serving === undefined ? "g" : `× ${serving.label}`}
      />
      <p className="text-center text-xs text-fg-muted" data-testid="amount-preview">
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
