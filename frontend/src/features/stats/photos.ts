// SPDX-License-Identifier: AGPL-3.0-only

import type { ProgressPhoto } from "./api";

/**
 * URL of a photo's image.
 *
 * @param photoId - ID of the photo.
 * @returns The same-origin image URL.
 */
export function photoUrl(photoId: string): string {
  return `/api/body/photos/${encodeURIComponent(photoId)}/image`;
}

/**
 * One photo per day, newest day first: the front photo if there is one, otherwise the first of the day.
 *
 * @param photos - Photos, oldest first.
 * @returns One photo per day.
 */
export function photoDays(photos: readonly ProgressPhoto[]): ProgressPhoto[] {
  const byDay = new Map<string, ProgressPhoto>();
  for (const photo of photos) {
    const current = byDay.get(photo.day);
    if (current === undefined || (current.pose !== "front" && photo.pose === "front")) {
      byDay.set(photo.day, photo);
    }
  }
  return [...byDay.values()].sort((a, b) => b.day.localeCompare(a.day));
}
