// SPDX-License-Identifier: AGPL-3.0-only

import { useCallback, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from "react";

import { readStorage, writeStorage } from "../storage";
import { ThemeContext, type ThemeContextValue } from "./context";
import { DEFAULT_THEME, isThemePresetId, THEME_STORAGE_KEY, type ThemePresetId } from "./presets";

/** Props of {@link ThemeProvider}. */
export interface ThemeProviderProps {
  readonly children: ReactNode;
}

function readStoredTheme(): ThemePresetId {
  const stored = readStorage(THEME_STORAGE_KEY);
  return isThemePresetId(stored) ? stored : DEFAULT_THEME;
}

/**
 * Applies the selected preset to `<html data-theme>` and keeps it in sync with `localStorage`
 * (including changes made in other tabs).
 */
export function ThemeProvider({ children }: ThemeProviderProps) {
  const [preset, setPresetState] = useState<ThemePresetId>(readStoredTheme);

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = preset;
  }, [preset]);

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === THEME_STORAGE_KEY && isThemePresetId(event.newValue)) {
        setPresetState(event.newValue);
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const setPreset = useCallback((id: ThemePresetId) => {
    setPresetState(id);
    writeStorage(THEME_STORAGE_KEY, id);
  }, []);

  const value = useMemo<ThemeContextValue>(() => ({ preset, setPreset }), [preset, setPreset]);
  return <ThemeContext value={value}>{children}</ThemeContext>;
}
