// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Icon, Sparkline, type IconName } from "../../lib/ui";
import { useDashboard, type Today } from "./api";
import { Card } from "./Card";
import { formatNumber } from "./format";

/** Below this change per week (kg) the trend counts as stable. */
const STABLE_KG = 0.05;

function direction(change: number): { icon: IconName; key: "up" | "down" | "stable" } {
  if (change > STABLE_KG) {
    return { icon: "trending-up", key: "up" };
  }
  if (change < -STABLE_KG) {
    return { icon: "trending-down", key: "down" };
  }
  return { icon: "minus", key: "stable" };
}

/** "Gewichtstrend": trend weight, kg per week with an arrow, sparkline of 30 days, hint if not weighed today. */
export function WeightCard({ today }: { readonly today: Today }) {
  const { t, i18n } = useTranslation("home");
  const dashboard = useDashboard();
  const points = dashboard.data?.weight ?? [];
  const last = points.at(-1);
  const weighedToday = last?.day === today.day;
  const trend = today.trendKg ?? null;
  const change = today.trendChangeWeekKg ?? null;
  const dir = change === null ? null : direction(change);

  return (
    <Card id="home-weight" title={t("weight.title")} icon="scale" link={{ to: "/weight", label: t("weight.more") }}>
      {trend === null ? (
        <p className="text-sm text-fg-muted">{t("weight.empty")}</p>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex items-end justify-between gap-3">
            <p className="text-2xl text-fg" data-testid="home-trend-kg">
              {formatNumber(trend, i18n.language, 1)} <span className="text-sm text-fg-muted">kg</span>
            </p>
            {change === null || dir === null ? null : (
              <p className="flex items-center gap-1 text-sm text-fg" data-testid="home-trend-rate">
                <Icon name={dir.icon} size={18} aria-label={t(`weight.direction.${dir.key}`)} role="img" />
                <span>
                  {t("weight.perWeek", {
                    value: `${change > 0 ? "+" : ""}${formatNumber(change, i18n.language, 1)}`,
                  })}
                </span>
              </p>
            )}
          </div>
          <Sparkline label={t("weight.sparkline")} values={points.map((point) => point.trendKg)} height={48} />
        </div>
      )}
      {dashboard.data !== undefined && !weighedToday ? (
        <p className="mt-3 text-xs text-warning">{t("weight.notWeighedToday")}</p>
      ) : null}
    </Card>
  );
}
