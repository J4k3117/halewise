// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Tabs } from "../Tabs";
import { CHART_RANGES, type ChartRange } from "./range";

/** Props of {@link RangeTabs}. */
export interface RangeTabsProps {
  readonly value: ChartRange;
  readonly onChange: (range: ChartRange) => void;
  /** Offered ranges (default: all, `4W · 12W · 6M · 1J · Alles`). */
  readonly ranges?: readonly ChartRange[];
  /** Accessible name (default: "Zeitraum"). */
  readonly label?: string;
  readonly className?: string;
}

/** Time range switch above charts; pair it with `rangeStartDay` to filter the data. */
export function RangeTabs({ value, onChange, ranges = CHART_RANGES, label, className }: RangeTabsProps) {
  const { t } = useTranslation("common");
  return (
    <Tabs
      label={label ?? t("charts.range.label")}
      items={ranges.map((range) => ({ id: range, label: t(`charts.range.${range}`) }))}
      value={value}
      onChange={onChange}
      className={className}
    />
  );
}
