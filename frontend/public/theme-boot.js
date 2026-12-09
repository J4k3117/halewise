// SPDX-License-Identifier: AGPL-3.0-only

// Applies the stored theme preset before the first paint (no flash of the default theme).
// Plain script on purpose: it must run synchronously in <head>, before the app bundle loads.
// Keep the storage key in sync with THEME_STORAGE_KEY in src/lib/theme/presets.ts.
(function () {
  try {
    var preset = window.localStorage.getItem("halewise.theme");
    if (preset) {
      document.documentElement.setAttribute("data-theme", preset);
    }
  } catch {
    // Storage unavailable: keep the default theme.
  }
})();
