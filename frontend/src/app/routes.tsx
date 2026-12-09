// SPDX-License-Identifier: AGPL-3.0-only

import { lazy, type ComponentType } from "react";
import type { RouteObject } from "react-router";

import { useAvailability, type FeatureManifest, type PageLoader, type Requirement } from "../lib/feature";
import { legacyRoutes } from "./legacyRoutes";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RouteErrorPage } from "./pages/RouteErrorPage";
import { UnavailablePage } from "./pages/UnavailablePage";
import { AppShell } from "./shell/AppShell";

/** Lazy components per loader, so that every page is code-split and created only once. */
const lazyPages = new WeakMap<PageLoader, ComponentType>();

function lazyPage(loader: PageLoader): ComponentType {
  let page = lazyPages.get(loader);
  if (page === undefined) {
    page = lazy(loader);
    lazyPages.set(loader, page);
  }
  return page;
}

/** Pages of a feature with requirements render only where the installation meets them. */
function gated(Page: ComponentType, requires: readonly Requirement[] | undefined): ComponentType {
  if (requires === undefined || requires.length === 0) {
    return Page;
  }
  return function GatedPage() {
    const available = useAvailability();
    return available(requires) ? <Page /> : <UnavailablePage />;
  };
}

function pageRoute(path: string, loader: PageLoader, requires?: readonly Requirement[]): RouteObject {
  const Component = gated(lazyPage(loader), requires);
  return path === "/" ? { index: true, Component } : { path, Component };
}

/**
 * Builds the route tree from the feature manifests.
 *
 * All pages are lazy (`React.lazy`, one chunk per page) and render inside the {@link AppShell},
 * so the sidebar is visible immediately. Page errors (including failed chunk loads) are caught
 * below the shell by {@link RouteErrorPage}. The old German paths (`/gewicht`, …) forward to the English ones.
 *
 * @param features - Manifests from `src/features/<id>/index.ts`.
 * @returns Routes for `createBrowserRouter` / `createMemoryRouter`.
 */
export function createRoutes(features: readonly FeatureManifest[]): RouteObject[] {
  const pages = features.flatMap((feature) => [
    pageRoute(feature.path, feature.page, feature.requires),
    ...(feature.routes ?? []).map((route) => pageRoute(route.path, route.page, feature.requires)),
  ]);
  return [
    {
      path: "/",
      element: <AppShell features={features} />,
      children: [
        {
          errorElement: <RouteErrorPage />,
          children: [...pages, ...legacyRoutes(), { path: "*", Component: NotFoundPage }],
        },
      ],
    },
  ];
}
