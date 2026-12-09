// SPDX-License-Identifier: AGPL-3.0-only

import { useCallback, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon, Sheet } from "../../lib/ui";
import { useAddPhoto, type PhotoPose, type ProgressPhoto } from "./api";
import { formatDay } from "./format";
import { LiveCamera } from "./LiveCamera";
import { canUseLiveCamera, resizePhoto } from "./photo";
import { photoUrl } from "./photos";

/** Default opacity of the ghost image (the last photo of the same pose). */
const GHOST_OPACITY = 40;

/** Props of {@link PhotoCaptureSheet}. */
export interface PhotoCaptureSheetProps {
  readonly pose: PhotoPose;
  /** The last photo of the same pose, shown half-transparent on top as alignment aid. */
  readonly ghost?: ProgressPhoto;
  readonly onClose: () => void;
}

/**
 * Takes a progress photo of one pose: live camera (where the browser allows it) or the system camera / file dialog,
 * always with the last photo of the same pose laid half-transparent on top, plus tips for comparable photos.
 */
export function PhotoCaptureSheet({ pose, ghost, onClose }: PhotoCaptureSheetProps) {
  const { t, i18n } = useTranslation("body");
  const input = useRef<HTMLInputElement>(null);
  const opacityId = useId();
  const [live, setLive] = useState(false);
  const [cameraFailed, setCameraFailed] = useState(false);
  const [image, setImage] = useState<string | null>(null);
  const [readFailed, setReadFailed] = useState(false);
  const [opacity, setOpacity] = useState(GHOST_OPACITY);
  const add = useAddPhoto();

  const capture = useCallback((frame: string) => {
    setImage(frame);
    setLive(false);
  }, []);
  const cameraError = useCallback(() => {
    setCameraFailed(true);
    setLive(false);
  }, []);

  const pick = async (file: File) => {
    setReadFailed(false);
    try {
      setImage(await resizePhoto(file));
      setLive(false);
    } catch {
      setReadFailed(true);
    }
  };

  const save = () => {
    if (image !== null) {
      add.mutate({ pose, image }, { onSuccess: onClose });
    }
  };

  return (
    <Sheet
      title={t("photos.captureTitle", { pose: t(`photos.pose.${pose}`) })}
      onClose={onClose}
      footer={
        <>
          <Button size="md" variant="ghost" onClick={onClose}>
            {t("photos.cancel")}
          </Button>
          <Button size="md" variant="primary" disabled={image === null || add.isPending} onClick={save}>
            <Icon name="check" size={16} />
            {t("photos.save")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <div className="relative mx-auto aspect-[3/4] w-full max-w-xs overflow-hidden rounded-lg border border-line bg-black">
          {image === null ? null : (
            <img src={image} alt={t("photos.preview")} className="absolute inset-0 size-full object-contain" />
          )}
          {image === null && live ? <LiveCamera onCapture={capture} onError={cameraError} /> : null}
          {image === null && !live ? (
            <p className="absolute inset-0 grid place-items-center p-6 text-center text-xs text-fg-muted">
              {ghost === undefined
                ? t("photos.firstHint")
                : t("photos.ghostHint", { day: formatDay(ghost.day, i18n.language) })}
            </p>
          ) : null}
          {ghost === undefined ? null : (
            <img
              src={photoUrl(ghost.id)}
              alt=""
              aria-hidden="true"
              data-testid="ghost"
              style={{ opacity: opacity / 100 }}
              className="pointer-events-none absolute inset-0 size-full object-contain"
            />
          )}
        </div>

        {ghost === undefined ? null : (
          <label htmlFor={opacityId} className="flex items-center gap-3 text-xs text-fg-muted">
            {t("photos.ghostOpacity")}
            <input
              id={opacityId}
              type="range"
              min={0}
              max={80}
              step={5}
              value={opacity}
              onChange={(event) => {
                setOpacity(Number(event.target.value));
              }}
              className="flex-1 accent-accent"
            />
          </label>
        )}

        <input
          ref={input}
          type="file"
          accept="image/*"
          capture="environment"
          aria-label={t("photos.file")}
          className="sr-only"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file !== undefined) {
              void pick(file);
            }
          }}
        />
        <div className="flex flex-wrap justify-center gap-2">
          {image === null && !live && canUseLiveCamera() && !cameraFailed ? (
            <Button
              size="md"
              variant="primary"
              className="h-11"
              onClick={() => {
                setLive(true);
              }}
            >
              <Icon name="camera" size={16} />
              {t("photos.liveCamera")}
            </Button>
          ) : null}
          {image === null ? null : (
            <Button
              size="md"
              className="h-11"
              onClick={() => {
                setImage(null);
              }}
            >
              <Icon name="rotate-ccw" size={16} />
              {t("photos.retake")}
            </Button>
          )}
          <Button
            size="md"
            className="h-11"
            onClick={() => {
              input.current?.click();
            }}
          >
            <Icon name="plus" size={16} />
            {t("photos.choose")}
          </Button>
        </div>

        {cameraFailed ? (
          <p role="status" className="text-xs text-warning">
            {t("photos.cameraFailed")}
          </p>
        ) : null}
        {readFailed ? (
          <p role="alert" className="text-xs text-danger">
            {t("photos.readFailed")}
          </p>
        ) : null}
        {add.isError ? (
          <p role="alert" className="text-xs text-danger">
            {t("photos.saveFailed")}
          </p>
        ) : null}

        <div className="rounded-lg border border-line px-3 py-2">
          <p className="flex items-center gap-1 text-xs text-fg-muted">
            <Icon name="info" size={12} />
            {t("photos.tips.title")}
          </p>
          <ul className="mt-1 list-disc pl-5 text-[11px] text-fg-subtle">
            <li>{t("photos.tips.light")}</li>
            <li>{t("photos.tips.morning")}</li>
            <li>{t("photos.tips.distance")}</li>
            <li>{t("photos.tips.clothes")}</li>
          </ul>
        </div>
      </div>
    </Sheet>
  );
}
