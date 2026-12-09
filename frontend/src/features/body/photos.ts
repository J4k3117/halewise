// SPDX-License-Identifier: AGPL-3.0-only

import type { PhotoPose, ProgressPhoto } from "./api";

/** All poses in display order. */
export const POSES: readonly PhotoPose[] = ["front", "side", "back"];

/**
 * URL of a photo's image (served by the backend with long cache headers).
 *
 * @param photoId - ID of the photo.
 * @returns The same-origin image URL.
 */
export function photoUrl(photoId: string): string {
  return `/api/body/photos/${encodeURIComponent(photoId)}/image`;
}

/**
 * Returns the Monday of the week of an ISO day.
 *
 * @param day - `YYYY-MM-DD`.
 * @returns The Monday as `YYYY-MM-DD`.
 */
export function weekStart(day: string): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7));
  return date.toISOString().slice(0, 10);
}

/**
 * Returns the ISO 8601 week number of a day.
 *
 * @param day - `YYYY-MM-DD`.
 * @returns The calendar week (1-53).
 */
export function isoWeek(day: string): number {
  const date = new Date(`${day}T00:00:00Z`);
  // The Thursday of the week decides the year the week belongs to.
  date.setUTCDate(date.getUTCDate() + 3 - ((date.getUTCDay() + 6) % 7));
  const yearStart = Date.UTC(date.getUTCFullYear(), 0, 1);
  return Math.floor((date.getTime() - yearStart) / 86_400_000 / 7) + 1;
}

/** The photos of one week: the newest photo per pose. */
export interface PhotoWeek {
  /** Monday of the week (`YYYY-MM-DD`). */
  readonly start: string;
  readonly photos: Partial<Record<PhotoPose, ProgressPhoto>>;
}

/**
 * Groups photos by week, newest week first; per week and pose only the newest photo is kept.
 *
 * @param photos - Photos, oldest first (as the API returns them).
 * @returns The weeks.
 */
export function groupByWeek(photos: readonly ProgressPhoto[]): PhotoWeek[] {
  const weeks = new Map<string, Partial<Record<PhotoPose, ProgressPhoto>>>();
  for (const photo of photos) {
    const start = weekStart(photo.day);
    const week = weeks.get(start) ?? {};
    week[photo.pose] = photo;
    weeks.set(start, week);
  }
  return [...weeks.entries()]
    .sort(([a], [b]) => b.localeCompare(a))
    .map(([start, weekPhotos]) => ({ start, photos: weekPhotos }));
}

/**
 * Returns the newest photo of a pose.
 *
 * @param photos - Photos, oldest first.
 * @param pose - The pose.
 * @returns The newest photo of `pose`, or `undefined`.
 */
export function latestOfPose(photos: readonly ProgressPhoto[], pose: PhotoPose): ProgressPhoto | undefined {
  return photos.findLast((photo) => photo.pose === pose);
}

/**
 * Returns the day of the newest photo.
 *
 * @param photos - Photos in any order.
 * @returns `YYYY-MM-DD`, or `undefined` without photos.
 */
export function lastPhotoDay(photos: readonly ProgressPhoto[]): string | undefined {
  return photos.reduce<string | undefined>(
    (day, photo) => (day === undefined || photo.day > day ? photo.day : day),
    undefined,
  );
}
