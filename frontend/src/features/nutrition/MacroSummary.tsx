// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { ProgressBar } from "../../lib/ui";
import type { DaySummary } from "./api";
import { formatNumber } from "./format";

/** The four budget bars: code, colour class and unit. */
const BARS = [
  { code: "kcal", color: "bg-accent", unit: "kcal" },
  { code: "protein", color: "bg-protein", unit: "g" },
  { code: "carbs", color: "bg-carbs", unit: "g" },
  { code: "fat", color: "bg-fat", unit: "g" },
] as const;

/** Props of {@link MacroSummary}. */
export interface MacroSummaryProps {
  readonly summary: DaySummary;
}

/** kcal eaten and left, plus kcal, protein, carbs and fat as bars against the budget. */
export function MacroSummary({ summary }: MacroSummaryProps) {
  const { t, i18n } = useTranslation("nutrition");
  const n = (value: number) => formatNumber(value, i18n.language);
  const eaten = summary.totals.kcal ?? 0;
  const left = summary.remaining.kcal;
  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-3xl text-fg" data-testid="kcal-eaten">
          {t("summary.eaten", { eaten: n(eaten), budget: n(summary.budget.kcal) })}
        </p>
        <p className={left < 0 ? "text-sm text-danger" : "text-sm text-fg-muted"} data-testid="kcal-left">
          {left < 0 ? t("summary.over", { kcal: n(-left) }) : t("summary.left", { kcal: n(left) })}
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {BARS.map((bar) => {
          const value = summary.totals[bar.code] ?? 0;
          const max = summary.budget[bar.code];
          return (
            <ProgressBar
              key={bar.code}
              label={t(`macro.${bar.code}`)}
              value={value}
              max={max}
              colorClass={bar.color}
              valueText={t("macro.value", { value: n(value), max: n(max), unit: bar.unit })}
            />
          );
        })}
      </div>
    </section>
  );
}
