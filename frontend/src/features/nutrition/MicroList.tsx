// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { ProgressBar, Spinner } from "../../lib/ui";
import { useNutrients, type NutrientInfo } from "./api";
import { decimalsFor, formatNumber } from "./format";

/** Groups shown in the micronutrient view, in this order. */
const GROUPS = ["vitamin", "mineral", "macro"] as const;

/** Props of {@link MicroList}. */
export interface MicroListProps {
  /** Totals of the day (code → amount). */
  readonly totals: Readonly<Record<string, number | undefined>>;
}

/** Every nutrient with a DGE reference value: the day's amount in percent of the reference (Cronometer style). */
export function MicroList({ totals }: MicroListProps) {
  const { t, i18n } = useTranslation("nutrition");
  const nutrients = useNutrients();
  if (nutrients.data === undefined) {
    return <Spinner label={t("common:loading")} />;
  }
  const withReference = nutrients.data.filter(
    (info): info is NutrientInfo & { reference: number } => typeof info.reference === "number" && info.reference > 0,
  );
  return (
    <section className="flex flex-col gap-5">
      <p className="text-xs text-fg-subtle">{t("micro.hint")}</p>
      {GROUPS.map((group) => {
        const items = withReference.filter((info) => info.group === group);
        if (items.length === 0) {
          return null;
        }
        return (
          <div key={group} className="flex flex-col gap-3">
            <h3 className="text-xs text-fg-muted">{t(`micro.group.${group}`)}</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              {items.map((info) => {
                const value = totals[info.code] ?? 0;
                const percent = Math.round((value / info.reference) * 100);
                const amount = formatNumber(value, i18n.language, decimalsFor(value));
                const max = formatNumber(info.reference, i18n.language, decimalsFor(info.reference));
                const limit = info.upperLimit === true;
                return (
                  <ProgressBar
                    key={info.code}
                    label={t(`nutrients.${info.code}`, { defaultValue: info.label })}
                    // a target may be exceeded (no red bar); an upper limit may not
                    value={limit ? value : Math.min(value, info.reference)}
                    max={info.reference}
                    colorClass={limit ? "bg-warning" : "bg-success"}
                    valueText={
                      limit
                        ? t("micro.limit", { value: amount, max, unit: info.unit })
                        : t("micro.value", { value: amount, max, unit: info.unit, percent })
                    }
                  />
                );
              })}
            </div>
          </div>
        );
      })}
    </section>
  );
}
