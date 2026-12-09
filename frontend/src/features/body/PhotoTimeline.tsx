// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Icon, useConfirm } from "../../lib/ui";
import { useDeletePhoto, type ProgressPhoto } from "./api";
import { formatDay } from "./format";
import { groupByWeek, isoWeek, photoUrl, POSES } from "./photos";

/** Props of {@link PhotoTimeline}. */
export interface PhotoTimelineProps {
  /** All photos, oldest first. */
  readonly photos: readonly ProgressPhoto[];
}

/** Progress photos by week, newest week first: one row per week with front, side and back. */
export function PhotoTimeline({ photos }: PhotoTimelineProps) {
  const { t, i18n } = useTranslation("body");
  const remove = useDeletePhoto();
  const { confirm, dialog } = useConfirm();
  const weeks = groupByWeek(photos);
  if (weeks.length === 0) {
    return null;
  }

  const askDelete = async (photo: ProgressPhoto) => {
    const label = t("photos.deleteQuestion", {
      pose: t(`photos.pose.${photo.pose}`),
      day: formatDay(photo.day, i18n.language),
    });
    if (await confirm({ message: label, confirmLabel: t("photos.delete"), danger: true })) {
      remove.mutate(photo.id);
    }
  };

  return (
    <section aria-labelledby="photo-timeline-heading" className="flex flex-col gap-2">
      <h3 id="photo-timeline-heading" className="text-xs text-fg-muted">
        {t("photos.timeline")}
      </h3>
      <ul aria-labelledby="photo-timeline-heading" className="flex flex-col gap-3">
        {weeks.map((week) => (
          <li key={week.start} className="rounded-lg border border-line p-2">
            <p className="mb-2 text-xs text-fg-muted">
              {t("photos.week", { week: isoWeek(week.start), day: formatDay(week.start, i18n.language) })}
            </p>
            <div className="grid grid-cols-3 gap-2">
              {POSES.map((pose) => {
                const photo = week.photos[pose];
                return (
                  <figure key={pose} className="relative">
                    {photo === undefined ? (
                      <div className="grid aspect-[3/4] place-items-center rounded-md border border-dashed border-line text-xs text-fg-faint">
                        –
                      </div>
                    ) : (
                      <>
                        <img
                          src={photoUrl(photo.id)}
                          alt={t("photos.alt", {
                            pose: t(`photos.pose.${pose}`),
                            day: formatDay(photo.day, i18n.language),
                          })}
                          loading="lazy"
                          className="aspect-[3/4] w-full rounded-md bg-black object-cover"
                        />
                        <button
                          type="button"
                          aria-label={t("photos.deleteLabel", {
                            pose: t(`photos.pose.${pose}`),
                            day: formatDay(photo.day, i18n.language),
                          })}
                          onClick={() => {
                            void askDelete(photo);
                          }}
                          className="absolute top-1 right-1 grid size-8 place-items-center rounded-md bg-black/60 text-white hover:text-danger"
                        >
                          <Icon name="trash" size={14} />
                        </button>
                      </>
                    )}
                    <figcaption className="mt-1 text-center text-[11px] text-fg-subtle">
                      {t(`photos.pose.${pose}`)}
                    </figcaption>
                  </figure>
                );
              })}
            </div>
          </li>
        ))}
      </ul>
      {dialog}
    </section>
  );
}
