// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Parses a weight typed by the user ("82,4" or "82.4").
 *
 * @param text - User input.
 * @returns Kilograms, or `null` if the input is not a plausible body weight (20-400 kg).
 */
export function parseWeight(text: string): number | null {
  const value = Number(text.trim().replace(",", "."));
  return Number.isFinite(value) && value > 20 && value < 400 ? value : null;
}

/**
 * Formats kilograms with one decimal in the given locale.
 *
 * @param kg - Kilograms.
 * @param locale - BCP 47 locale (e.g. `de`).
 * @returns For example `82,4`.
 */
export function formatKg(kg: number, locale: string): string {
  return new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(kg);
}

/**
 * Formats a percentage (e.g. body fat) with one decimal.
 *
 * @param pct - Percent.
 * @param locale - BCP 47 locale (e.g. `de`).
 * @param signed - Show a sign (for changes).
 * @returns For example `18,4` or `-0,6`.
 */
export function formatPct(pct: number, locale: string, signed = false): string {
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    signDisplay: signed ? "exceptZero" : "auto",
  }).format(pct);
}

/**
 * Formats a weekly rate with two decimals and a sign, e.g. `-0,35` or `+0,20`.
 *
 * @param kg - kg per week.
 * @param locale - BCP 47 locale for the decimal separator.
 * @returns The formatted rate.
 */
export function formatRate(kg: number, locale: string): string {
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    signDisplay: "exceptZero",
  }).format(kg);
}

/**
 * Returns the ISO date `days` days before `today`.
 *
 * @param today - Reference day.
 * @param days - Days back.
 * @returns `YYYY-MM-DD`.
 */
export function isoDaysAgo(today: Date, days: number): string {
  const day = new Date(today);
  day.setDate(day.getDate() - days);
  const month = String(day.getMonth() + 1).padStart(2, "0");
  const date = String(day.getDate()).padStart(2, "0");
  return `${String(day.getFullYear())}-${month}-${date}`;
}

/**
 * Formats an ISO day as a short date, e.g. `10.11.2026`.
 *
 * @param day - `YYYY-MM-DD`.
 * @param locale - BCP 47 locale.
 * @returns The formatted day.
 */
export function formatDay(day: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC" }).format(
    new Date(`${day}T00:00:00Z`),
  );
}
