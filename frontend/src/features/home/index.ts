// SPDX-License-Identifier: AGPL-3.0-only

import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "home",
  path: "/",
  page: () => import("./HomePage"),
  nav: { section: "top", order: 10, icon: "house", labelKey: "home:nav.label" },
});
