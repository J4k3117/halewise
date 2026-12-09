// SPDX-License-Identifier: AGPL-3.0-only

import { use } from "react";

import { ThemeContext, type ThemeContextValue } from "./context";

/**
 * Returns the active theme preset and a setter.
 *
 * @returns The theme context value.
 * @throws Error if called outside of `ThemeProvider`.
 */
export function useTheme(): ThemeContextValue {
  const value = use(ThemeContext);
  if (value === null) {
    throw new Error("useTheme() must be used inside <ThemeProvider>.");
  }
  return value;
}
