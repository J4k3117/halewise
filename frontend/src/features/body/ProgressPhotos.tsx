// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "../../lib/ui";
import { usePhotos, usePhotoStatus, type PhotoPose, type PhotoStatus } from "./api";
import { PhotoAssessmentCard } from "./PhotoAssessmentCard";
import { PhotoCaptureSheet } from "./PhotoCaptureSheet";
import { PhotoCompare } from "./PhotoCompare";
import { lastPhotoDay, latestOfPose, photoUrl, POSES } from "./photos";
import { PhotoTimeline } from "./PhotoTimeline";

/**
 * Section "Fortschritt" of the weight page: weekly photos (front, side, back) with the last photo of the same pose as
 * ghost image, the rough AI assessment, a before/after comparison and the timeline by week. The photos stay on the own
 * server unless the user asks for an assessment.
 */
export function ProgressPhotos() {
  const { t } = useTranslation("body");
  const photos = usePhotos();
  const status = usePhotoStatus();
  const [pose, setPose] = useState<PhotoPose | null>(null);
  const all = photos.data ?? [];
  const statusText = ({ due, daysSince, intervalDays }: PhotoStatus) => {
    if (daysSince === null || daysSince === undefined) {
      return t("photos.status.none");
    }
    return due
      ? t("photos.status.due", { count: daysSince })
      : t("photos.status.next", { count: (intervalDays ?? 7) - daysSince });
  };

  return (
    <section aria-labelledby="progress-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="progress-heading" className="text-xs text-fg-muted">
          {t("photos.title")}
        </h2>
        {status.data === undefined ? null : (
          <p
            data-testid="photo-status"
            className={status.data.due ? "flex items-center gap-1 text-sm text-accent" : "text-sm text-fg"}
          >
            {status.data.due ? <Icon name="camera" size={14} /> : null}
            {statusText(status.data)}
          </p>
        )}
        <p className="text-[11px] text-fg-faint">{t("photos.private")}</p>
      </div>

      <div className="grid grid-cols-3 gap-2">
        {POSES.map((id) => {
          const latest = latestOfPose(all, id);
          return (
            <button
              key={id}
              type="button"
              aria-label={t("photos.capture", { pose: t(`photos.pose.${id}`) })}
              onClick={() => {
                setPose(id);
              }}
              className="flex flex-col items-center gap-1 rounded-lg border border-line p-2 text-xs text-fg hover:bg-accent-hover"
            >
              {latest === undefined ? (
                <span className="grid aspect-[3/4] w-full place-items-center rounded-md bg-main text-fg-muted">
                  <Icon name="camera" size={24} />
                </span>
              ) : (
                <img
                  src={photoUrl(latest.id)}
                  alt=""
                  className="aspect-[3/4] w-full rounded-md bg-black object-cover"
                />
              )}
              <span className="flex items-center gap-1">
                <Icon name="camera" size={12} />
                {t(`photos.pose.${id}`)}
              </span>
            </button>
          );
        })}
      </div>

      <PhotoAssessmentCard lastPhotoDay={lastPhotoDay(all)} />
      <PhotoCompare photos={all} />
      <PhotoTimeline photos={all} />

      {pose === null ? null : (
        <PhotoCaptureSheet
          pose={pose}
          ghost={latestOfPose(all, pose)}
          onClose={() => {
            setPose(null);
          }}
        />
      )}
    </section>
  );
}
