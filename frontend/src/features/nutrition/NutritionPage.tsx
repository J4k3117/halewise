// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { describeError } from "../../lib/api";
import { Button, Icon, PageLayout, Spinner, Tabs } from "../../lib/ui";
import { AddFoodSheet, type AddMode } from "./AddFoodSheet";
import { useCopyDay, useDay, useDeleteEntry, type DiaryEntry, type Meal } from "./api";
import { BudgetSheet } from "./BudgetSheet";
import { DayNav } from "./DayNav";
import { EditEntrySheet } from "./EditEntrySheet";
import { isoDay, mealForHour, parseDay, shiftDay } from "./format";
import { MacroSummary } from "./MacroSummary";
import { MealList } from "./MealList";
import { MicroList } from "./MicroList";

type View = "macros" | "micros";

/** The add sheet: which meal and which tab to open with. */
interface Adding {
  readonly meal: Meal;
  readonly mode?: AddMode;
}

/**
 * Food diary of one day: date navigation, kcal and macros against the budget (or micronutrients against the DGE
 * reference values), the four meals with their entries and the add flow. `?day=YYYY-MM-DD` selects the day,
 * `?scan=1` opens the add sheet with the barcode scanner.
 */
export default function NutritionPage() {
  const { t } = useTranslation("nutrition");
  const [params, setParams] = useSearchParams();
  const today = isoDay(new Date());
  const requested = params.get("day");
  const day = requested !== null && parseDay(requested) !== null ? requested : today;
  const [view, setView] = useState<View>("macros");
  const [adding, setAdding] = useState<Adding | null>(() =>
    params.get("scan") === "1" ? { meal: mealForHour(new Date().getHours()), mode: "scan" } : null,
  );
  const [editing, setEditing] = useState<DiaryEntry | null>(null);
  const [budgetOpen, setBudgetOpen] = useState(false);
  const summary = useDay(day);
  const remove = useDeleteEntry();
  const copy = useCopyDay();

  function updateParams(change: (next: URLSearchParams) => void) {
    const next = new URLSearchParams(params);
    change(next);
    setParams(next, { replace: true });
  }

  function selectDay(next: string) {
    copy.reset();
    updateParams((search) => {
      if (next === today) {
        search.delete("day");
      } else {
        search.set("day", next);
      }
    });
  }

  let copyMessage: string | null = null;
  if (copy.data !== undefined) {
    copyMessage =
      copy.data.length === 0 ? t("actions.nothingToCopy") : t("actions.copied", { count: copy.data.length });
  }
  const error = remove.error ?? copy.error ?? summary.error;

  return (
    <PageLayout title={t("title")}>
      <div className="mx-auto flex max-w-content flex-col gap-5 px-4 py-6">
        <DayNav day={day} today={today} onChange={selectDay} />

        {summary.data === undefined ? (
          <Spinner label={t("common:loading")} />
        ) : (
          <>
            <Tabs
              label={t("view.label")}
              value={view}
              onChange={setView}
              items={[
                { id: "macros", label: t("view.macros") },
                { id: "micros", label: t("view.micros") },
              ]}
            />
            {view === "macros" ? <MacroSummary summary={summary.data} /> : <MicroList totals={summary.data.totals} />}

            <div className="flex flex-wrap items-center gap-2">
              <Button
                disabled={copy.isPending}
                onClick={() => {
                  copy.mutate({ sourceDay: shiftDay(day, -1), targetDay: day });
                }}
              >
                <Icon name="rotate-ccw" size={14} />
                {day === today ? t("actions.copyYesterday") : t("actions.copyPrevious")}
              </Button>
              <Button
                onClick={() => {
                  setBudgetOpen(true);
                }}
              >
                <Icon name="target" size={14} />
                {t("actions.budget")}
              </Button>
              {copyMessage === null ? null : (
                <span role="status" className="text-xs text-fg-muted">
                  {copyMessage}
                </span>
              )}
            </div>
            {error === null ? null : (
              <p role="alert" className="text-xs text-danger">
                {describeError(error, t)}
              </p>
            )}

            <MealList
              summary={summary.data}
              onAdd={(meal) => {
                setAdding({ meal });
              }}
              onEdit={setEditing}
              onDelete={(entry) => {
                remove.mutate(entry.id);
              }}
            />
          </>
        )}
      </div>

      {adding === null ? null : (
        <AddFoodSheet
          day={day}
          meal={adding.meal}
          startMode={adding.mode}
          onClose={() => {
            setAdding(null);
            if (params.has("scan")) {
              updateParams((search) => {
                search.delete("scan");
              });
            }
          }}
        />
      )}
      {editing === null ? null : (
        <EditEntrySheet
          entry={editing}
          onClose={() => {
            setEditing(null);
          }}
        />
      )}
      {budgetOpen && summary.data !== undefined ? (
        <BudgetSheet
          budget={summary.data.budget}
          onClose={() => {
            setBudgetOpen(false);
          }}
        />
      ) : null}
    </PageLayout>
  );
}
