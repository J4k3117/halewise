// SPDX-License-Identifier: AGPL-3.0-only

import { defineFeature } from "../../lib/feature";
import { CoachOverlay } from "./CoachOverlay";

/** The coach lives in the window behind the button bottom right; `/coach` only opens it (links, old `/trainer`). */
export default defineFeature({
  id: "coach",
  path: "/coach",
  page: () => import("./CoachRedirect"),
  requires: ["coach"],
  overlay: CoachOverlay,
});
