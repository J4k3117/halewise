// SPDX-License-Identifier: AGPL-3.0-only

import { Navigate } from "react-router";

/** Where the training statistics live now: the training tab of the Statistiken page. */
export const STATS_PATH = "/statistics?tab=training";

/** Old route `/training/stats`: forwards to the training tab of the Statistiken page. */
export default function StatsRedirect() {
  return <Navigate to={STATS_PATH} replace />;
}
