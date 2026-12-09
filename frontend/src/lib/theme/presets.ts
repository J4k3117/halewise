// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Theme presets. The colour values live in `themes.css` (selected via `data-theme`);
 * this module only knows ids, labels and the colour scheme.
 */

/** Description of one selectable theme preset. */
export interface ThemePreset {
  /** Value of the `data-theme` attribute. */
  readonly id: string;
  /** i18n key of the display name. */
  readonly labelKey: string;
  /** i18n key of a one-line description. */
  readonly descriptionKey: string;
  /** Native colour scheme (form controls, scrollbars). */
  readonly scheme: "dark" | "light";
}

/** All presets in display order; the first one is the default. */
export const THEME_PRESETS = [
  {
    id: "halewise-bronze",
    labelKey: "common:theme.halewiseBronze.label",
    descriptionKey: "common:theme.halewiseBronze.description",
    scheme: "dark",
  },
  {
    id: "nachtblau",
    labelKey: "common:theme.nachtblau.label",
    descriptionKey: "common:theme.nachtblau.description",
    scheme: "dark",
  },
  {
    id: "hell",
    labelKey: "common:theme.hell.label",
    descriptionKey: "common:theme.hell.description",
    scheme: "light",
  },
] as const satisfies readonly ThemePreset[];

/** Id of a known theme preset. */
export type ThemePresetId = (typeof THEME_PRESETS)[number]["id"];

/** Preset used when nothing (valid) is stored. */
export const DEFAULT_THEME: ThemePresetId = "halewise-bronze";

/**
 * `localStorage` key of the selected preset.
 * Keep in sync with `public/theme-boot.js` (applies the preset before the first paint).
 */
export const THEME_STORAGE_KEY = "halewise.theme";

/**
 * Checks whether a value is the id of a known preset.
 *
 * @param value - Any value, e.g. read from storage.
 * @returns `true` if `value` is a {@link ThemePresetId}.
 */
export function isThemePresetId(value: unknown): value is ThemePresetId {
  return THEME_PRESETS.some((preset) => preset.id === value);
}

/**
 * Looks up a preset by id.
 *
 * @param id - Preset id.
 * @returns The preset definition.
 */
export function getThemePreset(id: ThemePresetId): (typeof THEME_PRESETS)[number] {
  return THEME_PRESETS.find((preset) => preset.id === id) ?? THEME_PRESETS[0];
}
