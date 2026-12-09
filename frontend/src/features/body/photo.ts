// SPDX-License-Identifier: AGPL-3.0-only

/** Longest side of a progress photo, in pixels (enough to compare, small enough for the server). */
export const PHOTO_MAX_SIDE = 1600;
/** JPEG quality of a progress photo. */
const PHOTO_QUALITY = 0.85;

/** Seconds of the self-timer of the live camera (time to step back and take the pose). */
export const TIMER_SECONDS = 10;

/**
 * Whether this browser can show a live camera preview.
 *
 * @returns `true` if `getUserMedia` is available (secure context, modern browser).
 */
export function canUseLiveCamera(): boolean {
  return "mediaDevices" in navigator && typeof navigator.mediaDevices.getUserMedia === "function";
}

/** Something a canvas can draw, with its size. */
interface Drawable {
  readonly source: CanvasImageSource;
  readonly width: number;
  readonly height: number;
}

/** Loads a picture file into something a canvas can draw. */
async function loadImage(file: File): Promise<Drawable> {
  if (typeof createImageBitmap === "function") {
    const bitmap = await createImageBitmap(file);
    return { source: bitmap, width: bitmap.width, height: bitmap.height };
  }
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    return { source: image, width: image.naturalWidth, height: image.naturalHeight };
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Draws `drawable` shrunk to at most {@link PHOTO_MAX_SIDE} px and returns it as JPEG data URL. */
function toJpeg({ source, width, height }: Drawable): string {
  const scale = Math.min(1, PHOTO_MAX_SIDE / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const context = canvas.getContext("2d");
  if (context === null) {
    throw new Error("no 2d canvas");
  }
  context.drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", PHOTO_QUALITY);
}

/**
 * Shrinks a photo from the camera or the file dialog: longest side at most {@link PHOTO_MAX_SIDE} px, JPEG.
 *
 * @param file - The picture file.
 * @returns The photo as data URL (`data:image/jpeg;base64,…`).
 */
export async function resizePhoto(file: File): Promise<string> {
  return toJpeg(await loadImage(file));
}

/**
 * Takes the current frame of a live camera preview.
 *
 * @param video - A playing `<video>` element showing the camera stream.
 * @returns The frame as JPEG data URL.
 */
export function captureFrame(video: HTMLVideoElement): string {
  return toJpeg({ source: video, width: video.videoWidth, height: video.videoHeight });
}
