// SPDX-License-Identifier: AGPL-3.0-only

import type { ComponentType } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { useAvailability } from "../../lib/feature";
import { CHART_RANGES, PageLayout, RangeTabs, rangeStartDay, Spinner, Tabs, type ChartRange } from "../../lib/ui";
import { useStatsToday } from "./api";
import { BodyTab } from "./BodyTab";
import { NutritionTab } from "./NutritionTab";
import { RelationsTab } from "./RelationsTab";
import { TrainingTab, type TabProps } from "./TrainingTab";

/** Tabs of the page; the id is the value of `?tab=`. */
const TABS = [
  { id: "training", requires: ["training"], view: TrainingTab },
  { id: "nutrition", requires: ["nutrition"], view: NutritionTab },
  { id: "body", requires: ["body"], view: BodyTab },
  { id: "relations", requires: ["nutrition", "body"], view: RelationsTab },
] as const satisfies readonly { id: string; requires: readonly string[]; view: ComponentType<TabProps> }[];

type TabId = (typeof TABS)[number]["id"];

const DEFAULT_RANGE: ChartRange = "12w";

/** Statistics: all detailed analyses (training, nutrition, body, relations) over a chosen range. */
export default function StatsPage() {
  const { t } = useTranslation("stats");
  const available = useAvailability();
  const [params, setParams] = useSearchParams();
  const today = useStatsToday();

  const tabs = TABS.filter((tab) => available(tab.requires));
  const active = tabs.find((tab) => tab.id === params.get("tab")) ?? tabs[0];
  const rangeParam = params.get("range");
  const range = CHART_RANGES.find((item) => item === rangeParam) ?? DEFAULT_RANGE;

  const update = (key: "tab" | "range", value: string) => {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        next.set(key, value);
        return next;
      },
      { replace: true },
    );
  };

  const View = active?.view;
  return (
    <PageLayout title={t("title")}>
      <div className="mx-auto flex max-w-content flex-col gap-4 px-4 py-4">
        <div className="flex flex-col gap-2">
          <Tabs<TabId>
            label={t("tabs.label")}
            items={tabs.map((tab) => ({ id: tab.id, label: t(`tabs.${tab.id}`) }))}
            value={active?.id ?? "training"}
            onChange={(id) => {
              update("tab", id);
            }}
          />
          <RangeTabs
            value={range}
            onChange={(next) => {
              update("range", next);
            }}
          />
        </div>
        {View === undefined ? <p className="text-sm text-fg-muted">{t("noModules")}</p> : null}
        {View !== undefined && today.data === undefined ? (
          today.isError ? (
            <p className="text-sm text-danger">{t("error")}</p>
          ) : (
            <Spinner label={t("common:loading")} />
          )
        ) : null}
        {View === undefined || today.data === undefined ? null : (
          <div role="tabpanel" aria-label={t(`tabs.${active?.id ?? "training"}`)}>
            <View start={rangeStartDay(range, today.data)} today={today.data} />
          </div>
        )}
      </div>
    </PageLayout>
  );
}
