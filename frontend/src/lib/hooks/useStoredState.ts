// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect, useState } from "react";

import { readJsonStorage, writeJsonStorage } from "../storage";

/**
 * `useState` that is remembered in `localStorage` (per browser).
 *
 * @param key - Storage key, e.g. `halewise.sidebar.open`.
 * @param initial - Value when nothing valid is stored.
 * @param isValid - Guard that checks a stored value.
 * @returns State and setter like `useState`.
 */
export function useStoredState<T>(
  key: string,
  initial: T,
  isValid: (value: unknown) => value is T,
): readonly [T, (value: T | ((current: T) => T)) => void] {
  const [value, setValue] = useState<T>(() => {
    const stored = readJsonStorage(key);
    return isValid(stored) ? stored : initial;
  });
  useEffect(() => {
    writeJsonStorage(key, value);
  }, [key, value]);
  return [value, setValue] as const;
}
