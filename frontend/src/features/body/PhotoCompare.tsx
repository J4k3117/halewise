// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Tabs } from "../../lib/ui";
import type { PhotoPose, ProgressPhoto } from "./api";
import { formatDay } from "./format";
import { photoUrl, POSES } from "./photos";

/** Props of {@link PhotoCompare}. */
export interface PhotoCompareProps {
  /** All photos, oldest first. */
  readonly photos: readonly ProgressPhoto[];
}

/**
 * Before/after comparison of one pose: both photos on top of each other, a slider reveals the "after" photo from the
 * right. Defaults to the oldest and the newest photo. Renders nothing until one pose has two photos.
 */
export function PhotoCompare({ photos }: PhotoCompareProps) {
  const { t, i18n } = useTranslation("body");
  const beforeId = useId();
  const afterId = useId();
  const poses = POSES.filter((pose) => photos.filter((photo) => photo.pose === pose).length > 1);
  const [chosenPose, setPose] = useState<PhotoPose | null>(null);
  const [chosen, setChosen] = useState<{ before?: string; after?: string }>({});
  const [position, setPosition] = useState(50);
  const pose = chosenPose !== null && poses.includes(chosenPose) ? chosenPose : poses[0];
  if (pose === undefined) {
    return null;
  }
  const ofPose = photos.filter((photo) => photo.pose === pose);
  const before = ofPose.find((photo) => photo.id === chosen.before) ?? ofPose[0];
  const after = ofPose.find((photo) => photo.id === chosen.after) ?? ofPose.at(-1);
  if (before === undefined || after === undefined) {
    return null;
  }
  const options = ofPose.map((photo) => (
    <option key={photo.id} value={photo.id}>
      {formatDay(photo.day, i18n.language)}
    </option>
  ));

  return (
    <section aria-labelledby="photo-compare-heading" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="photo-compare-heading" className="text-xs text-fg-muted">
          {t("photos.compare.title")}
        </h3>
        <Tabs
          label={t("photos.compare.pose")}
          items={poses.map((id) => ({ id, label: t(`photos.pose.${id}`) }))}
          value={pose}
          onChange={(id) => {
            setPose(id);
            setChosen({});
          }}
        />
      </div>
      <div className="flex flex-wrap gap-3 text-xs text-fg-muted">
        <label htmlFor={beforeId} className="flex items-center gap-2">
          {t("photos.compare.before")}
          <select
            id={beforeId}
            value={before.id}
            onChange={(event) => {
              setChosen({ ...chosen, before: event.target.value });
            }}
            className="rounded-md border border-line bg-panel px-2 py-1 text-fg"
          >
            {options}
          </select>
        </label>
        <label htmlFor={afterId} className="flex items-center gap-2">
          {t("photos.compare.after")}
          <select
            id={afterId}
            value={after.id}
            onChange={(event) => {
              setChosen({ ...chosen, after: event.target.value });
            }}
            className="rounded-md border border-line bg-panel px-2 py-1 text-fg"
          >
            {options}
          </select>
        </label>
      </div>
      <div className="relative mx-auto aspect-[3/4] w-full max-w-sm overflow-hidden rounded-lg border border-line bg-black">
        <img
          src={photoUrl(before.id)}
          alt={t("photos.compare.beforeAlt", { day: formatDay(before.day, i18n.language) })}
          className="absolute inset-0 size-full object-contain"
        />
        <img
          src={photoUrl(after.id)}
          alt={t("photos.compare.afterAlt", { day: formatDay(after.day, i18n.language) })}
          style={{ clipPath: `inset(0 0 0 ${String(position)}%)` }}
          className="absolute inset-0 size-full object-contain"
        />
        <span
          aria-hidden="true"
          style={{ left: `${String(position)}%` }}
          className="pointer-events-none absolute inset-y-0 w-0.5 -translate-x-1/2 bg-accent"
        />
      </div>
      <input
        type="range"
        min={0}
        max={100}
        value={position}
        aria-label={t("photos.compare.slider")}
        onChange={(event) => {
          setPosition(Number(event.target.value));
        }}
        className="mx-auto h-8 w-full max-w-sm accent-accent"
      />
    </section>
  );
}
