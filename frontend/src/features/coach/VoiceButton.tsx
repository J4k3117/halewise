// SPDX-License-Identifier: AGPL-3.0-only

import { MicIcon, SquareIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Icon } from "../../lib/ui";
import { formatDuration, MAX_RECORDING_MS, type RecorderState } from "./useVoiceRecorder";

/** Props of {@link VoiceButton}. */
export interface VoiceButtonProps {
  readonly state: RecorderState;
  readonly elapsedMs: number;
  readonly onToggle: () => void;
}

/**
 * Microphone button of the composer with the running timer: tap to record, tap again to stop.
 *
 * Big touch target (44 px). The mic and stop icons come straight from Lucide until the shared icon map
 * (`src/lib/ui/icons.ts`) has them.
 */
export function VoiceButton({ state, elapsedMs, onToggle }: VoiceButtonProps) {
  const { t } = useTranslation("coach");
  const recording = state === "recording";
  const time = formatDuration(elapsedMs);
  const max = formatDuration(MAX_RECORDING_MS);
  const label = state === "transcribing" ? t("voice.transcribing") : recording ? t("voice.stop") : t("voice.start");
  return (
    <>
      {recording ? (
        <span
          role="timer"
          aria-label={t("voice.recording", { time, max })}
          className="flex shrink-0 items-center gap-1.5 self-center text-xs text-danger tabular-nums"
        >
          <span aria-hidden className="size-2 animate-pulse rounded-full bg-danger" />
          {time} / {max}
        </span>
      ) : null}
      <button
        type="button"
        onClick={onToggle}
        disabled={state === "starting" || state === "transcribing"}
        aria-label={label}
        className={`-my-1.5 grid size-11 shrink-0 place-items-center rounded-full disabled:opacity-60 ${
          recording ? "border-2 border-danger text-danger" : "text-fg-muted hover:bg-accent-hover hover:text-fg"
        }`}
      >
        {state === "transcribing" ? (
          <Icon name="loader-circle" size={20} className="animate-spin text-accent" />
        ) : recording ? (
          <SquareIcon size={16} strokeWidth={1.75} fill="currentColor" aria-hidden />
        ) : (
          <MicIcon size={20} strokeWidth={1.75} aria-hidden />
        )}
      </button>
    </>
  );
}
