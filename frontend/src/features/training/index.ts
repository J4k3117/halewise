// SPDX-License-Identifier: AGPL-3.0-only

import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "training",
  path: "/training",
  page: () => import("./TrainingPage"),
  routes: [
    { path: "/training/routine/:routineId", page: () => import("./RoutinePage") },
    { path: "/training/workout/:workoutId", page: () => import("./WorkoutPage") },
    { path: "/training/history", page: () => import("./HistoryPage") },
    { path: "/training/stats", page: () => import("./StatsRedirect") },
  ],
  requires: ["training"],
  nav: { section: "tracking", order: 10, icon: "dumbbell", labelKey: "training:nav.label" },
});
