// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Theme presets (Halewise-Bronze, Nachtblau, Hell) as CSS custom properties.
 *
 * @packageDocumentation
 */
export type { ThemeContextValue } from "./context";
export {
  DEFAULT_THEME,
  THEME_PRESETS,
  THEME_STORAGE_KEY,
  getThemePreset,
  isThemePresetId,
  type ThemePreset,
  type ThemePresetId,
} from "./presets";
export { ThemeProvider, type ThemeProviderProps } from "./ThemeProvider";
export { useTheme } from "./useTheme";
