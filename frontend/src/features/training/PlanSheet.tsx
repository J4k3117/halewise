// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Sheet } from "../../lib/ui";
import { useCreatePlan, useUpdatePlan, type Plan } from "./api";
import { NameForm } from "./NameForm";

/** Props of {@link PlanSheet}. */
export interface PlanSheetProps {
  readonly plans: readonly Plan[];
  readonly onClose: () => void;
}

/** Bottom sheet: make another plan the active one or create a new plan. */
export function PlanSheet({ plans, onClose }: PlanSheetProps) {
  const { t } = useTranslation("training");
  const update = useUpdatePlan();
  const create = useCreatePlan();

  return (
    <Sheet title={t("plan.switch")} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <ul aria-label={t("plan.plans")} className="flex flex-col gap-2">
          {plans.map((plan) => (
            <li key={plan.id}>
              <button
                type="button"
                aria-label={t("plan.activate", { name: plan.name })}
                aria-pressed={plan.active}
                onClick={() => {
                  update.mutate({ planId: plan.id, active: true }, { onSuccess: onClose });
                }}
                className="flex min-h-12 w-full items-center justify-between gap-2 rounded-xl border border-line px-4 text-left text-fg hover:bg-accent-hover aria-pressed:border-accent"
              >
                <span className="truncate">{plan.name}</span>
                {plan.active ? <span className="text-xs text-accent">{t("plan.active")}</span> : null}
              </button>
            </li>
          ))}
        </ul>
        <div className="flex flex-col gap-2">
          <h3 className="text-xs text-fg-muted">{t("plan.new")}</h3>
          <NameForm
            label={t("plan.nameLabel")}
            placeholder={t("plan.namePlaceholder")}
            submitLabel={t("plan.create")}
            pending={create.isPending}
            onSubmit={(name) => {
              create.mutate({ name, active: true }, { onSuccess: onClose });
            }}
          />
        </div>
      </div>
    </Sheet>
  );
}
