import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "settings",
  path: "/settings",
  page: () => import("./SettingsPage"),
  nav: { section: "bottom", order: 10, icon: "settings", labelKey: "settings:nav.label" },
});
