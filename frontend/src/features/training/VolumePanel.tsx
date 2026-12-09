// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { MuscleVolumeList } from "../../lib/ui";
import type { VolumeAnalysis } from "./api";

/**
 * Planned working sets per muscle group, grouped by body region, as traffic-light bars: yellow too little, green
 * optimal, red too much. Visible while editing, before anything is trained.
 */
export function VolumePanel({ volume, id }: { readonly volume: VolumeAnalysis; readonly id: string }) {
  const { t } = useTranslation("training");
  const per = volume.per === "week" ? "week" : "session";
  const weekly = volume.per === "week";
  const scale = Math.max(
    volume.maxSets * 1.25,
    ...volume.groups.map((item) => Math.max(item.sets, item.doneSets ?? 0)),
  );
  return (
    <section className="flex flex-col gap-2">
      <h3 id={id} className="text-xs text-fg-muted">
        {t(`volume.title.${per}`)}
      </h3>
      {weekly ? <p className="-mt-1 text-[11px] text-fg-faint">{t("volume.doneOfPlanned")}</p> : null}
      {volume.groups.length === 0 ? (
        <p className="text-sm text-fg-muted">{t("volume.empty")}</p>
      ) : (
        <MuscleVolumeList
          label={t(`volume.title.${per}`)}
          scale={scale}
          items={volume.groups.map((item) => ({
            group: item.group,
            label: t(`groups.${item.group}`),
            ...(weekly
              ? { sets: item.doneSets ?? 0, planned: item.sets, doneRating: item.doneRating ?? undefined }
              : { sets: item.sets }),
            rating: item.rating,
            region: item.region ?? "other",
            regionLabel: item.region === null || item.region === undefined ? "" : t(`regions.${item.region}`),
          }))}
        />
      )}
      <p className="text-[11px] text-fg-faint">
        {volume.minSets === null || volume.minSets === undefined
          ? t("volume.limitSession", { max: volume.maxSets })
          : t("volume.limitWeek", { min: volume.minSets, max: volume.maxSets })}
      </p>
    </section>
  );
}
