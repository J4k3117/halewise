// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Version display: which branch and commit the running image was built from.
 *
 * @packageDocumentation
 */
export { BuildLabel, type BuildLabelProps } from "./BuildLabel";
export {
  BUILD_KEY,
  builtAt,
  fetchBuildInfo,
  formatBuild,
  shortCommit,
  useBuildInfo,
  type BuildInfo,
} from "./buildInfo";
