// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Safe access to `localStorage`.
 *
 * Storage can be unavailable (private mode, disabled cookies, quota exceeded, sandboxed iframes).
 * Halewise only stores UI preferences there, so failures are silently ignored.
 */

/**
 * Reads a value from `localStorage`.
 *
 * @param key - Storage key, e.g. `halewise.theme`.
 * @returns The stored string, or `null` if it is missing or storage is unavailable.
 */
export function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

/**
 * Writes a value to `localStorage`; does nothing if storage is unavailable.
 *
 * @param key - Storage key, e.g. `halewise.theme`.
 * @param value - String value to store.
 */
export function writeStorage(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Storage unavailable or full: the preference simply is not remembered.
  }
}

/**
 * Reads and parses a JSON value from `localStorage`.
 *
 * @param key - Storage key.
 * @returns The parsed value, or `null` if it is missing, unreadable or not valid JSON.
 */
export function readJsonStorage(key: string): unknown {
  const raw = readStorage(key);
  if (raw === null) {
    return null;
  }
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}

/**
 * Serialises a value as JSON and writes it to `localStorage`.
 *
 * @param key - Storage key.
 * @param value - JSON-serialisable value.
 */
export function writeJsonStorage(key: string, value: unknown): void {
  writeStorage(key, JSON.stringify(value));
}
