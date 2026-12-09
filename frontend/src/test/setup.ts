// SPDX-License-Identifier: AGPL-3.0-only

import "@testing-library/jest-dom/vitest";

import { cleanup, configure } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, vi } from "vitest";

import { i18n } from "../app/i18n";
import { server } from "./server";

// Lazy pages are transformed on first use; under a full parallel run (or on a small CI runner)
// that can take longer than the defaults (1 s for `findBy…`, 5 s per test).
configure({ asyncUtilTimeout: 8000 });
vi.setConfig({ testTimeout: 20_000 });

beforeAll(async () => {
  server.listen({ onUnhandledFrame: "error" });
  // Tests assert German texts; the app itself starts in the browser language (jsdom: English).
  await i18n.changeLanguage("de");
});

afterEach(async () => {
  cleanup();
  server.resetHandlers();
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  await i18n.changeLanguage("de");
});

afterAll(() => {
  server.close();
});
