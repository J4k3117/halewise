// SPDX-License-Identifier: AGPL-3.0-only

import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "settings",
  path: "/settings",
  page: () => import("./SettingsPage"),
  nav: { section: "bottom", order: 10, icon: "settings", labelKey: "settings:nav.label" },
});
