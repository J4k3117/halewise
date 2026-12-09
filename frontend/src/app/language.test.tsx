// SPDX-License-Identifier: AGPL-3.0-only

import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { AppProviders } from "./AppProviders";
import { i18n } from "./i18n";
import { createTestQueryClient } from "../test/render";
import { server } from "../test/server";
import { LANGUAGE_STORAGE_KEY, useLanguageSync } from "../lib/i18n";

function wrapper({ children }: { readonly children: ReactNode }) {
  return <AppProviders queryClient={createTestQueryClient()}>{children}</AppProviders>;
}

describe("useLanguageSync", () => {
  it("applies the language stored on the server", async () => {
    server.use(http.get("/api/settings", () => HttpResponse.json({ language: "en" })));
    renderHook(useLanguageSync, { wrapper });
    await waitFor(() => {
      expect(i18n.language).toBe("en");
    });
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe("en");
  });

  it("saves the current language on the first start", async () => {
    const saved: unknown[] = [];
    server.use(
      http.get("/api/settings", () => HttpResponse.json({ language: null })),
      http.patch("/api/settings", async ({ request }) => {
        const body = (await request.json()) as { language: string };
        saved.push(body);
        return HttpResponse.json(body);
      }),
    );
    renderHook(useLanguageSync, { wrapper });
    await waitFor(() => {
      expect(saved).toEqual([{ language: "de" }]);
    });
    expect(i18n.language).toBe("de");
  });

  it("keeps the current language when the settings module is off", async () => {
    let asked = 0;
    server.use(
      http.get("/api/settings", () => {
        asked += 1;
        return HttpResponse.json({ code: "not_found" }, { status: 404 });
      }),
    );
    renderHook(useLanguageSync, { wrapper });
    await waitFor(() => {
      expect(asked).toBe(1);
    });
    expect(i18n.language).toBe("de");
  });
});
