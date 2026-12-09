// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { components as ExerciseSchemas, paths as ExercisePaths } from "../../lib/api/gen/exercises";
import type { components, paths } from "../../lib/api/gen/training";

/** A training plan with its routines. */
export type Plan = components["schemas"]["Plan"];
/** A routine with its exercises. */
export type Routine = components["schemas"]["Routine"];
/** An exercise of a routine with its targets. */
export type RoutineExercise = components["schemas"]["RoutineExercise"];
/** Changes to a routine exercise. */
export type RoutineExerciseUpdate = components["schemas"]["RoutineExerciseUpdate"];
/** A workout with its exercises and sets. */
export type Workout = components["schemas"]["Workout"];
/** An exercise of a workout with its sets and the last performance. */
export type WorkoutExercise = components["schemas"]["WorkoutExercise"];
/** One set of a workout. */
export type WorkoutSet = components["schemas"]["WorkoutSet"];
/** Weight and reps of a completed set. */
export type SetValues = components["schemas"]["SetValues"];
/** A workout in the history list. */
export type WorkoutSummary = components["schemas"]["WorkoutSummary"];
/** Planned volume per muscle group with traffic light (per week or per session). */
export type VolumeAnalysis = components["schemas"]["VolumeAnalysis"];
/** Trend and double-progression suggestion of an exercise. */
export type Progression = components["schemas"]["Progression"];
/** An exercise of the library. */
export type Exercise = ExerciseSchemas["schemas"]["Exercise"];
/** Id of a muscle group. */
export type MuscleGroup = ExerciseSchemas["schemas"]["MuscleGroup"];
/** What an exercise is done with. */
export type Equipment = ExerciseSchemas["schemas"]["Equipment"];
/** Changes to a custom exercise. */
export type ExerciseUpdate = ExerciseSchemas["schemas"]["ExerciseUpdate"];

/** Equipment ids in display order (labels from i18n: `training:equipment.<id>`). */
export const EQUIPMENT: readonly Equipment[] = [
  "barbell",
  "dumbbell",
  "ez_bar",
  "machine",
  "smith_machine",
  "cable",
  "bodyweight",
  "kettlebell",
  "band",
  "other",
];

/** Muscle groups in display order (labels come from i18n: `training:groups.<id>`). */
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

const training = createApiClient<paths>();
const exercises = createApiClient<ExercisePaths>();

/** Query keys of this feature (prefix `training`; exercises under `exercises`). */
export const TRAINING_KEYS = {
  all: ["training"] as const,
  plans: ["training", "plans"] as const,
  routine: (id: string) => ["training", "routine", id] as const,
  recent: ["training", "recent-exercises"] as const,
  exercises: ["exercises"] as const,
  exerciseList: (group: MuscleGroup | null, query: string) => ["exercises", "list", group, query] as const,
  exercisesByIds: (ids: readonly string[]) => ["exercises", "ids", ...ids] as const,
  openWorkout: ["training", "workouts", "open"] as const,
  workouts: ["training", "workouts", "list"] as const,
  workout: (id: string) => ["training", "workout", id] as const,
  planVolume: (id: string) => ["training", "volume", "plan", id] as const,
  routineVolume: (id: string) => ["training", "volume", "routine", id] as const,
};

/** Refreshes everything of this feature after a change. */
function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.all });
}

/** All plans, the active one first. */
export function usePlans() {
  return useQuery({
    queryKey: TRAINING_KEYS.plans,
    queryFn: async () => unwrap(await training.GET("/api/training/plans")),
  });
}

/** Creates a plan (the first one becomes active). */
export function useCreatePlan() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (input: { name: string; active?: boolean }) =>
      unwrap(await training.POST("/api/training/plans", { body: input })),
    onSuccess: invalidate,
  });
}

/** Renames a plan or makes it the active one. */
export function useUpdatePlan() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ planId, ...body }: { planId: string; name?: string; active?: boolean }) =>
      unwrap(await training.PATCH("/api/training/plans/{plan_id}", { params: { path: { plan_id: planId } }, body })),
    onSuccess: invalidate,
  });
}

/** Deletes a plan with its routines. */
export function useDeletePlan() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (planId: string) => {
      unwrap(await training.DELETE("/api/training/plans/{plan_id}", { params: { path: { plan_id: planId } } }));
    },
    onSuccess: invalidate,
  });
}

/** Puts the routines of a plan in a new order. */
export function useReorderRoutines() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ planId, ids }: { planId: string; ids: string[] }) =>
      unwrap(
        await training.PUT("/api/training/plans/{plan_id}/routine-order", {
          params: { path: { plan_id: planId } },
          body: { ids },
        }),
      ),
    onSuccess: invalidate,
  });
}

/** Appends a routine to a plan. */
export function useCreateRoutine() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ planId, name }: { planId: string; name: string }) =>
      unwrap(
        await training.POST("/api/training/plans/{plan_id}/routines", {
          params: { path: { plan_id: planId } },
          body: { name },
        }),
      ),
    onSuccess: invalidate,
  });
}

/** One routine with its exercises. */
export function useRoutine(routineId: string) {
  return useQuery({
    queryKey: TRAINING_KEYS.routine(routineId),
    queryFn: async () =>
      unwrap(
        await training.GET("/api/training/routines/{routine_id}", { params: { path: { routine_id: routineId } } }),
      ),
  });
}

/** Planned weekly volume per muscle group of a plan. */
export function usePlanVolume(planId: string) {
  return useQuery({
    queryKey: TRAINING_KEYS.planVolume(planId),
    queryFn: async () =>
      unwrap(await training.GET("/api/training/plans/{plan_id}/volume", { params: { path: { plan_id: planId } } })),
  });
}

/** Planned volume per muscle group in one session of a routine. */
export function useRoutineVolume(routineId: string) {
  return useQuery({
    queryKey: TRAINING_KEYS.routineVolume(routineId),
    queryFn: async () =>
      unwrap(
        await training.GET("/api/training/routines/{routine_id}/volume", {
          params: { path: { routine_id: routineId } },
        }),
      ),
  });
}

/** Renames a routine. */
export function useRenameRoutine() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ routineId, name }: { routineId: string; name: string }) =>
      unwrap(
        await training.PATCH("/api/training/routines/{routine_id}", {
          params: { path: { routine_id: routineId } },
          body: { name },
        }),
      ),
    onSuccess: invalidate,
  });
}

/** Deletes a routine. */
export function useDeleteRoutine() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (routineId: string) => {
      unwrap(
        await training.DELETE("/api/training/routines/{routine_id}", { params: { path: { routine_id: routineId } } }),
      );
    },
    onSuccess: invalidate,
  });
}

/** Appends an exercise to a routine (default targets: 3 × 8–12). */
export function useAddRoutineExercise() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ routineId, exerciseId }: { routineId: string; exerciseId: string }) =>
      unwrap(
        await training.POST("/api/training/routines/{routine_id}/exercises", {
          params: { path: { routine_id: routineId } },
          body: { exerciseId },
        }),
      ),
    onSuccess: invalidate,
  });
}

/** Changes sets or repetition range of a routine exercise. */
export function useUpdateRoutineExercise() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ id, ...body }: RoutineExerciseUpdate & { id: string }) =>
      unwrap(
        await training.PATCH("/api/training/routine-exercises/{routine_exercise_id}", {
          params: { path: { routine_exercise_id: id } },
          body,
        }),
      ),
    onSuccess: invalidate,
  });
}

/** Removes an exercise from its routine. */
export function useRemoveRoutineExercise() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(
        await training.DELETE("/api/training/routine-exercises/{routine_exercise_id}", {
          params: { path: { routine_exercise_id: id } },
        }),
      );
    },
    onSuccess: invalidate,
  });
}

/** Puts the exercises of a routine in a new order. */
export function useReorderRoutineExercises() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ routineId, ids }: { routineId: string; ids: string[] }) =>
      unwrap(
        await training.PUT("/api/training/routines/{routine_id}/exercise-order", {
          params: { path: { routine_id: routineId } },
          body: { ids },
        }),
      ),
    onSuccess: invalidate,
  });
}

/** Exercises of a muscle group and/or matching search words (all exercises without both). */
export function useExercises(group: MuscleGroup | null, query: string, enabled = true) {
  const q = query.trim();
  return useQuery({
    queryKey: TRAINING_KEYS.exerciseList(group, q),
    enabled,
    queryFn: async () =>
      unwrap(
        await exercises.GET("/api/exercises", {
          params: { query: { ...(group === null ? {} : { group }), ...(q === "" ? {} : { q, limit: 50 }) } },
        }),
      ),
  });
}

/** The exercises used most recently (logged sets and routines), newest first. */
export function useRecentExercises(limit = 8) {
  return useQuery({
    queryKey: [...TRAINING_KEYS.recent, limit],
    queryFn: async () => {
      const ids = unwrap(await training.GET("/api/training/recent-exercises", { params: { query: { limit } } }));
      if (ids.length === 0) {
        return [];
      }
      return unwrap(await exercises.GET("/api/exercises", { params: { query: { ids } } }));
    },
  });
}

/** Creates a custom exercise. */
export function useCreateExercise() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: { name: string; primaryGroup: MuscleGroup }) =>
      unwrap(await exercises.POST("/api/exercises", { body: input })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.exercises }),
  });
}

/** Exercises by id (e.g. to know which entries of a routine are custom), in the given order. */
export function useExercisesByIds(ids: readonly string[]) {
  return useQuery({
    queryKey: TRAINING_KEYS.exercisesByIds(ids),
    enabled: ids.length > 0,
    queryFn: async () => unwrap(await exercises.GET("/api/exercises", { params: { query: { ids: [...ids] } } })),
  });
}

/** Refreshes everything that shows exercise names or muscle groups (routines, volume, start page). */
function useExerciseChanged() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.exercises }),
      queryClient.invalidateQueries({ queryKey: TRAINING_KEYS.all }),
      queryClient.invalidateQueries({ queryKey: ["insights"] }),
    ]);
}

/** Changes name, muscle groups or equipment of a custom exercise. */
export function useUpdateExercise() {
  const changed = useExerciseChanged();
  return useMutation({
    mutationFn: async ({ id, ...body }: ExerciseUpdate & { id: string }) =>
      unwrap(await exercises.PATCH("/api/exercises/{exercise_id}", { params: { path: { exercise_id: id } }, body })),
    onSuccess: changed,
  });
}

/** Deletes a custom exercise (it disappears from routines; logged sets stay). */
export function useDeleteExercise() {
  const changed = useExerciseChanged();
  return useMutation({
    mutationFn: async (id: string) => {
      unwrap(await exercises.DELETE("/api/exercises/{exercise_id}", { params: { path: { exercise_id: id } } }));
    },
    onSuccess: changed,
  });
}

/**
 * Moves the item at `index` one step up or down.
 *
 * @param ids - Current order.
 * @param index - Position of the item to move.
 * @param direction - `-1` up, `1` down.
 * @returns The new order, or `null` if the item cannot move that way.
 */
export function moveItem(ids: readonly string[], index: number, direction: -1 | 1): string[] | null {
  const target = index + direction;
  if (index < 0 || index >= ids.length || target < 0 || target >= ids.length) {
    return null;
  }
  const next = [...ids];
  const [item] = next.splice(index, 1);
  if (item === undefined) {
    return null;
  }
  next.splice(target, 0, item);
  return next;
}
