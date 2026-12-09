// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { createBrowserRouter, RouterProvider } from "react-router";

import { useAppEventInvalidation } from "../lib/events";
import { useLanguageSync } from "../lib/i18n";
import { AppProviders } from "./AppProviders";
import { features } from "./features";
import { createRoutes } from "./routes";

/**
 * Live connections of the running app: query refreshes from `/api/system/events` and the UI language stored on
 * the server. Kept out of {@link AppProviders} so component tests do not open them.
 */
export function AppLiveConnections() {
  useAppEventInvalidation();
  useLanguageSync();
  return null;
}

/** The Halewise single-page app: providers, router and the shell with all feature pages. */
export function App() {
  const [router] = useState(() => createBrowserRouter(createRoutes(features)));
  return (
    <AppProviders>
      <AppLiveConnections />
      <RouterProvider router={router} />
    </AppProviders>
  );
}
