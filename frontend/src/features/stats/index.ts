import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "stats",
  path: "/statistics",
  page: () => import("./StatsPage"),
  requires: ["insights"],
  nav: { section: "top", order: 20, icon: "chart-line", labelKey: "stats:nav.label" },
});
