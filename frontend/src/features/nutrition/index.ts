// SPDX-License-Identifier: AGPL-3.0-only

import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "nutrition",
  path: "/nutrition",
  page: () => import("./NutritionPage"),
  requires: ["nutrition"],
  nav: { section: "tracking", order: 20, icon: "utensils", labelKey: "nutrition:nav.label" },
});
