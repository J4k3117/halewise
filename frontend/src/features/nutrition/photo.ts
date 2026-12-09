// SPDX-License-Identifier: AGPL-3.0-only

/** Longest side of a photo for the coach, in pixels. */
export const PHOTO_MAX_SIDE = 1280;
/** JPEG quality of a photo for the coach. */
const PHOTO_QUALITY = 0.8;

/** Loads a picture file into something a canvas can draw. */
async function loadImage(file: File): Promise<{ source: CanvasImageSource; width: number; height: number }> {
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

/**
 * Shrinks a photo for the coach: longest side at most {@link PHOTO_MAX_SIDE} px, JPEG at 80 % quality.
 *
 * @param file - The photo from the camera or the file dialog.
 * @returns The photo as data URL (`data:image/jpeg;base64,…`).
 */
export async function resizePhoto(file: File): Promise<string> {
  const { source, width, height } = await loadImage(file);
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
