// SPDX-License-Identifier: AGPL-3.0-only

import { NAV_SECTIONS, type FeatureManifest } from "../lib/feature";

type ManifestModules = Record<string, { default: FeatureManifest }>;

/**
 * Validates and orders the feature manifests.
 *
 * @param modules - Result of `import.meta.glob("../features/*\/index.ts", { eager: true })`.
 * @returns Manifests sorted by sidebar section and order (features without nav last).
 * @throws Error if an id differs from its folder, or ids/paths are duplicated.
 */
export function collectFeatures(modules: ManifestModules): FeatureManifest[] {
  const features: FeatureManifest[] = [];
  const paths = new Map<string, string>();
  for (const [file, module] of Object.entries(modules)) {
    const manifest = module.default;
    const folder = /\/features\/([^/]+)\/index\.ts$/.exec(file)?.[1];
    if (folder !== manifest.id) {
      throw new Error(`Feature "${manifest.id}" must live in src/features/${manifest.id}/ (found ${file}).`);
    }
    for (const path of [manifest.path, ...(manifest.routes ?? []).map((route) => route.path)]) {
      const owner = paths.get(path);
      if (owner !== undefined) {
        throw new Error(`Route ${path} is declared by both "${owner}" and "${manifest.id}".`);
      }
      paths.set(path, manifest.id);
    }
    features.push(manifest);
  }
  const rank = (feature: FeatureManifest) =>
    feature.nav === undefined ? NAV_SECTIONS.length : NAV_SECTIONS.indexOf(feature.nav.section);
  return features.sort(
    (a, b) => rank(a) - rank(b) || (a.nav?.order ?? 0) - (b.nav?.order ?? 0) || a.id.localeCompare(b.id),
  );
}

/** All features found in `src/features/<id>/index.ts`. */
export const features: readonly FeatureManifest[] = collectFeatures(
  import.meta.glob<{ default: FeatureManifest }>("../features/*/index.ts", { eager: true }),
);
