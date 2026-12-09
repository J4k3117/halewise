// SPDX-License-Identifier: AGPL-3.0-only

import { defineFeature } from "../../lib/feature";

export default defineFeature({
  id: "body",
  path: "/weight",
  page: () => import("./BodyPage"),
  requires: ["body"],
  nav: { section: "tracking", order: 30, icon: "scale", labelKey: "body:nav.label" },
});
