// SPDX-License-Identifier: AGPL-3.0-only

/** Time range of a statistics view: 4 weeks, 12 weeks, 6 months, 1 year, everything. */
export type ChartRange = "4w" | "12w" | "6m" | "1y" | "all";

/** All ranges in display order (`4W · 12W · 6M · 1J · Alles`). */
export const CHART_RANGES: readonly ChartRange[] = ["4w", "12w", "6m", "1y", "all"];

/**
 * First day of a range that ends today (inclusive), as ISO date.
 *
 * Pure date arithmetic on the calendar day: pass the user's day (e.g. from the backend or `scope.today()`), never
 * derive it from the browser clock in a component.
 *
 * @param range - Selected range.
 * @param today - Last day of the range, `YYYY-MM-DD`.
 * @returns The first day `YYYY-MM-DD`, or `null` for `all` (no lower bound).
 */
export function rangeStartDay(range: ChartRange, today: string): string | null {
  const [year = 1970, month = 1, day = 1] = today.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  switch (range) {
    case "4w":
      date.setUTCDate(date.getUTCDate() - 27);
      break;
    case "12w":
      date.setUTCDate(date.getUTCDate() - 83);
      break;
    case "6m":
      shiftMonths(date, -6);
      break;
    case "1y":
      shiftMonths(date, -12);
      break;
    case "all":
      return null;
  }
  return date.toISOString().slice(0, 10);
}

/** Moves a UTC date by whole months (clamped to the month's end), then one day forward: 13 Nov → 14 May. */
function shiftMonths(date: Date, months: number): void {
  const day = date.getUTCDate();
  date.setUTCDate(1);
  date.setUTCMonth(date.getUTCMonth() + months);
  const lastDay = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0)).getUTCDate();
  date.setUTCDate(Math.min(day, lastDay) + 1);
}
