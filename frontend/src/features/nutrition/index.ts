import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "nutrition",
  path: "/nutrition",
  page: () => import("./NutritionPage"),
  requires: ["nutrition"],
  nav: { section: "tracking", order: 20, icon: "utensils", labelKey: "nutrition:nav.label" },
});
