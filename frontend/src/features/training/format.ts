// SPDX-License-Identifier: AGPL-3.0-only

/** Weight and reps of a set (logged or planned). */
export interface SetLike {
  readonly weightKg: number;
  readonly reps: number;
  readonly warmup?: boolean;
}

/**
 * Formats a weight without needless decimals (`60`, `62,5`).
 *
 * @param value - Weight in kg.
 * @param locale - BCP 47 locale.
 * @returns The formatted number.
 */
export function formatKg(value: number, locale: string): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 2, useGrouping: false }).format(value);
}

/**
 * Summarizes sets for "Letztes Mal: …": `3×8 @ 60 kg` (all equal), `8/8/6 @ 60 kg` (same weight),
 * `8 @ 60 kg, 6 @ 62,5 kg` (different weights), `3×12` (no weight). Warm-ups are left out unless there is
 * nothing else.
 *
 * @param sets - The sets.
 * @param locale - BCP 47 locale for the decimal separator.
 * @returns The summary, empty for no sets.
 */
export function formatSets(sets: readonly SetLike[], locale: string): string {
  const working = sets.filter((item) => item.warmup !== true);
  const shown = working.length > 0 ? working : sets;
  const first = shown[0];
  if (first === undefined) {
    return "";
  }
  const kg = (value: number) => `${formatKg(value, locale)} kg`;
  if (shown.every((item) => item.weightKg === first.weightKg)) {
    const suffix = first.weightKg > 0 ? ` @ ${kg(first.weightKg)}` : "";
    if (shown.every((item) => item.reps === first.reps)) {
      return `${String(shown.length)}×${String(first.reps)}${suffix}`;
    }
    return shown.map((item) => String(item.reps)).join("/") + suffix;
  }
  return shown
    .map((item) => (item.weightKg > 0 ? `${String(item.reps)} @ ${kg(item.weightKg)}` : String(item.reps)))
    .join(", ");
}

/**
 * Formats a repetition range: `8–12`, or `8` when both ends are equal.
 *
 * @param min - Lower end.
 * @param max - Upper end.
 * @returns The range.
 */
export function formatRange(min: number, max: number): string {
  return min === max ? String(min) : `${String(min)}–${String(max)}`;
}

/**
 * Numbers of the sets as shown to the user: working sets count 1, 2, 3 …; warm-up sets get `null`.
 *
 * @param sets - The sets of one exercise in order.
 * @returns One entry per set.
 */
export function setNumbers(sets: readonly { readonly warmup: boolean }[]): (number | null)[] {
  let count = 0;
  return sets.map((item) => {
    if (item.warmup) {
      return null;
    }
    count += 1;
    return count;
  });
}
