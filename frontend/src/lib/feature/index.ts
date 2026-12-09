// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Contract between feature pages and the app shell.
 *
 * Every folder `src/features/<id>/` has an `index.ts` whose default export is a
 * {@link FeatureManifest}. The shell discovers them with `import.meta.glob`, builds the
 * (lazy) routes and the sidebar from them - no central list to edit.
 *
 * @packageDocumentation
 */
import type { ComponentType } from "react";

import type { IconName } from "../ui/icons";
import type { Requirement } from "./capabilities";

export {
  CAPABILITIES_KEY,
  fetchCapabilities,
  meets,
  useAvailability,
  useCapabilities,
  type Capabilities,
  type Requirement,
} from "./capabilities";

/**
 * Sidebar sections in display order: overview (Home, Dashboard, Coach), the trackers (Training, Nutrition,
 * Weight, later Activities and Goals) and bottom entries (Settings).
 */
export const NAV_SECTIONS = ["top", "tracking", "bottom"] as const;

/** Section of the sidebar an entry belongs to. */
export type NavSection = (typeof NAV_SECTIONS)[number];

/** Lazily loaded page module; its default export is the page component. */
export type PageLoader = () => Promise<{ default: ComponentType }>;

/** Optional quick action at the end of a sidebar entry ("+" next to "Gewicht" adds a measurement). */
export interface NavAction {
  readonly icon: IconName;
  /** i18n key of the accessible label, e.g. `body:nav.add`. */
  readonly labelKey: string;
  /** In-app path the action navigates to. */
  readonly to: string;
}

/** Sidebar entry of a feature. */
export interface FeatureNav {
  readonly section: NavSection;
  /** Sort key inside the section (ascending; use steps of 10). */
  readonly order: number;
  readonly icon: IconName;
  /** i18n key of the label including the namespace, e.g. `body:nav.label`. */
  readonly labelKey: string;
  /** Shows a chevron after the label (entry leads to a list). */
  readonly chevron?: boolean;
  readonly action?: NavAction;
}

/** Additional route of a feature, e.g. `/training/workout/:workoutId`. */
export interface FeatureRoute {
  /** Absolute React Router path pattern. */
  readonly path: string;
  readonly page: PageLoader;
}

/** Self-description of a feature page; default export of `src/features/<id>/index.ts`. */
export interface FeatureManifest {
  /** Unique id; must equal the folder name and the i18n namespace. */
  readonly id: string;
  /** Main route (absolute path); the sidebar entry links here. `/` is the home page. */
  readonly path: string;
  /** Lazy page component for {@link FeatureManifest.path}. */
  readonly page: PageLoader;
  /** Further routes of the feature (lazy as well). */
  readonly routes?: readonly FeatureRoute[];
  /** Sidebar entry; omit for pages that are only reachable by link. */
  readonly nav?: FeatureNav;
  /**
   * Backend modules the feature needs (`"training"`). If one is disabled, the sidebar entry is hidden and its
   * pages say that the function is not available here.
   */
  readonly requires?: readonly Requirement[];
  /**
   * Small component rendered at the end of the sidebar entry: a count badge or a status dot.
   * Loaded eagerly with the manifest, so keep it tiny (fetch data with TanStack Query).
   */
  readonly badge?: ComponentType;
  /**
   * Component rendered on every page above the content (e.g. the coach's chat button and panel). Loaded eagerly
   * with the manifest: keep it small and load heavy parts lazily. Hidden when {@link requires} is not met.
   */
  readonly overlay?: ComponentType;
}

/**
 * Identity helper that type-checks a feature manifest.
 *
 * @param manifest - The manifest.
 * @returns The same manifest.
 * @example
 * ```ts
 * export default defineFeature({
 *   id: "body",
 *   path: "/weight",
 *   page: () => import("./BodyPage"),
 *   requires: ["body"],
 *   nav: { section: "tracking", order: 30, icon: "scale", labelKey: "body:nav.label" },
 * });
 * ```
 */
export function defineFeature<const M extends FeatureManifest>(manifest: M): M {
  return manifest;
}
