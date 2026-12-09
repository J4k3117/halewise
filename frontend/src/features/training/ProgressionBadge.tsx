// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "../../lib/ui";
import type { Progression } from "./api";

const TREND_ICONS: Record<NonNullable<Progression["trend"]>, IconName> = {
  up: "trending-up",
  flat: "arrow-right",
  down: "trending-down",
};

/** Trend arrow of an exercise: better, about the same or worse than the time before (Epley 1RM, then volume). */
export function TrendIcon({ progression }: { readonly progression: Progression | null | undefined }) {
  const { t } = useTranslation("training");
  const trend = progression?.trend;
  if (trend === null || trend === undefined) {
    return null;
  }
  const label = t(`progression.${trend}`);
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className={clsx(
        "inline-grid shrink-0 place-items-center",
        trend === "up" ? "text-accent" : trend === "down" ? "text-danger" : "text-fg-muted",
      )}
    >
      <Icon name={TREND_ICONS[trend]} size={16} />
    </span>
  );
}
