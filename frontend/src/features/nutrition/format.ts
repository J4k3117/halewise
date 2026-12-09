// SPDX-License-Identifier: AGPL-3.0-only

import type { DiaryEntry } from "./api";

/**
 * Returns a local calendar day as ISO date.
 *
 * @param date - Any time on that day (local time zone).
 * @returns `YYYY-MM-DD`.
 */
export function isoDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${String(date.getFullYear())}-${month}-${day}`;
}

/**
 * Parses an ISO date as a local day (noon, so DST changes never move it to another day).
 *
 * @param day - `YYYY-MM-DD`.
 * @returns The date, or `null` if `day` is not a valid ISO date.
 */
export function parseDay(day: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (match === null) {
    return null;
  }
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]), 12);
  return isoDay(date) === day ? date : null;
}

/**
 * Moves an ISO date by whole days.
 *
 * @param day - `YYYY-MM-DD`.
 * @param days - Days forward (negative: back).
 * @returns The new ISO date (`day` unchanged if it is invalid).
 */
export function shiftDay(day: string, days: number): string {
  const date = parseDay(day);
  if (date === null) {
    return day;
  }
  date.setDate(date.getDate() + days);
  return isoDay(date);
}

/**
 * Formats a number for the UI.
 *
 * @param value - The number.
 * @param locale - BCP 47 locale (e.g. `de`).
 * @param decimals - Maximum fraction digits (default 0).
 * @returns For example `1.234` or `12,5`.
 */
export function formatNumber(value: number, locale: string, decimals = 0): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: decimals }).format(value);
}

/**
 * Formats a day for the date navigation, e.g. "Do., 30. Okt.".
 *
 * @param day - `YYYY-MM-DD`.
 * @param locale - BCP 47 locale.
 * @returns The formatted day.
 */
export function formatDay(day: string, locale: string): string {
  const date = parseDay(day);
  if (date === null) {
    return day;
  }
  return new Intl.DateTimeFormat(locale, { weekday: "short", day: "numeric", month: "short" }).format(date);
}

/**
 * Checks a typed barcode (EAN-8, EAN-13, UPC-A, GTIN-14: 8 to 14 digits; spaces are ignored).
 *
 * @param text - User input.
 * @returns The digits, or `null` if the input is no barcode.
 */
export function parseBarcode(text: string): string | null {
  const digits = text.replace(/\s+/g, "");
  return /^\d{8,14}$/.test(digits) ? digits : null;
}

/**
 * Decimals worth showing for a nutrient amount: none for large values, more for tiny ones (µg-range vitamins).
 *
 * @param value - The amount.
 * @returns Fraction digits.
 */
export function decimalsFor(value: number): number {
  const size = Math.abs(value);
  if (size >= 100) {
    return 0;
  }
  return size >= 10 ? 1 : 2;
}

/**
 * Amount of an entry as the user picked it: "1 Becher (150 g)" or "200 g".
 *
 * @param entry - The entry.
 * @param locale - BCP 47 locale.
 * @returns The text.
 */
export function entryAmount(entry: DiaryEntry, locale: string): string {
  const grams = `${formatNumber(entry.amountG, locale, 1)} g`;
  if (entry.servingLabel && entry.servings) {
    const count = entry.servings === 1 ? "" : `${formatNumber(entry.servings, locale, 2)} × `;
    return `${count}${entry.servingLabel} (${grams})`;
  }
  return grams;
}

/**
 * Default meal for a local hour (same rule as the backend): breakfast 4-10, lunch 11-14, dinner 17-21, else snack.
 *
 * @param hour - Hour of the day (0-23).
 * @returns The meal.
 */
export function mealForHour(hour: number): DiaryEntry["meal"] {
  if (hour >= 4 && hour < 11) {
    return "breakfast";
  }
  if (hour >= 11 && hour < 15) {
    return "lunch";
  }
  return hour >= 17 && hour < 22 ? "dinner" : "snack";
}
