// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Formats a number in the UI language.
 *
 * @param value - Number to format.
 * @param locale - UI language.
 * @param digits - Fraction digits (fixed).
 * @returns The formatted number.
 */
export function formatNumber(value: number, locale: string, digits = 0): string {
  return new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
}

/**
 * Formats an ISO day (`2026-11-10`) short in the UI language, e.g. "10. Nov.".
 *
 * @param day - ISO date without time (read as a local day, not as UTC midnight).
 * @param locale - UI language.
 * @returns The formatted day.
 */
export function formatDay(day: string, locale: string): string {
  const [year = 1970, month = 1, date = 1] = day.split("-").map(Number);
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(new Date(year, month - 1, date));
}
