// SPDX-License-Identifier: AGPL-3.0-only

import type { TFunction } from "i18next";

import { ApiError } from "./client";

/** Problem codes with a fixed German message (their server detail is technical or English). */
const CODE_KEYS: Readonly<Record<string, string>> = {
  not_found: "common:errors.notFound",
  internal_error: "common:errors.generic",
  unavailable: "common:errors.unavailable",
  rate_limited: "common:errors.rateLimited",
  unauthorized: "common:errors.unauthorized",
  csrf_check_failed: "common:errors.generic",
  not_implemented: "common:errors.generic",
};

/**
 * Turns any error into a short German message for the UI (UX-05).
 *
 * Problem codes with a known meaning get a fixed German text; for the others (conflicts, validation) the
 * server's detail is shown, which Halewise writes in German. Network failures and unknown errors get a general
 * German text - never an English stack message.
 *
 * @param error - Anything thrown, e.g. by a TanStack Query call.
 * @param t - Translation function.
 * @returns Text to show.
 */
export function describeError(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    const code = error.problem?.code;
    const key = code === undefined ? undefined : CODE_KEYS[code];
    if (key !== undefined) {
      return t(key);
    }
    if (error.status >= 500) {
      return t("common:errors.generic");
    }
    return error.problem?.detail ?? t("common:errors.generic");
  }
  if (error instanceof TypeError) {
    return t("common:errors.network");
  }
  return t("common:errors.generic");
}
