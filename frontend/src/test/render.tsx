// SPDX-License-Identifier: AGPL-3.0-only

import { QueryClient } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import type { ReactElement } from "react";
import { createMemoryRouter, MemoryRouter, Route, RouterProvider, Routes } from "react-router";

import { AppProviders } from "../app/AppProviders";
import { features } from "../app/features";
import { createRoutes } from "../app/routes";

/** Query client for tests: no retries, no background refetching. */
export function createTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, refetchOnWindowFocus: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  });
}

/** What {@link renderApp} and {@link renderWithProviders} return. */
export interface TestRender extends RenderResult {
  readonly user: UserEvent;
}

/**
 * Renders the complete app (shell, sidebar, lazy routes) at a path, with a memory router.
 *
 * @param path - Initial location, e.g. `/` or `/chat/<id>`.
 * @returns Testing Library result, the router and a user-event instance.
 */
export function renderApp(path = "/"): TestRender & { readonly router: ReturnType<typeof createMemoryRouter> } {
  const router = createMemoryRouter(createRoutes(features), { initialEntries: [path] });
  const result = render(
    <AppProviders queryClient={createTestQueryClient()}>
      <RouterProvider router={router} />
    </AppProviders>,
  );
  return { ...result, router, user: userEvent.setup() };
}

/**
 * Renders a component inside the app providers and a memory router (for links).
 *
 * @param ui - Element to render.
 * @returns Testing Library result and a user-event instance.
 */
export function renderWithProviders(ui: ReactElement): TestRender {
  const result = render(
    <AppProviders queryClient={createTestQueryClient()}>
      <MemoryRouter>{ui}</MemoryRouter>
    </AppProviders>,
  );
  return { ...result, user: userEvent.setup() };
}

/**
 * Renders one page at a location, matched by a route pattern (lighter than {@link renderApp}: no shell).
 *
 * @param ui - The page element.
 * @param path - Initial location, e.g. `/settings/rollen`.
 * @param route - Route pattern the page is mounted at, e.g. `/settings/:section?`.
 * @returns Testing Library result and a user-event instance.
 */
export function renderRoute(ui: ReactElement, path: string, route: string): TestRender {
  const result = render(
    <AppProviders queryClient={createTestQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={route} element={ui} />
        </Routes>
      </MemoryRouter>
    </AppProviders>,
  );
  return { ...result, user: userEvent.setup() };
}
