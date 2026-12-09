// SPDX-License-Identifier: AGPL-3.0-only

import { useCallback, useEffect, useRef, useState } from "react";

/** Longest voice message; the recording stops by itself afterwards (2 minutes). */
export const MAX_RECORDING_MS = 120_000;

/** Recording formats in order of preference: WebM/Opus (Chrome, Firefox), then MP4/AAC (Safari). */
export const RECORDING_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"] as const;

/** What the recorder is doing. */
export type RecorderState = "idle" | "starting" | "recording" | "transcribing";

/** Why a voice message did not turn into text. */
export type VoiceProblem = "denied" | "unsupported" | "no-microphone" | "empty" | "failed";

/** A failed voice message (`cause`: the server error of the transcription, if any). */
export interface VoiceError {
  readonly kind: VoiceProblem;
  readonly cause?: unknown;
}

/** Options of {@link useVoiceRecorder}. */
export interface VoiceRecorderOptions {
  /** Turns the recording (a data URL) into text. */
  readonly transcribe: (audio: string) => Promise<string>;
  /** Receives the recognized text (trimmed, never empty). */
  readonly onText: (text: string) => void;
}

/**
 * Whether this browser can record here (`getUserMedia` exists only in a secure context: HTTPS or localhost).
 *
 * @returns `true` if `MediaRecorder` and `getUserMedia` are available.
 */
export function canRecord(): boolean {
  // `mediaDevices` is missing outside a secure context, although the DOM types say otherwise.
  const devices = (navigator as Partial<Navigator>).mediaDevices;
  return typeof MediaRecorder !== "undefined" && typeof devices?.getUserMedia === "function";
}

/**
 * Picks the first recording format the browser supports.
 *
 * @returns A type of {@link RECORDING_TYPES}, or `undefined` to let the browser choose.
 */
export function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return undefined;
  }
  return RECORDING_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
}

/**
 * Formats a duration as `m:ss`.
 *
 * @param ms - Duration in milliseconds.
 * @returns E.g. `0:07` or `2:00`.
 */
export function formatDuration(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  return `${String(Math.floor(seconds / 60))}:${String(seconds % 60).padStart(2, "0")}`;
}

function problemOf(error: unknown): VoiceProblem {
  const name = error instanceof Error || error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    return "denied";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError") {
    return "no-microphone";
  }
  return "failed";
}

function stopTracks(stream: MediaStream): void {
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

function readAsDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => {
      if (typeof reader.result === "string") {
        resolve(reader.result);
      } else {
        reject(new Error("FileReader gave no data URL"));
      }
    });
    reader.addEventListener("error", () => {
      reject(reader.error ?? new Error("FileReader failed"));
    });
    reader.readAsDataURL(blob);
  });
}

/**
 * Records a voice message with the microphone and turns it into text.
 *
 * Tap to start ({@link start}), tap again to stop ({@link stop}); after {@link MAX_RECORDING_MS} the recording
 * stops by itself. The text goes to `onText` (it is never sent on its own).
 *
 * @param options - How to transcribe and where the text goes.
 * @returns State, elapsed time, the last error and the controls.
 */
export function useVoiceRecorder({ transcribe, onText }: VoiceRecorderOptions) {
  const [state, setState] = useState<RecorderState>("idle");
  const [elapsedMs, setElapsedMs] = useState(0);
  const [error, setError] = useState<VoiceError | null>(null);
  const phase = useRef<RecorderState>("idle");
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const mounted = useRef(false);
  const callbacks = useRef({ transcribe, onText });

  useEffect(() => {
    callbacks.current = { transcribe, onText };
  }, [transcribe, onText]);

  /** Read through a function: after an `await` the component may be gone. */
  const alive = useCallback(() => mounted.current, []);

  const enter = useCallback((next: RecorderState) => {
    phase.current = next;
    if (mounted.current) {
      setState(next);
    }
  }, []);

  const stop = useCallback(() => {
    const active = recorder.current;
    if (active !== null && active.state !== "inactive") {
      active.stop();
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      clearInterval(timer.current);
      const active = recorder.current;
      if (active !== null && active.state !== "inactive") {
        active.stop();
      }
    };
  }, []);

  const finish = useCallback(
    async (chunks: readonly Blob[], type: string) => {
      const blob = new Blob([...chunks], { type });
      if (!alive()) {
        return;
      }
      if (blob.size === 0) {
        setError({ kind: "empty" });
        enter("idle");
        return;
      }
      enter("transcribing");
      try {
        const text = (await callbacks.current.transcribe(await readAsDataUrl(blob))).trim();
        if (!alive()) {
          return;
        }
        if (text === "") {
          setError({ kind: "empty" });
        } else {
          callbacks.current.onText(text);
        }
      } catch (cause) {
        if (alive()) {
          setError({ kind: "failed", cause });
        }
      } finally {
        enter("idle");
      }
    },
    [alive, enter],
  );

  const start = useCallback(async () => {
    if (phase.current !== "idle") {
      return;
    }
    setError(null);
    if (!canRecord()) {
      setError({ kind: "unsupported" });
      return;
    }
    enter("starting");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (cause) {
      setError({ kind: problemOf(cause) });
      enter("idle");
      return;
    }
    if (!alive()) {
      stopTracks(stream);
      return;
    }
    const mimeType = pickMimeType();
    let media: MediaRecorder;
    try {
      media = mimeType === undefined ? new MediaRecorder(stream) : new MediaRecorder(stream, { mimeType });
    } catch {
      stopTracks(stream);
      setError({ kind: "unsupported" });
      enter("idle");
      return;
    }
    const chunks: Blob[] = [];
    media.addEventListener("dataavailable", (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
      }
    });
    media.addEventListener("stop", () => {
      clearInterval(timer.current);
      stopTracks(stream);
      recorder.current = null;
      void finish(chunks, (media.mimeType === "" ? undefined : media.mimeType) ?? mimeType ?? "audio/webm");
    });
    recorder.current = media;
    const startedAt = Date.now();
    media.start();
    setElapsedMs(0);
    enter("recording");
    timer.current = setInterval(() => {
      const elapsed = Date.now() - startedAt;
      setElapsedMs(Math.min(elapsed, MAX_RECORDING_MS));
      if (elapsed >= MAX_RECORDING_MS) {
        stop();
      }
    }, 250);
  }, [alive, enter, finish, stop]);

  const toggle = useCallback(() => {
    if (phase.current === "recording") {
      stop();
    } else {
      void start();
    }
  }, [start, stop]);

  const dismiss = useCallback(() => {
    setError(null);
  }, []);

  return { state, elapsedMs, error, start, stop, toggle, dismiss };
}
