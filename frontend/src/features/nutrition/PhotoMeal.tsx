// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState, type ChangeEvent, type KeyboardEvent, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";

import { ApiError, describeError } from "../../lib/api";
import { Button, Icon, NumberStepper, Spinner, Tabs } from "../../lib/ui";
import { FoodPicker, type FoodChoice } from "./AddFoodSheet";
import {
  MEALS,
  useEstimateComponent,
  useEstimatePhoto,
  useRefinePhoto,
  type CompositeEntryIn,
  type Meal,
  type PhotoComponent,
  type PhotoEstimate,
} from "./api";
import { formatNumber } from "./format";
import { resizePhoto } from "./photo";

/** Problem code of the backend when the model gave no usable estimate. */
const ESTIMATE_FAILED = "estimate_failed";
/** Problem code of the backend when no (image-capable) language model is usable. */
const LLM_UNAVAILABLE = "llm_unavailable";

/**
 * German message for a failed photo request: no model, no usable answer, or the usual error texts.
 *
 * @param error - The thrown error.
 * @param t - Translation function of the nutrition namespace.
 * @returns Text to show.
 */
function photoError(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    if (error.problem?.code === LLM_UNAVAILABLE) {
      return t("nutrition:photo.noModel");
    }
    if (error.problem?.code === ESTIMATE_FAILED) {
      return error.problem.detail ?? t("nutrition:photo.failed");
    }
  }
  return describeError(error, t);
}

/** Props of {@link PhotoCapture}. */
export interface PhotoCaptureProps {
  /** Called with the shrunk photo (data URL) and the model's estimate. */
  readonly onEstimated: (image: string, estimate: PhotoEstimate) => void;
}

/** Take a photo (camera) or pick one (gallery); it is shrunk and estimated right away. */
export function PhotoCapture({ onEstimated }: PhotoCaptureProps) {
  const { t } = useTranslation("nutrition");
  const [reading, setReading] = useState(false);
  const [unreadable, setUnreadable] = useState(false);
  const estimate = useEstimatePhoto();

  async function picked(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file === undefined) {
      return;
    }
    setReading(true);
    setUnreadable(false);
    estimate.reset();
    let image: string;
    try {
      image = await resizePhoto(file);
    } catch {
      setUnreadable(true);
      return;
    } finally {
      setReading(false);
    }
    estimate.mutate(
      { image },
      {
        onSuccess: (result) => {
          onEstimated(image, result);
        },
      },
    );
  }

  if (estimate.isPending || reading) {
    return <Spinner label={t("photo.estimating")} />;
  }

  const button =
    "flex h-24 flex-1 cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border border-line text-sm text-fg hover:bg-accent-hover";
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-fg-muted">{t("photo.intro")}</p>
      <div className="flex gap-3">
        <label className={button}>
          <Icon name="camera" size={24} className="text-accent" />
          {t("photo.camera")}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            onChange={(event) => void picked(event)}
          />
        </label>
        <label className={button}>
          <Icon name="search" size={24} className="text-accent" />
          {t("photo.gallery")}
          <input type="file" accept="image/*" className="sr-only" onChange={(event) => void picked(event)} />
        </label>
      </div>
      {unreadable ? (
        <p role="alert" className="text-xs text-danger">
          {t("scan.photoUnreadable")}
        </p>
      ) : null}
      {estimate.error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {photoError(estimate.error, t)}
        </p>
      )}
    </div>
  );
}

type Confidence = NonNullable<PhotoComponent["confidence"]>;

/** Last key handed out to a review row (keys only need to be unique while the sheet is open). */
let lastKey = 0;

/** A new key for a review row. */
function newKey(): number {
  lastKey += 1;
  return lastKey;
}

/** A review row from a component of the estimate (nutrients turned into values per 100 g). */
function toRow(component: PhotoComponent): Row {
  const amount = component.amountG;
  return {
    key: newKey(),
    name: component.name,
    brand: component.brand ?? null,
    foodId: component.foodId ?? null,
    amountG: amount,
    per100: amount > 0 ? scale(component.nutrients, 10_000 / amount) : {},
    confidence: component.confidence ?? null,
  };
}

/** One component in the review: nutrients per 100 g, so changing the grams recomputes them. */
interface Row {
  readonly key: number;
  readonly name: string;
  readonly brand: string | null;
  readonly foodId: string | null;
  readonly amountG: number;
  readonly per100: Readonly<Record<string, number>>;
  readonly confidence: Confidence | null;
}

/** Nutrients of `grams` from values per 100 g (rounded to 0.001). */
function scale(per100: Readonly<Record<string, number>>, grams: number): Record<string, number> {
  return Object.fromEntries(
    Object.entries(per100).map(([code, value]) => [code, Math.round(((value * grams) / 100) * 1000) / 1000]),
  );
}

/** Sum of kcal and macros over the rows. */
function totalsOf(rows: readonly Row[]): Record<"kcal" | "protein" | "carbs" | "fat", number> {
  const totals = { kcal: 0, protein: 0, carbs: 0, fat: 0 };
  for (const row of rows) {
    for (const code of ["kcal", "protein", "carbs", "fat"] as const) {
      totals[code] += ((row.per100[code] ?? 0) * row.amountG) / 100;
    }
  }
  return totals;
}

/** Props of {@link PhotoReview}. */
export interface PhotoReviewProps {
  /** Form id, so the sheet footer can submit it. */
  readonly id: string;
  /** The photo as data URL (shown small, sent again with "Re-estimate"). */
  readonly image: string;
  readonly estimate: PhotoEstimate;
  readonly meal: Meal;
  /** Error of saving (shown below the form). */
  readonly error: string | null;
  /** Called with the composite entry to log (without day). */
  readonly onSubmit: (entry: CompositeEntryIn) => void;
}

/**
 * Review of a photo estimate: photo and live totals on top, then the components (grams, swap for a stored food,
 * remove), "+ Ingredient" (search or free text), a hint with "Re-estimate", the meal. Saving logs one entry whose
 * ingredients are stored foods (`foodId`) or estimates (name and nutrients).
 */
export function PhotoReview({ id, image, estimate, meal: initialMeal, error, onSubmit }: PhotoReviewProps) {
  const { t, i18n } = useTranslation("nutrition");
  const nameId = useId();
  const hintId = useId();
  const textId = useId();
  const [name, setName] = useState(estimate.name);
  const [rows, setRows] = useState<readonly Row[]>(() => estimate.components.map(toRow));
  const [note, setNote] = useState(estimate.note ?? null);
  const [meal, setMeal] = useState<Meal>(initialMeal);
  const [hint, setHint] = useState("");
  const [panel, setPanel] = useState<{ readonly swap: number } | "add" | null>(null);
  const [text, setText] = useState("");
  const refine = useRefinePhoto();
  const component = useEstimateComponent();
  const totals = totalsOf(rows);
  const fmt = (value: number) => formatNumber(value, i18n.language);
  const busy = refine.isPending || component.isPending;

  function update(key: number, change: Partial<Row>) {
    setRows((list) => list.map((row) => (row.key === key ? { ...row, ...change } : row)));
  }

  function swap(key: number, choice: FoodChoice) {
    const { food } = choice;
    update(key, { name: food.name, brand: food.brand ?? null, foodId: food.id, per100: food.nutrients ?? {} });
    setPanel(null);
  }

  function addFood(choice: FoodChoice) {
    const { food } = choice;
    const row: Row = {
      key: newKey(),
      name: food.name,
      brand: food.brand ?? null,
      foodId: food.id,
      amountG: choice.amountG ?? 100,
      per100: food.nutrients ?? {},
      confidence: null,
    };
    setRows((list) => [...list, row]);
    setPanel(null);
  }

  function addText() {
    const value = text.trim();
    if (value === "" || busy) {
      return;
    }
    component.mutate(value, {
      onSuccess: (result) => {
        setRows((list) => [...list, toRow(result)]);
        setText("");
        setPanel(null);
      },
    });
  }

  function estimateAgain() {
    if (busy || rows.length === 0) {
      return;
    }
    const value = hint.trim();
    refine.mutate(
      {
        name: name.trim() || null,
        image,
        ...(value === "" ? {} : { hint: value }),
        components: rows.map((row) => ({
          name: row.name,
          brand: row.brand,
          amountG: row.amountG,
          nutrients: scale(row.per100, row.amountG),
          foodId: row.foodId,
        })),
      },
      {
        onSuccess: (result) => {
          setName(result.name);
          setRows(result.components.map(toRow));
          setNote(result.note ?? null);
          setHint("");
        },
      },
    );
  }

  /** Enter in a field of this form runs its own action instead of saving. */
  function onEnter(action: () => void) {
    return (event: KeyboardEvent<HTMLInputElement>) => {
      if (event.key === "Enter") {
        event.preventDefault();
        action();
      }
    };
  }

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (rows.length === 0) {
      return;
    }
    const dish = name.trim() || (rows.length === 1 ? (rows[0]?.name ?? "") : t("photo.defaultName"));
    onSubmit({
      name: dish,
      meal,
      ingredients: rows.map((row) =>
        row.foodId === null
          ? {
              name: row.name,
              ...(row.brand === null ? {} : { brand: row.brand }),
              amountG: row.amountG,
              nutrients: { kcal: 0, ...scale(row.per100, row.amountG) },
            }
          : { foodId: row.foodId, amountG: row.amountG },
      ),
    });
  }

  const actionError = refine.error ?? component.error;
  return (
    <form id={id} onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex items-start gap-3">
        <img
          src={image}
          alt={t("photo.preview")}
          className="size-20 shrink-0 rounded-md border border-line object-cover"
        />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <label htmlFor={nameId} className="sr-only">
            {t("photo.name")}
          </label>
          <input
            id={nameId}
            value={name}
            maxLength={200}
            onChange={(event) => {
              setName(event.target.value);
            }}
            onKeyDown={onEnter(() => undefined)}
            className="h-9 rounded-md border border-line bg-main px-2 text-sm text-fg"
          />
          <p className="text-lg text-fg" data-testid="photo-kcal">
            {t("photo.totalKcal", { kcal: fmt(totals.kcal) })}
          </p>
          <p className="text-xs text-fg-muted" data-testid="photo-macros">
            {t("entry.macros", { protein: fmt(totals.protein), carbs: fmt(totals.carbs), fat: fmt(totals.fat) })}
          </p>
        </div>
      </div>
      {note === null ? null : <p className="text-xs text-fg-subtle">{note}</p>}

      <section aria-label={t("photo.components")} className="flex flex-col gap-2">
        <h3 className="text-xs text-fg-muted">{t("photo.components")}</h3>
        {rows.length === 0 ? <p className="text-xs text-fg-faint">{t("photo.noComponents")}</p> : null}
        <ul className="flex flex-col divide-y divide-line rounded-lg border border-line">
          {rows.map((row) => (
            <li key={row.key} className="flex flex-col gap-2 p-2.5" aria-label={row.name}>
              <div className="flex items-start gap-2">
                <div className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate text-sm text-fg">{row.name}</span>
                  <span className="truncate text-[11px] text-fg-subtle">
                    {[
                      row.brand,
                      t("photo.kcal", { kcal: fmt(((row.per100.kcal ?? 0) * row.amountG) / 100) }),
                      row.foodId === null ? t("estimated.label") : t("photo.fromDatabase"),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  {row.confidence === null || row.confidence === "high" ? null : (
                    <span
                      className={row.confidence === "low" ? "text-[11px] text-warning" : "text-[11px] text-fg-muted"}
                    >
                      {t(`photo.confidence.${row.confidence}`)}
                    </span>
                  )}
                </div>
                <NumberStepper
                  label={t("photo.amount", { name: row.name })}
                  locale={i18n.language}
                  value={row.amountG}
                  onChange={(value) => {
                    update(row.key, { amountG: value });
                  }}
                  step={5}
                  min={1}
                  max={5000}
                  decimals={1}
                  unit="g"
                  className="w-40 shrink-0"
                />
              </div>
              <div className="flex gap-2">
                <Button
                  size="md"
                  className="h-10"
                  onClick={() => {
                    setPanel(panel !== null && panel !== "add" && panel.swap === row.key ? null : { swap: row.key });
                  }}
                  aria-label={t("photo.swapLabel", { name: row.name })}
                >
                  <Icon name="search" size={14} />
                  {t("photo.swap")}
                </Button>
                <Button
                  size="md"
                  variant="ghost"
                  className="h-10 text-danger"
                  onClick={() => {
                    setRows((list) => list.filter((item) => item.key !== row.key));
                  }}
                  aria-label={t("photo.removeLabel", { name: row.name })}
                >
                  <Icon name="trash" size={14} />
                  {t("photo.remove")}
                </Button>
              </div>
              {panel !== null && panel !== "add" && panel.swap === row.key ? (
                <div className="rounded-lg border border-line p-2">
                  <p className="pb-2 text-xs text-fg-muted">{t("photo.swapHint", { grams: fmt(row.amountG) })}</p>
                  <FoodPicker
                    onPick={(choice) => {
                      swap(row.key, choice);
                    }}
                  />
                </div>
              ) : null}
            </li>
          ))}
        </ul>
        {panel === "add" ? (
          <div className="flex flex-col gap-3 rounded-lg border border-line p-2">
            <label htmlFor={textId} className="text-xs text-fg-muted">
              {t("photo.freeText")}
            </label>
            <div className="flex gap-2">
              <input
                id={textId}
                value={text}
                maxLength={200}
                placeholder={t("photo.freeTextPlaceholder")}
                onChange={(event) => {
                  setText(event.target.value);
                }}
                onKeyDown={onEnter(addText)}
                className="h-11 min-w-0 flex-1 rounded-lg border border-line bg-main px-3 text-base text-fg placeholder:text-fg-faint"
              />
              <Button size="md" className="h-11" disabled={busy || text.trim() === ""} onClick={addText}>
                {t("photo.estimateText")}
              </Button>
            </div>
            <p className="text-xs text-fg-muted">{t("photo.orSearch")}</p>
            <FoodPicker onPick={addFood} />
          </div>
        ) : (
          <Button
            size="md"
            className="h-10 self-start"
            onClick={() => {
              setPanel("add");
            }}
          >
            <Icon name="plus" size={16} />
            {t("photo.addComponent")}
          </Button>
        )}
      </section>

      <div className="flex flex-col gap-2">
        <label htmlFor={hintId} className="text-xs text-fg-muted">
          {t("photo.hint")}
        </label>
        <div className="flex gap-2">
          <input
            id={hintId}
            value={hint}
            maxLength={500}
            placeholder={t("photo.hintPlaceholder")}
            onChange={(event) => {
              setHint(event.target.value);
            }}
            onKeyDown={onEnter(estimateAgain)}
            className="h-11 min-w-0 flex-1 rounded-lg border border-line bg-main px-3 text-base text-fg placeholder:text-fg-faint"
          />
          <Button size="md" className="h-11" disabled={busy || rows.length === 0} onClick={estimateAgain}>
            <Icon name="rotate-ccw" size={16} />
            {t("photo.again")}
          </Button>
        </div>
      </div>
      {busy ? <Spinner label={t("photo.estimating")} /> : null}
      {actionError === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {photoError(actionError, t)}
        </p>
      )}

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
