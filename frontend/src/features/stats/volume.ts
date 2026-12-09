// SPDX-License-Identifier: AGPL-3.0-only

import type { HeatRow, HeatStatus } from "../../lib/ui";
import type { MuscleGroup, VolumeAnalysis, WeekStats } from "./api";

/** All muscle groups in display order (same order as the training API). */
export const MUSCLE_GROUPS: readonly MuscleGroup[] = [
  "chest",
  "back",
  "upper_back",
  "lower_back",
  "shoulders",
  "side_delts",
  "rear_delts",
  "biceps",
  "triceps",
  "forearms",
  "quads",
  "hamstrings",
  "glutes",
  "adductors",
  "calves",
  "abs",
];

/** Target range of working sets per week of one muscle group (from the active plan). */
export interface TargetBand {
  readonly min: number | null;
  readonly max: number | null;
}

/** One row of the volume heatmap plus its target band (`null` = the group is not in the plan). */
export interface VolumeRow extends HeatRow {
  readonly group: MuscleGroup;
  readonly band: TargetBand | null;
}

/** Share of the planned muscle groups inside their target range in one week. */
export interface WeekAdherence {
  readonly weekStart: string;
  /** 0–100, `null` without planned groups. */
  readonly pct: number | null;
}

/** Result of {@link buildVolume}. */
export interface VolumeOverview {
  readonly rows: readonly VolumeRow[];
  readonly adherence: readonly WeekAdherence[];
  /** In-range cells of all finished weeks in percent (`null` without plan or finished week). */
  readonly adherenceTotal: number | null;
}

/**
 * Status of a set count against a target band: below the minimum, inside, above the maximum.
 *
 * @param sets - Working sets of the week.
 * @param band - Target band, or `null` (no target: neutral).
 * @returns The status, or `null` without a band.
 */
export function heatStatus(sets: number, band: TargetBand | null): HeatStatus | null {
  if (band === null) {
    return null;
  }
  if (band.min !== null && sets < band.min) {
    return "low";
  }
  if (band.max !== null && sets > band.max) {
    return "high";
  }
  return "ok";
}

/**
 * Builds the rows of the "sets per muscle group × week" heatmap and the plan adherence per week.
 *
 * Rows: the groups of the active plan first (plan order), then every other trained group. A planned group gets the
 * plan's weekly target band; other groups stay neutral. The current week (the last one) is still running, so it does
 * not count towards {@link VolumeOverview.adherenceTotal}.
 *
 * @param weeks - Training weeks, oldest first, the current week last.
 * @param plan - Weekly volume of the active plan, or `null`.
 * @param label - Display name of a muscle group.
 * @returns Rows, adherence per week and in total.
 */
export function buildVolume(
  weeks: readonly WeekStats[],
  plan: VolumeAnalysis | null,
  label: (group: MuscleGroup) => string,
): VolumeOverview {
  const bands = new Map<MuscleGroup, TargetBand>();
  if (plan !== null && plan.per === "week") {
    for (const item of plan.groups) {
      bands.set(item.group, { min: item.minSets ?? plan.minSets ?? null, max: item.maxSets ?? plan.maxSets });
    }
  }
  const trained = new Set(
    weeks.flatMap((week) => week.groups.filter((item) => item.sets > 0).map((item) => item.group)),
  );
  const order = [...bands.keys(), ...MUSCLE_GROUPS.filter((group) => !bands.has(group) && trained.has(group))];

  const rows = order.map((group): VolumeRow => {
    const band = bands.get(group) ?? null;
    return {
      id: group,
      group,
      band,
      label: label(group),
      cells: weeks.map((week) => {
        const sets = week.groups.find((item) => item.group === group)?.sets ?? 0;
        return { value: sets, status: heatStatus(sets, band) };
      }),
    };
  });

  const planned = rows.filter((row) => row.band !== null);
  const adherence = weeks.map((week, index): WeekAdherence => {
    if (planned.length === 0) {
      return { weekStart: week.weekStart, pct: null };
    }
    const inRange = planned.filter((row) => row.cells[index]?.status === "ok").length;
    return { weekStart: week.weekStart, pct: (inRange / planned.length) * 100 };
  });
  const finished = adherence.slice(0, -1).flatMap((week) => (week.pct === null ? [] : [week.pct]));
  const adherenceTotal = finished.length === 0 ? null : finished.reduce((sum, pct) => sum + pct, 0) / finished.length;
  return { rows, adherence, adherenceTotal };
}

/**
 * Drops the leading weeks without any workout (for "Alles": the API always returns the maximum number of weeks).
 *
 * @param weeks - Training weeks, oldest first.
 * @returns The weeks from the first one with a workout (at least the current week).
 */
export function trimLeadingEmptyWeeks(weeks: readonly WeekStats[]): readonly WeekStats[] {
  const first = weeks.findIndex((week) => week.workouts > 0);
  return first === -1 ? weeks.slice(-1) : weeks.slice(first);
}
