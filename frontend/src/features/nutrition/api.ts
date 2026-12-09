// SPDX-License-Identifier: AGPL-3.0-only

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { createApiClient, unwrap } from "../../lib/api";
import type { components as FoodSchemas, paths as FoodPaths } from "../../lib/api/gen/foods";
import type { components, paths } from "../../lib/api/gen/nutrition";

/** Everything about one diary day. */
export type DaySummary = components["schemas"]["DaySummary"];
/** A stored diary entry. */
export type DiaryEntry = components["schemas"]["DiaryEntry"];
/** Daily budget (kcal and macros). */
export type Budget = components["schemas"]["Budget"];
/** A new diary entry. */
export type EntryIn = components["schemas"]["EntryIn"];
/** Changes of an entry. */
export type EntryUpdate = components["schemas"]["EntryUpdate"];
/** A food logged before, with its last amount. */
export type FoodUsage = components["schemas"]["FoodUsage"];
/** Meal of an entry. */
export type Meal = DiaryEntry["meal"];
/** A stored food. */
export type Food = FoodSchemas["schemas"]["Food"];
/** A saved meal (recipe) with the totals of one portion. */
export type SavedMeal = components["schemas"]["SavedMeal"];
/** A new or changed saved meal. */
export type SavedMealIn = components["schemas"]["SavedMealIn"];
/** One ingredient of a saved meal or a logged meal entry. */
export type Ingredient = components["schemas"]["Ingredient"];
/** One nutrient of the shared vocabulary (unit, DGE reference). */
export type NutrientInfo = FoodSchemas["schemas"]["NutrientInfo"];
/** A dish estimated from a photo: name, components and totals. */
export type PhotoEstimate = components["schemas"]["PhotoEstimate"];
/** One component of a photo estimate (estimated or a stored food). */
export type PhotoComponent = components["schemas"]["PhotoComponent"];
/** Estimate again: current components plus a hint. */
export type PhotoRefineIn = components["schemas"]["PhotoRefineIn"];
/** A new diary entry made of ingredients (stored foods and/or estimates). */
export type CompositeEntryIn = components["schemas"]["CompositeEntryIn"];

/** Meals in display order. */
export const MEALS: readonly Meal[] = ["breakfast", "lunch", "dinner", "snack"];

const nutrition = createApiClient<paths>();
const foods = createApiClient<FoodPaths>();

/** Query keys of this feature (prefix `nutrition`, refreshed by `nutrition.diary_changed`). */
export const NUTRITION_KEYS = {
  all: ["nutrition"] as const,
  day: (day: string) => ["nutrition", "day", day] as const,
  recent: ["nutrition", "foods", "recent"] as const,
  frequent: ["nutrition", "foods", "frequent"] as const,
  search: (query: string) => ["foods", "search", query] as const,
  nutrients: ["foods", "nutrients"] as const,
  meals: ["nutrition", "meals"] as const,
  food: (id: string) => ["foods", "food", id] as const,
};

/** Entries, totals and budget of a day (ISO date). */
export function useDay(day: string) {
  return useQuery({
    queryKey: NUTRITION_KEYS.day(day),
    queryFn: async () => unwrap(await nutrition.GET("/api/nutrition/days/{day}", { params: { path: { day } } })),
    placeholderData: keepPreviousData,
  });
}

/** Foods logged most recently. */
export function useRecentFoods(enabled = true) {
  return useQuery({
    queryKey: NUTRITION_KEYS.recent,
    queryFn: async () =>
      unwrap(await nutrition.GET("/api/nutrition/foods/recent", { params: { query: { limit: 20 } } })),
    enabled,
  });
}

/** Foods logged most often (last 90 days). */
export function useFrequentFoods(enabled = true) {
  return useQuery({
    queryKey: NUTRITION_KEYS.frequent,
    queryFn: async () =>
      unwrap(await nutrition.GET("/api/nutrition/foods/frequent", { params: { query: { limit: 20 } } })),
    enabled,
  });
}

/** Food search (local cache and the food databases); runs for queries of two or more characters. */
export function useFoodSearch(query: string) {
  const q = query.trim();
  return useQuery({
    queryKey: NUTRITION_KEYS.search(q),
    queryFn: async () => unwrap(await foods.GET("/api/foods/search", { params: { query: { q, limit: 20 } } })),
    enabled: q.length >= 2,
    staleTime: 5 * 60_000,
  });
}

/** The nutrient vocabulary (units and DGE reference values). */
export function useNutrients() {
  return useQuery({
    queryKey: NUTRITION_KEYS.nutrients,
    queryFn: async () => unwrap(await foods.GET("/api/foods/nutrients")),
    staleTime: Number.POSITIVE_INFINITY,
  });
}

/** Looks up a food by its barcode. */
export function useBarcodeLookup() {
  return useMutation({
    mutationFn: async (barcode: string) =>
      unwrap(await foods.GET("/api/foods/barcode/{barcode}", { params: { path: { barcode } } })),
  });
}

/** Mutation that refreshes the diary afterwards. */
function useDiaryMutation<TVariables, TData>(mutationFn: (variables: TVariables) => Promise<TData>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: NUTRITION_KEYS.all }),
  });
}

/** Logs a food. */
export function useAddEntry() {
  return useDiaryMutation(async (entry: EntryIn) =>
    unwrap(await nutrition.POST("/api/nutrition/entries", { body: entry })),
  );
}

/** Changes amount, meal or day of an entry. */
export function useUpdateEntry() {
  return useDiaryMutation(async ({ id, changes }: { id: string; changes: EntryUpdate }) =>
    unwrap(
      await nutrition.PATCH("/api/nutrition/entries/{entry_id}", {
        params: { path: { entry_id: id } },
        body: changes,
      }),
    ),
  );
}

/** Deletes an entry. */
export function useDeleteEntry() {
  return useDiaryMutation(async (id: string) => {
    unwrap(await nutrition.DELETE("/api/nutrition/entries/{entry_id}", { params: { path: { entry_id: id } } }));
  });
}

/** Copies all entries of `sourceDay` to `targetDay`. */
export function useCopyDay() {
  return useDiaryMutation(async ({ sourceDay, targetDay }: { sourceDay: string; targetDay: string }) =>
    unwrap(await nutrition.POST("/api/nutrition/days/copy", { body: { sourceDay, targetDay } })),
  );
}

/** Changes the daily budget. */
export function useSetBudget() {
  return useDiaryMutation(async (budget: Budget) =>
    unwrap(await nutrition.PUT("/api/nutrition/budget", { body: budget })),
  );
}

/** The saved meals, sorted by name. */
export function useSavedMeals(enabled = true) {
  return useQuery({
    queryKey: NUTRITION_KEYS.meals,
    enabled,
    queryFn: async () => unwrap(await nutrition.GET("/api/nutrition/meals")),
  });
}

/** Saves a new meal. */
export function useCreateMeal() {
  return useDiaryMutation(async (meal: SavedMealIn) =>
    unwrap(await nutrition.POST("/api/nutrition/meals", { body: meal })),
  );
}

/** Replaces name and ingredients of a saved meal. */
export function useUpdateMeal() {
  return useDiaryMutation(async ({ id, meal }: { id: string; meal: SavedMealIn }) =>
    unwrap(await nutrition.PUT("/api/nutrition/meals/{meal_id}", { params: { path: { meal_id: id } }, body: meal })),
  );
}

/** Deletes a saved meal (logged entries stay). */
export function useDeleteMeal() {
  return useDiaryMutation(async (id: string) => {
    unwrap(await nutrition.DELETE("/api/nutrition/meals/{meal_id}", { params: { path: { meal_id: id } } }));
  });
}

/** Logs a saved meal in portions. */
export function useLogMeal() {
  return useDiaryMutation(
    async ({ id, portions, day, meal }: { id: string; portions: number; day: string; meal: Meal }) =>
      unwrap(
        await nutrition.POST("/api/nutrition/meals/{meal_id}/log", {
          params: { path: { meal_id: id } },
          body: { portions, day, meal },
        }),
      ),
  );
}

/** Replaces a logged meal by single entries of its ingredients. */
export function useExplodeEntry() {
  return useDiaryMutation(async (id: string) =>
    unwrap(await nutrition.POST("/api/nutrition/entries/{entry_id}/explode", { params: { path: { entry_id: id } } })),
  );
}

/** Saves the entries of a day's meal as a saved meal. */
export function useMealFromDay() {
  return useDiaryMutation(async ({ day, meal, name }: { day: string; meal: Meal; name: string }) =>
    unwrap(await nutrition.POST("/api/nutrition/meals/from-day", { body: { day, meal, name } })),
  );
}

/** One stored food (e.g. for its source link); disabled without an ID. */
export function useFood(foodId: string | null | undefined) {
  return useQuery({
    queryKey: NUTRITION_KEYS.food(foodId ?? ""),
    enabled: foodId !== null && foodId !== undefined,
    queryFn: async () =>
      unwrap(await foods.GET("/api/foods/{food_id}", { params: { path: { food_id: foodId ?? "" } } })),
  });
}

/** Estimates a dish from a photo (data URL) and an optional hint; nothing is stored. */
export function useEstimatePhoto() {
  return useMutation({
    mutationFn: async ({ image, hint }: { image: string; hint?: string }) =>
      unwrap(await nutrition.POST("/api/nutrition/photo/estimate", { body: hint ? { image, hint } : { image } })),
  });
}

/** Estimates again from the current components and a hint; nothing is stored. */
export function useRefinePhoto() {
  return useMutation({
    mutationFn: async (body: PhotoRefineIn) => unwrap(await nutrition.POST("/api/nutrition/photo/refine", { body })),
  });
}

/** Estimates one ingredient from free text (e.g. "1 tbsp olive oil"); nothing is stored. */
export function useEstimateComponent() {
  return useMutation({
    mutationFn: async (text: string) =>
      unwrap(await nutrition.POST("/api/nutrition/photo/component", { body: { text } })),
  });
}

/** Logs a dish of stored foods and/or estimated ingredients as one entry. */
export function useAddComposite() {
  return useDiaryMutation(async (entry: CompositeEntryIn) =>
    unwrap(await nutrition.POST("/api/nutrition/entries/composite", { body: entry })),
  );
}
