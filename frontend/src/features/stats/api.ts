// SPDX-License-Identifier: AGPL-3.0-only

import { useQuery } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { components as BodySchemas, paths as BodyPaths } from "../../lib/api/gen/body";
import type { components as InsightSchemas, paths as InsightPaths } from "../../lib/api/gen/insights";
import type { components as TrainingSchemas, paths as TrainingPaths } from "../../lib/api/gen/training";

/** Food diary statistics of a range. */
export type NutritionStats = InsightSchemas["schemas"]["NutritionStats"];
/** Average of one micronutrient against its DGE reference. */
export type MicroAverage = InsightSchemas["schemas"]["MicroAverage"];
/** Weight statistics of a range. */
export type BodyStats = InsightSchemas["schemas"]["BodyStats"];
/** Intake against weight change of a range. */
export type RelationStats = InsightSchemas["schemas"]["RelationStats"];
/** What was trained in one week. */
export type WeekStats = TrainingSchemas["schemas"]["WeekStats"];
/** An exercise with logged sets. */
export type TrainedExercise = TrainingSchemas["schemas"]["TrainedExercise"];
/** History and records of one exercise. */
export type ExerciseStats = TrainingSchemas["schemas"]["ExerciseStats"];
/** Planned weekly volume of a plan with the target range per muscle group. */
export type VolumeAnalysis = TrainingSchemas["schemas"]["VolumeAnalysis"];
/** A training muscle group. */
export type MuscleGroup = TrainingSchemas["schemas"]["MuscleGroup"];
/** A stored progress photo. */
export type ProgressPhoto = BodySchemas["schemas"]["ProgressPhoto"];

const insights = createApiClient<InsightPaths>();
const training = createApiClient<TrainingPaths>();
const body = createApiClient<BodyPaths>();

/**
 * Query keys. Insights data uses the prefix `insights`, training data `training` and photos `body`, so the live
 * events of those modules refresh the page (see `EVENT_INVALIDATIONS`).
 */
export const STATS_KEYS = {
  today: ["insights", "today"] as const,
  nutrition: (from: string | null) => ["insights", "stats", "nutrition", from] as const,
  body: (from: string | null) => ["insights", "stats", "body", from] as const,
  relations: (from: string | null) => ["insights", "stats", "relations", from] as const,
  weekly: (weeks: number) => ["training", "stats", "weekly", weeks] as const,
  trainedExercises: ["training", "stats", "exercises"] as const,
  exercise: (id: string) => ["training", "stats", "exercise", id] as const,
  activePlan: ["training", "plans", "active"] as const,
  planVolume: (id: string) => ["training", "volume", "plan", id] as const,
  photos: (from: string | null) => ["body", "photos", "range", from] as const,
};

/** The user's current day (from the start page data; the browser clock is never used). */
export function useStatsToday() {
  return useQuery({
    queryKey: STATS_KEYS.today,
    queryFn: async () => unwrap(await insights.GET("/api/insights/today")),
    select: (today) => today.day,
  });
}

/** Query parameters of an insights statistics range (`from` omitted = everything, `to` = today). */
function rangeQuery(from: string | null): { from?: string } {
  return from === null ? {} : { from };
}

/** Nutrition statistics from `from` (or everything) to today. */
export function useNutritionStats(from: string | null, enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.nutrition(from),
    queryFn: async () =>
      unwrap(await insights.GET("/api/insights/stats/nutrition", { params: { query: rangeQuery(from) } })),
    enabled,
  });
}

/** Body statistics from `from` (or everything) to today. */
export function useBodyStats(from: string | null, enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.body(from),
    queryFn: async () =>
      unwrap(await insights.GET("/api/insights/stats/body", { params: { query: rangeQuery(from) } })),
    enabled,
  });
}

/** Intake against weight trend from `from` (or everything) to today. */
export function useRelationStats(from: string | null, enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.relations(from),
    queryFn: async () =>
      unwrap(await insights.GET("/api/insights/stats/relations", { params: { query: rangeQuery(from) } })),
    enabled,
  });
}

/** The last `weeks` training weeks (this week last). */
export function useWeeklyTraining(weeks: number, enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.weekly(weeks),
    queryFn: async () => unwrap(await training.GET("/api/training/stats/weekly", { params: { query: { weeks } } })),
    enabled,
  });
}

/** Exercises with logged sets (for the exercise picker). */
export function useTrainedExercises(enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.trainedExercises,
    queryFn: async () => unwrap(await training.GET("/api/training/stats/exercises")),
    enabled,
  });
}

/** History and personal records of one exercise. */
export function useExerciseStats(exerciseId: string | null) {
  return useQuery({
    queryKey: STATS_KEYS.exercise(exerciseId ?? ""),
    queryFn: async () =>
      unwrap(
        await training.GET("/api/training/stats/exercises/{exercise_id}", {
          params: { path: { exercise_id: exerciseId ?? "" } },
        }),
      ),
    enabled: exerciseId !== null,
  });
}

/** The active training plan, or `null`. */
export function useActivePlan(enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.activePlan,
    queryFn: async () => unwrap(await training.GET("/api/training/plans/active")),
    enabled,
  });
}

/** Planned weekly volume of a plan: target range and sets done this week per muscle group. */
export function usePlanVolume(planId: string | null) {
  return useQuery({
    queryKey: STATS_KEYS.planVolume(planId ?? ""),
    queryFn: async () =>
      unwrap(
        await training.GET("/api/training/plans/{plan_id}/volume", { params: { path: { plan_id: planId ?? "" } } }),
      ),
    enabled: planId !== null,
  });
}

/** Progress photos from `from` (or all) to today, oldest first. */
export function useBodyPhotos(from: string | null, enabled: boolean) {
  return useQuery({
    queryKey: STATS_KEYS.photos(from),
    queryFn: async () => unwrap(await body.GET("/api/body/photos", { params: { query: rangeQuery(from) } })),
    enabled,
  });
}
