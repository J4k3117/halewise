// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Button, Icon, Spinner } from "../../lib/ui";
import { useFood, useNutrients, type DiaryEntry, type NutrientInfo } from "./api";
import { decimalsFor, formatNumber } from "./format";

/** Energy and macros shown per 100 g, in this order. */
const MAIN = ["kcal", "protein", "fat", "saturated_fat", "carbs", "sugar", "fiber", "salt"] as const;
/** Micronutrient groups, in this order (everything not in {@link MAIN}). */
const MICRO_GROUPS = ["vitamin", "mineral", "other"] as const;

/** Props of {@link EntryDetails}. */
export interface EntryDetailsProps {
  readonly entry: DiaryEntry;
  readonly onEdit: () => void;
  /** Splits a logged meal into its ingredients (only offered for meals). */
  readonly onExplode?: () => void;
}

/**
 * Details of a diary entry, shown below it: energy and macros per 100 g and the micronutrients known for the food
 * (per 100 g and as share of the DGE reference for the logged amount). Values come from the entry's nutrient
 * snapshot, scaled back to 100 g.
 */
export function EntryDetails({ entry, onEdit, onExplode }: EntryDetailsProps) {
  const { t, i18n } = useTranslation("nutrition");
  const nutrients = useNutrients();
  const food = useFood(entry.foodId);
  const sourceUrl = food.data?.sourceUrl ?? null;
  const per100 = (code: string): number | undefined => {
    const value = entry.nutrients[code];
    return value === undefined || entry.amountG <= 0 ? undefined : (value / entry.amountG) * 100;
  };
  const number = (value: number) => formatNumber(value, i18n.language, decimalsFor(value));
  const label = (info: NutrientInfo) => t(`nutrients.${info.code}`, { defaultValue: info.label });

  if (nutrients.data === undefined) {
    return <Spinner label={t("common:loading")} />;
  }
  const infos = new Map(nutrients.data.map((info) => [info.code, info]));
  const micros = nutrients.data.filter((info) => !(MAIN as readonly string[]).includes(info.code));
  const known = micros.filter((info) => entry.nutrients[info.code] !== undefined);
  const unknown = micros.length - known.length;

  const ingredients = entry.ingredients ?? [];
  return (
    <div className="flex flex-col gap-3 bg-surface px-3 py-3 text-xs">
      {entry.estimated ? <p className="text-[11px] text-fg-faint">{t("estimated.hint")}</p> : null}
      {ingredients.length === 0 ? null : (
        <section aria-label={t("meals.entryIngredients")}>
          <h3 className="mb-1 text-[11px] text-fg-muted">
            {t("meals.entryIngredients")}
            {entry.servings
              ? ` · ${t("meals.entryPortions", { portions: formatNumber(entry.servings, i18n.language, 2) })}`
              : null}
          </h3>
          <ul className="flex flex-col gap-0.5">
            {ingredients.map((item, index) => (
              <li key={`${item.foodId ?? item.foodName}-${String(index)}`} className="flex justify-between gap-2">
                <span className="truncate text-fg">
                  {item.foodName}
                  {item.estimated ? <span className="text-fg-faint"> · {t("estimated.label")}</span> : null}
                </span>
                <span className="shrink-0 text-fg-muted">
                  {formatNumber(item.amountG, i18n.language)} g ·{" "}
                  {formatNumber(item.nutrients.kcal ?? 0, i18n.language)} {t("common:kcal")}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label={t("details.per100")}>
        <h3 className="mb-1 text-[11px] text-fg-muted">{t("details.per100")}</h3>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
          {MAIN.map((code) => {
            const info = infos.get(code);
            const value = per100(code);
            return (
              <div key={code} className="flex justify-between gap-2">
                <dt className="text-fg-muted">{info === undefined ? code : label(info)}</dt>
                <dd className="text-fg">
                  {value === undefined
                    ? t("details.unknown")
                    : `${number(value)} ${code === "kcal" ? t("common:kcal") : (info?.unit ?? "g")}`}
                </dd>
              </div>
            );
          })}
        </dl>
      </section>

      {known.length === 0 ? (
        <p className="text-fg-faint">{t("details.noMicros")}</p>
      ) : (
        MICRO_GROUPS.map((group) => {
          const items = known.filter((info) => info.group === group);
          if (items.length === 0) {
            return null;
          }
          return (
            <section key={group} aria-label={t(`details.group.${group}`)}>
              <h3 className="mb-1 text-[11px] text-fg-muted">{t(`details.group.${group}`)}</h3>
              <dl className="grid grid-cols-1 gap-y-1 sm:grid-cols-2 sm:gap-x-4">
                {items.map((info) => {
                  const amount = entry.nutrients[info.code] ?? 0;
                  const percent =
                    typeof info.reference === "number" && info.reference > 0
                      ? Math.round((amount / info.reference) * 100)
                      : null;
                  return (
                    <div key={info.code} className="flex justify-between gap-2">
                      <dt className="text-fg-muted">{label(info)}</dt>
                      <dd className="text-fg">
                        {t("details.micro", { value: number(per100(info.code) ?? 0), unit: info.unit })}
                        {percent === null ? null : (
                          <span className="text-fg-faint"> · {t("details.percent", { percent })}</span>
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </section>
          );
        })
      )}
      {unknown > 0 && known.length > 0 ? (
        <p className="text-[11px] text-fg-faint">{t("details.missing", { count: unknown })}</p>
      ) : null}

      {sourceUrl === null ? null : (
        <p className="text-[11px] text-fg-muted">
          {t("details.source")}{" "}
          <a href={sourceUrl} target="_blank" rel="noreferrer noopener" className="text-accent underline">
            {sourceHost(sourceUrl)}
          </a>
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        {ingredients.length === 0 || onExplode === undefined ? null : (
          <Button
            size="md"
            className="h-10"
            aria-label={t("meals.explodeLabel", { name: entry.foodName })}
            onClick={onExplode}
          >
            <Icon name="list-checks" size={14} />
            {t("meals.explode")}
          </Button>
        )}
        <Button size="md" className="h-10" onClick={onEdit}>
          <Icon name="pen-line" size={14} />
          {t("entry.edit", { name: entry.foodName })}
        </Button>
      </div>
    </div>
  );
}

/** Host of a URL for display (the URL itself if it cannot be parsed). */
function sourceHost(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}
