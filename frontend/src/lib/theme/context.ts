// SPDX-License-Identifier: AGPL-3.0-only

import { createContext } from "react";

import type { ThemePresetId } from "./presets";

/** Value provided by {@link ThemeContext}. */
export interface ThemeContextValue {
  /** Currently active preset. */
  readonly preset: ThemePresetId;
  /** Activates a preset and remembers it in `localStorage`. */
  readonly setPreset: (id: ThemePresetId) => void;
}

/** React context of the active theme; provided by `ThemeProvider`. */
export const ThemeContext = createContext<ThemeContextValue | null>(null);
