// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon } from "../../lib/ui";
import { captureFrame, TIMER_SECONDS } from "./photo";

/** Props of {@link LiveCamera}. */
export interface LiveCameraProps {
  /** Receives the captured frame as JPEG data URL. */
  readonly onCapture: (image: string) => void;
  /** Called when the camera cannot be opened (e.g. permission denied); the caller falls back to the file input. */
  readonly onError: () => void;
}

/**
 * Live camera preview (fills its positioned parent) with a shutter, a self-timer and a switch between front and
 * back camera. The caller lays the ghost image of the last photo on top.
 */
export function LiveCamera({ onCapture, onError }: LiveCameraProps) {
  const { t } = useTranslation("body");
  const video = useRef<HTMLVideoElement>(null);
  const [facing, setFacing] = useState<"user" | "environment">("user");
  const [countdown, setCountdown] = useState<number | null>(null);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    navigator.mediaDevices
      .getUserMedia({ audio: false, video: { facingMode: facing, width: { ideal: 1920 }, height: { ideal: 1920 } } })
      .then(async (opened) => {
        stream = opened;
        if (cancelled || video.current === null) {
          opened.getTracks().forEach((track) => {
            track.stop();
          });
          return;
        }
        video.current.srcObject = opened;
        await video.current.play();
      })
      .catch(() => {
        if (!cancelled) {
          onError();
        }
      });
    return () => {
      cancelled = true;
      stream?.getTracks().forEach((track) => {
        track.stop();
      });
    };
  }, [facing, onError]);

  useEffect(() => {
    if (countdown === null) {
      return;
    }
    const timer = window.setTimeout(() => {
      if (countdown > 1) {
        setCountdown(countdown - 1);
        return;
      }
      setCountdown(null);
      if (video.current !== null && video.current.videoWidth > 0) {
        onCapture(captureFrame(video.current));
      }
    }, 1000);
    return () => {
      window.clearTimeout(timer);
    };
  }, [countdown, onCapture]);

  const shoot = () => {
    if (video.current !== null && video.current.videoWidth > 0) {
      onCapture(captureFrame(video.current));
    }
  };

  return (
    <>
      <video ref={video} playsInline muted className="absolute inset-0 size-full object-contain" />
      {countdown === null ? null : (
        <span
          role="timer"
          aria-live="assertive"
          className="absolute inset-0 grid place-items-center text-6xl text-white drop-shadow-lg"
        >
          {countdown}
        </span>
      )}
      <div className="absolute inset-x-0 bottom-0 flex items-center justify-center gap-3 bg-black/40 p-3">
        <Button
          variant="secondary"
          size="md"
          className="h-12 bg-panel/80"
          aria-label={t("photos.switchCamera")}
          onClick={() => {
            setFacing(facing === "user" ? "environment" : "user");
          }}
        >
          <Icon name="rotate-ccw" size={18} />
        </Button>
        <Button variant="primary" size="md" className="h-12 px-6" disabled={countdown !== null} onClick={shoot}>
          <Icon name="camera" size={18} />
          {t("photos.shoot")}
        </Button>
        <Button
          variant="secondary"
          size="md"
          className="h-12 bg-panel/80"
          onClick={() => {
            setCountdown(countdown === null ? TIMER_SECONDS : null);
          }}
        >
          <Icon name="timer" size={18} />
          {countdown === null ? t("photos.timer", { seconds: TIMER_SECONDS }) : t("photos.timerStop")}
        </Button>
      </div>
    </>
  );
}
