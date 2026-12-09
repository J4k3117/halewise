// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { paths as BodyPaths } from "../../lib/api/gen/body";
import type { components as CoachComponents, paths as CoachPaths } from "../../lib/api/gen/coach";
import type { components, paths } from "../../lib/api/gen/insights";
import type { paths as TrainingPaths } from "../../lib/api/gen/training";

/** Start page data. */
export type Today = components["schemas"]["Today"];
/** All numbers of one week (Monday to Sunday). */
export type WeekReview = components["schemas"]["WeekReview"];
/** Working sets of one muscle group in one week. */
export type MuscleVolume = components["schemas"]["MuscleVolume"];
/** A rough AI assessment of the progress photos (part of the week review). */
export type PhotoAssessment = components["schemas"]["PhotoAssessment"];
/** A weekly review of the coach: short conclusion and the chat session with the full text. */
export type CoachReview = CoachComponents["schemas"]["CoachReview"];

const insights = createApiClient<paths>();
const training = createApiClient<TrainingPaths>();
const coach = createApiClient<CoachPaths>();
const body = createApiClient<BodyPaths>();

/** Query keys (prefix `insights`, refreshed by training, nutrition and body events). */
export const HOME_KEYS = {
  all: ["insights"] as const,
  today: ["insights", "today"] as const,
  dashboard: ["insights", "dashboard"] as const,
  week: ["insights", "week"] as const,
  /** Same key as in the coach feature: the `coach.review_created` event and "read" there update this card. */
  latestReview: ["coach", "review", "latest"] as const,
  /** Same key as in the body feature: a new photo there refreshes the reminder here. */
  photoStatus: ["body", "photos", "status"] as const,
};

/** Day balance, next routine, open workout and trend weight. */
export function useToday() {
  return useQuery({
    queryKey: HOME_KEYS.today,
    queryFn: async () => unwrap(await insights.GET("/api/insights/today")),
  });
}

/** Dashboard numbers; the start page uses the weight of the last 30 days for the sparkline. */
export function useDashboard() {
  return useQuery({
    queryKey: HOME_KEYS.dashboard,
    queryFn: async () => unwrap(await insights.GET("/api/insights/dashboard")),
  });
}

/** The current week (Monday to today): training, nutrition and weight. */
export function useWeek() {
  return useQuery({
    queryKey: HOME_KEYS.week,
    queryFn: async () => unwrap(await insights.GET("/api/insights/week")),
  });
}

/**
 * The newest weekly review of the coach (`null`: none yet), through the coach API.
 *
 * @param enabled - Only when the coach module is on.
 */
export function useLatestReview(enabled: boolean) {
  return useQuery({
    queryKey: HOME_KEYS.latestReview,
    queryFn: async () => unwrap(await coach.GET("/api/coach/reviews/latest")) ?? null,
    retry: false,
    enabled,
  });
}

/**
 * Whether new progress photos are due, through the body API.
 *
 * @param enabled - Only when the body module is on.
 */
export function usePhotoStatus(enabled: boolean) {
  return useQuery({
    queryKey: HOME_KEYS.photoStatus,
    queryFn: async () => unwrap(await body.GET("/api/body/photos/status")),
    enabled,
  });
}

/**
 * Starts a workout from a routine through the training API (the start page does not import the training feature).
 *
 * @returns Mutation that resolves to the new workout (navigate to `/training/workout/<id>` afterwards).
 */
export function useStartRoutine() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (routineId: string) =>
      unwrap(await training.POST("/api/training/workouts", { body: { routineId } })),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["training"] }),
        queryClient.invalidateQueries({ queryKey: HOME_KEYS.all }),
      ]),
  });
}
