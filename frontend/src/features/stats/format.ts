// SPDX-License-Identifier: AGPL-3.0-only

/** Most weeks the training statistics endpoint returns (`/api/training/stats/weekly?weeks=`). */
export const MAX_TRAINING_WEEKS = 104;

const DAY_MS = 86_400_000;

/**
 * Formats a number in the UI language.
 *
 * @param value - Number to format.
 * @param locale - UI language.
 * @param digits - Fraction digits (fixed).
 * @param signed - Show a sign (for changes).
 * @returns The formatted number.
 */
export function formatNumber(value: number, locale: string, digits = 0, signed = false): string {
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    signDisplay: signed ? "exceptZero" : "auto",
  }).format(value);
}

/**
 * Short day for axes and lists.
 *
 * @param day - `YYYY-MM-DD`.
 * @param locale - UI language.
 * @returns For example `13.11.` (de) or `11/13` (en).
 */
export function formatDay(day: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" }).format(
    new Date(`${day}T00:00:00Z`),
  );
}

/**
 * Returns the Monday of the week of a day.
 *
 * @param day - `YYYY-MM-DD`.
 * @returns The Monday as `YYYY-MM-DD`.
 */
export function mondayOf(day: string): string {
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
  return Math.floor((date.getTime() - yearStart) / DAY_MS / 7) + 1;
}

/**
 * How many training weeks (Monday to Sunday) a range touches, for `/api/training/stats/weekly?weeks=`.
 *
 * @param start - First day of the range, or `null` for everything.
 * @param today - Last day of the range.
 * @returns 1 to {@link MAX_TRAINING_WEEKS}; everything = the maximum.
 */
export function weeksInRange(start: string | null, today: string): number {
  if (start === null) {
    return MAX_TRAINING_WEEKS;
  }
  const days = (Date.parse(mondayOf(today)) - Date.parse(mondayOf(start))) / DAY_MS;
  return Math.min(Math.max(Math.round(days / 7) + 1, 1), MAX_TRAINING_WEEKS);
}

/**
 * Formats an optional number.
 *
 * @param value - Number, or `null`/`undefined` when unknown.
 * @param format - Formatter for a known number.
 * @returns The text, or `null` when the value is unknown (shown as a dash).
 */
export function show(value: number | null | undefined, format: (value: number) => string): string | null {
  return value === null || value === undefined ? null : format(value);
}
