// SPDX-License-Identifier: AGPL-3.0-only

import type { ComponentType } from "react";
import { Navigate, useLocation, type RouteObject } from "react-router";

/** Old German page paths and where they live now (bookmarks, links in stored coach messages). */
export const LEGACY_PATHS: Readonly<Record<string, string>> = {
  "/gewicht": "/weight",
  "/ernaehrung": "/nutrition",
  "/statistiken": "/statistics",
  "/einstellungen": "/settings",
  "/trainer": "/coach",
};

/** Old German query parameter names. */
const LEGACY_PARAMS: Readonly<Record<string, string>> = { tag: "day" };

/** Old German query parameter values, per (new) parameter name. */
const LEGACY_VALUES: Readonly<Record<string, Readonly<Record<string, string>>>> = {
  tab: { ernaehrung: "nutrition", koerper: "body", zusammenhaenge: "relations" },
  withings: { fehler: "error" },
};

/**
 * Translates an old query string (`?tab=koerper&tag=2026-01-31`) into the current one (`?tab=body&day=2026-01-31`).
 *
 * @param search - Query string with or without the leading `?`.
 * @returns The translated query string with a leading `?`, or `""` if there are no parameters.
 */
export function translateLegacySearch(search: string): string {
  const next = new URLSearchParams();
  for (const [key, value] of new URLSearchParams(search)) {
    const name = LEGACY_PARAMS[key] ?? key;
    next.append(name, LEGACY_VALUES[name]?.[value] ?? value);
  }
  const query = next.toString();
  return query === "" ? "" : `?${query}`;
}

/** A page that forwards an old path to `to`, keeping (translated) query, hash and location state. */
function redirectTo(to: string): ComponentType {
  return function LegacyRedirect() {
    const location = useLocation();
    return (
      <Navigate
        to={{ pathname: to, search: translateLegacySearch(location.search), hash: location.hash }}
        state={location.state as unknown}
        replace
      />
    );
  };
}

/** Routes that forward the old German paths to the English ones. */
export function legacyRoutes(): RouteObject[] {
  return Object.entries(LEGACY_PATHS).map(([path, to]) => ({ path, Component: redirectTo(to) }));
}
