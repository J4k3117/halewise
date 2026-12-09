// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { paths } from "../../lib/api/gen/training";
import { TRAINING_KEYS, type Workout, type WorkoutSet } from "./api";

const training = createApiClient<paths>();

/** Query-key prefix of the dashboard and home numbers (insights), which are computed from the workouts. */
const INSIGHTS_KEY = ["insights"] as const;

/** The workout in progress (`null` if none). */
export function useOpenWorkout() {
  return useQuery({
    queryKey: TRAINING_KEYS.openWorkout,
    queryFn: async () => unwrap(await training.GET("/api/training/workouts/open")) ?? null,
  });
}

/** The most recent workouts, newest first. */
export function useWorkouts(limit = 10) {
  return useQuery({
    queryKey: [...TRAINING_KEYS.workouts, limit],
    queryFn: async () => unwrap(await training.GET("/api/training/workouts", { params: { query: { limit } } })),
  });
}

/** One workout with its sets and the last performance per exercise. */
export function useWorkout(workoutId: string) {
  return useQuery({
    queryKey: TRAINING_KEYS.workout(workoutId),
    queryFn: async () =>
      unwrap(
        await training.GET("/api/training/workouts/{workout_id}", { params: { path: { workout_id: workoutId } } }),
      ),
  });
}

/** Starts a workout from a routine (or a free one); prefilled from the last time. */
export function useStartWorkout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: { routineId?: string; free?: boolean }) =>
      unwrap(await training.POST("/api/training/workouts", { body: input })),
    onSuccess: (workout) => {
      queryClient.setQueryData(TRAINING_KEYS.workout(workout.id), workout);
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.all }),
        queryClient.invalidateQueries({ queryKey: INSIGHTS_KEY }),
      ]);
    },
  });
}

/** Finishes a workout. */
export function useFinishWorkout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (workoutId: string) =>
      unwrap(
        await training.POST("/api/training/workouts/{workout_id}/finish", {
          params: { path: { workout_id: workoutId } },
        }),
      ),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.all }),
        queryClient.invalidateQueries({ queryKey: INSIGHTS_KEY }),
      ]),
  });
}

/** Refreshes one workout and the insights numbers after a set changed (finished workouts count there). */
function refreshAfterSetChange(queryClient: QueryClient, workoutId: string) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.workout(workoutId) }),
    queryClient.invalidateQueries({ queryKey: INSIGHTS_KEY }),
  ]);
}

/** Deletes a workout with its sets; it disappears from the history and the dashboard numbers. */
export function useDeleteWorkout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (workoutId: string) => {
      unwrap(
        await training.DELETE("/api/training/workouts/{workout_id}", {
          params: { path: { workout_id: workoutId } },
        }),
      );
    },
    onSuccess: (_, workoutId) => {
      queryClient.removeQueries({ queryKey: TRAINING_KEYS.workout(workoutId) });
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.all }),
        queryClient.invalidateQueries({ queryKey: INSIGHTS_KEY }),
      ]);
    },
  });
}

/** Applies a change to one set in the cached workout (optimistic update). */
function patchCachedSet(
  queryClient: QueryClient,
  workoutId: string,
  setId: string,
  change: (set: WorkoutSet) => WorkoutSet | null,
) {
  queryClient.setQueryData<Workout>(TRAINING_KEYS.workout(workoutId), (workout) =>
    workout === undefined
      ? workout
      : {
          ...workout,
          exercises: workout.exercises.map((exercise) => ({
            ...exercise,
            sets: exercise.sets.flatMap((item) => {
              if (item.id !== setId) {
                return [item];
              }
              const next = change(item);
              return next === null ? [] : [next];
            }),
          })),
        },
  );
}

/** Changes weight, reps, done or warm-up of a set (shown at once, saved in the background). */
export function useUpdateSet(workoutId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      setId,
      ...body
    }: {
      setId: string;
      weightKg?: number;
      reps?: number;
      done?: boolean;
      warmup?: boolean;
    }) => unwrap(await training.PATCH("/api/training/sets/{set_id}", { params: { path: { set_id: setId } }, body })),
    onMutate: async ({ setId, ...change }) => {
      await queryClient.cancelQueries({ queryKey: TRAINING_KEYS.workout(workoutId) });
      patchCachedSet(queryClient, workoutId, setId, (item) => ({ ...item, ...change }));
    },
    onSettled: () => refreshAfterSetChange(queryClient, workoutId),
  });
}

/** Adds a set to an exercise of the workout (or adds the exercise). */
export function useAddSet(workoutId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: { exerciseId: string; warmup?: boolean }) =>
      unwrap(
        await training.POST("/api/training/workouts/{workout_id}/sets", {
          params: { path: { workout_id: workoutId } },
          body: input,
        }),
      ),
    onSettled: () => refreshAfterSetChange(queryClient, workoutId),
  });
}

/** Removes a set. */
export function useDeleteSet(workoutId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (setId: string) => {
      unwrap(await training.DELETE("/api/training/sets/{set_id}", { params: { path: { set_id: setId } } }));
    },
    onMutate: async (setId) => {
      await queryClient.cancelQueries({ queryKey: TRAINING_KEYS.workout(workoutId) });
      patchCachedSet(queryClient, workoutId, setId, () => null);
    },
    onSettled: () => refreshAfterSetChange(queryClient, workoutId),
  });
}
