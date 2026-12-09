// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

/** Traffic light of a muscle group: too little, optimal, too much. */
export type VolumeRating = "low" | "optimal" | "high";

/** One muscle group in a {@link MuscleVolumeList}. */
export interface MuscleVolumeItem {
  readonly group: string;
  readonly label: string;
  readonly sets: number;
  readonly rating: VolumeRating;
  /** Body region id (e.g. `legs`); groups of the same region are listed under one region row. */
  readonly region: string;
  readonly regionLabel: string;
  /**
   * Planned sets: then `sets` are the sets done so far and the row reads "done / planned"; `rating` colours the
   * planned number and `doneRating` the done number, the bar and the word.
   */
  readonly planned?: number;
  /** Rating of the done sets against the group's limits (with `planned`; default: `rating`). */
  readonly doneRating?: VolumeRating;
}

/** Props of {@link MuscleVolumeList}. */
export interface MuscleVolumeListProps {
  readonly items: readonly MuscleVolumeItem[];
  /** Accessible name of the list. */
  readonly label: string;
  /** Sets that fill the bar (e.g. 25 per week, 12 per session). */
  readonly scale: number;
}

const BAR: Readonly<Record<VolumeRating, string>> = {
  low: "bg-warning",
  optimal: "bg-success",
  high: "bg-danger",
};
const TEXT: Readonly<Record<VolumeRating, string>> = {
  low: "text-warning",
  optimal: "text-success",
  high: "text-danger",
};

/**
 * Working sets per muscle group, grouped by body region: a region row with the sum (no rating – the targets apply
 * per muscle), below it the groups indented with a traffic-light bar (yellow too little, green optimal, red too
 * much). With `planned` the rows show "done / planned", each number in its own colour: the done sets against the
 * group's limits (green from the lower limit on), the planned sets as planned.
 */
export function MuscleVolumeList({ items, label, scale }: MuscleVolumeListProps) {
  const { t, i18n } = useTranslation("common");
  const number = (value: number) => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(value);
  const regions: { id: string; label: string; items: MuscleVolumeItem[] }[] = [];
  for (const item of items) {
    const region = regions.find((entry) => entry.id === item.region);
    if (region === undefined) {
      regions.push({ id: item.region, label: item.regionLabel, items: [item] });
    } else {
      region.items.push(item);
    }
  }
  return (
    <ul aria-label={label} className="flex flex-col gap-2">
      {regions.map((region) => (
        <li key={region.id} className="flex flex-col gap-1">
          <div className="flex items-baseline justify-between text-xs">
            <span className="font-medium text-fg">{region.label}</span>
            <span className="text-fg-muted">{regionTotal(region.items, number, t)}</span>
          </div>
          <ul aria-label={region.label} className="flex flex-col gap-1 border-l border-line pl-3">
            {region.items.map((item) => {
              const done = item.doneRating ?? item.rating;
              return (
                <li key={item.group} className="grid grid-cols-[7rem_1fr_auto] items-center gap-2 text-xs">
                  <span className="truncate text-fg-muted">{item.label}</span>
                  <span className="relative h-1.5 overflow-hidden rounded-full bg-surface" aria-hidden="true">
                    {item.planned === undefined ? null : (
                      <span
                        className="absolute inset-y-0 left-0 rounded-full bg-fg-faint/30"
                        style={{ width: `${String(Math.min(100, (item.planned / scale) * 100))}%` }}
                      />
                    )}
                    <span
                      className={clsx("absolute inset-y-0 left-0 rounded-full", BAR[done])}
                      style={{ width: `${String(Math.min(100, (item.sets / scale) * 100))}%` }}
                    />
                  </span>
                  {item.planned === undefined ? (
                    <span className={clsx("min-w-20 text-right", TEXT[item.rating])}>
                      {number(item.sets)} · {t(`volume.rating.${item.rating}`)}
                    </span>
                  ) : (
                    <span className="min-w-20 text-right">
                      <span className={TEXT[done]} data-testid="volume-done">
                        {number(item.sets)}
                      </span>
                      <span className="text-fg-faint"> / </span>
                      <span className={TEXT[item.rating]} data-testid="volume-planned">
                        {number(item.planned)}
                      </span>
                      <span className={TEXT[done]}> · {t(`volume.rating.${done}`)}</span>
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        </li>
      ))}
    </ul>
  );
}

/** Sum of a region: "19 sets", or "6 / 12 sets" when the items are done/planned. */
function regionTotal(
  items: readonly MuscleVolumeItem[],
  number: (value: number) => string,
  t: (key: string, options: Record<string, unknown>) => string,
): string {
  const done = items.reduce((sum, item) => sum + item.sets, 0);
  if (items.every((item) => item.planned === undefined)) {
    return t("volume.sets", { count: done, sets: number(done) });
  }
  const planned = items.reduce((sum, item) => sum + (item.planned ?? 0), 0);
  return t("volume.sets", { count: planned, sets: `${number(done)} / ${number(planned)}` });
}
