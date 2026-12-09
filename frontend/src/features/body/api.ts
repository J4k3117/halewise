// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { components, paths } from "../../lib/api/gen/body";

/** A stored scale weight. */
export type WeightMeasurement = components["schemas"]["WeightMeasurement"];
/** Smoothed weight of one measured day. */
export type TrendPoint = components["schemas"]["TrendPoint"];
/** Result of a CSV import. */
export type WeightImport = components["schemas"]["WeightImport"];
/** A stored progress photo. */
export type ProgressPhoto = components["schemas"]["ProgressPhoto"];
/** Pose of a progress photo. */
export type PhotoPose = ProgressPhoto["pose"];
/** Whether new progress photos are due. */
export type PhotoStatus = components["schemas"]["PhotoStatus"];
/** A rough AI assessment of the progress photos of one day. */
export type PhotoAssessment = components["schemas"]["PhotoAssessment"];

const body = createApiClient<paths>();

/** Query keys of this feature (prefix `body`, refreshed by `body.weight_logged`). */
export const BODY_KEYS = {
  all: ["body"] as const,
  weights: (from: string) => ["body", "weights", from] as const,
  trend: (from: string) => ["body", "trend", from] as const,
  rate: ["body", "rate"] as const,
  photos: ["body", "photos"] as const,
  photoStatus: ["body", "photos", "status"] as const,
  assessments: ["body", "assessments"] as const,
};

/** Measurements since `from` (ISO date), oldest first. */
export function useWeights(from: string) {
  return useQuery({
    queryKey: BODY_KEYS.weights(from),
    queryFn: async () => unwrap(await body.GET("/api/body/weights", { params: { query: { from } } })),
  });
}

/** Trend points since `from` (ISO date). */
export function useTrend(from: string) {
  return useQuery({
    queryKey: BODY_KEYS.trend(from),
    queryFn: async () => unwrap(await body.GET("/api/body/trend", { params: { query: { from } } })),
  });
}

/** Records a scale weight. */
export function useAddWeight() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (weightKg: number) =>
      unwrap(await body.POST("/api/body/weights", { body: { weightKg, source: "manual" } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: BODY_KEYS.all }),
  });
}

/** Deletes a measurement. */
export function useDeleteWeight() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (measurementId: string) => {
      const result = await body.DELETE("/api/body/weights/{measurement_id}", {
        params: { path: { measurement_id: measurementId } },
      });
      unwrap(result);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: BODY_KEYS.all }),
  });
}

/** Change of the trend weight per week (last 14 days). */
export function useWeeklyRate() {
  return useQuery({
    queryKey: BODY_KEYS.rate,
    queryFn: async () => unwrap(await body.GET("/api/body/rate")),
  });
}

/** Imports a CSV export (Samsung Health, openScale or a date/weight table). */
export function useImportWeights() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (csv: string) => unwrap(await body.POST("/api/body/weights/import", { body: { csv } })),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: BODY_KEYS.all }),
        queryClient.invalidateQueries({ queryKey: ["insights"] }),
      ]),
  });
}

/** All progress photos, oldest first. */
export function usePhotos() {
  return useQuery({
    queryKey: BODY_KEYS.photos,
    queryFn: async () => unwrap(await body.GET("/api/body/photos")),
  });
}

/** Whether new progress photos are due (last photo at least 7 days old). */
export function usePhotoStatus() {
  return useQuery({
    queryKey: BODY_KEYS.photoStatus,
    queryFn: async () => unwrap(await body.GET("/api/body/photos/status")),
  });
}

/** Stores a progress photo (data URL); a photo of the same pose on the same day is replaced. */
export function useAddPhoto() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ pose, image }: { pose: PhotoPose; image: string }) =>
      unwrap(await body.POST("/api/body/photos", { body: { pose, image } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: BODY_KEYS.photos }),
  });
}

/** Deletes a progress photo and its image. */
export function useDeletePhoto() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (photoId: string) => {
      unwrap(await body.DELETE("/api/body/photos/{photo_id}", { params: { path: { photo_id: photoId } } }));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: BODY_KEYS.photos }),
  });
}

/** All photo assessments, oldest first. */
export function useAssessments() {
  return useQuery({
    queryKey: BODY_KEYS.assessments,
    queryFn: async () => unwrap(await body.GET("/api/body/assessments")),
  });
}

/** Lets the configured model roughly assess the newest photos (they are sent to the model). */
export function useAssessPhotos() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await body.POST("/api/body/photos/assess", { body: {} })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: BODY_KEYS.assessments }),
  });
}
