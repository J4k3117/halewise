// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { describeError } from "../../lib/api";
import { Button, NumberStepper, Sheet } from "../../lib/ui";
import { useSetBudget, type Budget } from "./api";
import { formatNumber } from "./format";

/** Fields of the budget form: key, stepper step and unit. */
const FIELDS = [
  { key: "kcal", step: 50, max: 20000, unit: "kcal" },
  { key: "protein", step: 5, max: 1000, unit: "g" },
  { key: "carbs", step: 5, max: 2000, unit: "g" },
  { key: "fat", step: 5, max: 1000, unit: "g" },
] as const;

/** Props of {@link BudgetSheet}. */
export interface BudgetSheetProps {
  readonly budget: Budget;
  readonly onClose: () => void;
}

/** Edit the daily budget: kcal and the three macros. */
export function BudgetSheet({ budget, onClose }: BudgetSheetProps) {
  const { t, i18n } = useTranslation("nutrition");
  const [values, setValues] = useState<Budget>(budget);
  const save = useSetBudget();
  const fromMacros = values.protein * 4 + values.carbs * 4 + values.fat * 9;
  return (
    <Sheet
      title={t("budget.title")}
      onClose={onClose}
      footer={
        <Button
          variant="primary"
          size="md"
          disabled={save.isPending}
          onClick={() => {
            save.mutate(values, { onSuccess: onClose });
          }}
        >
          {t("budget.save")}
        </Button>
      }
    >
      <div className="flex flex-col gap-4">
        {FIELDS.map((field) => (
          <NumberStepper
            key={field.key}
            label={t(`budget.${field.key}`)}
            showLabel
            locale={i18n.language}
            value={values[field.key]}
            onChange={(value) => {
              setValues((current) => ({ ...current, [field.key]: value }));
            }}
            step={field.step}
            min={0}
            max={field.max}
            decimals={0}
            unit={field.unit}
          />
        ))}
        <p className="text-xs text-fg-muted">
          {t("budget.fromMacros", { kcal: formatNumber(fromMacros, i18n.language) })}
        </p>
        {save.error === null ? null : (
          <p role="alert" className="text-xs text-danger">
            {describeError(save.error, t)}
          </p>
        )}
      </div>
    </Sheet>
  );
}
