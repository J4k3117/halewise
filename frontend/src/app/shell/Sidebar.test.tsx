// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { defineFeature, type FeatureManifest } from "../../lib/feature";
import { ALL_MODULES, testCapabilities, testHealth } from "../../test/handlers";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import { collectFeatures, features } from "../features";
import { i18n } from "../i18n";

/** Sidebar entries in display order (overview, trackers, bottom). */
const EXPECTED_ENTRIES = ["Start", "Statistiken", "Training", "Ernährung", "Gewicht", "Einstellungen"];

function escapeRegExp(text: string): RegExp {
  return new RegExp(`^${text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`);
}

describe("sidebar", () => {
  it("shows one entry per feature manifest, in display order", async () => {
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Hauptnavigation" });

    const withNav = features.filter((feature) => feature.nav !== undefined);
    expect(withNav.map((feature) => i18n.t(feature.nav?.labelKey ?? ""))).toEqual(EXPECTED_ENTRIES);
    for (const feature of withNav) {
      const label = i18n.t(feature.nav?.labelKey ?? "");
      const link = within(nav).getByRole("link", { name: escapeRegExp(label) });
      expect(link).toHaveAttribute("href", feature.path);
    }
  });

  it("shows the logo title and the tracking heading, no help link", async () => {
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Hauptnavigation" });
    expect(within(nav).getByRole("link", { name: "Halewise – zur Startseite" })).toHaveTextContent("Halewise");
    expect(within(nav).getByText("Tracking")).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: "Hilfe" })).not.toBeInTheDocument();
  });

  it("loads the feature page lazily when an entry is clicked", async () => {
    const { user, router } = renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Hauptnavigation" });
    await user.click(within(nav).getByRole("link", { name: "Gewicht" }));
    const trend = await screen.findByTestId("trend-weight");
    await waitFor(() => {
      expect(trend).toHaveTextContent("82,3 kg");
    });
    expect(router.state.location.pathname).toBe("/weight");
    expect(within(nav).getByRole("link", { name: "Gewicht" })).toHaveAttribute("aria-current", "page");
  });

  it("shows the running version small at the bottom", async () => {
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Hauptnavigation" });
    const label = await within(nav).findByTestId("build-label");
    expect(label).toHaveTextContent("Version dev · fcc2af7");
    expect(label).toHaveAttribute("title", expect.stringContaining("fcc2af7d5e0b4c3a2f1e0d9c8b7a6f5e4d3c2b1a"));
  });

  it("says 'lokal' when the backend has no build information", async () => {
    server.use(http.get("/api/system/health", () => HttpResponse.json(testHealth({}))));
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Hauptnavigation" });
    expect(await within(nav).findByTestId("build-label")).toHaveTextContent("lokal");
  });

  it("can be hidden and shown again", async () => {
    const { user } = renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Seitenleiste schließen" }));
    expect(screen.queryByRole("navigation", { name: "Hauptnavigation" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Seitenleiste öffnen" }));
    expect(screen.getByRole("navigation", { name: "Hauptnavigation" })).toBeInTheDocument();
  });

  it("UX-07: on a phone the sidebar is a modal overlay that keeps and returns the focus", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: false, // narrow screen
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    try {
      const { user } = renderApp("/");
      await screen.findByRole("heading", { name: "Was steht an?" });
      const opener = await screen.findByRole("button", { name: "Seitenleiste öffnen" });
      await user.click(opener);
      const overlay = screen.getByRole("dialog", { name: "Seitenleiste" });
      expect(overlay).toHaveAttribute("aria-modal", "true");
      expect(overlay.contains(document.activeElement)).toBe(true);
      for (let step = 0; step < 30; step += 1) {
        await user.tab();
        expect(overlay.contains(document.activeElement)).toBe(true); // Tab never leaves the overlay
      }
      await user.keyboard("{Escape}");
      expect(screen.queryByRole("dialog", { name: "Seitenleiste" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Seitenleiste öffnen" })).toHaveFocus();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("hides the pages of switched-off modules and explains their addresses", async () => {
    server.use(
      http.get("/api/system/capabilities", () =>
        HttpResponse.json(testCapabilities(ALL_MODULES.filter((name) => name !== "nutrition" && name !== "coach"))),
      ),
    );
    renderApp("/nutrition");
    const nav = await screen.findByRole("navigation", { name: "Hauptnavigation" });
    await waitFor(() => {
      expect(within(nav).queryByRole("link", { name: "Ernährung" })).not.toBeInTheDocument();
    });
    expect(within(nav).queryByRole("link", { name: "Trainer" })).not.toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: /Gewicht/ })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 2, name: "Nicht verfügbar" })).toBeInTheDocument();
  });

  it("shows a not-found page for unknown paths", async () => {
    renderApp("/gibt-es-nicht");
    expect(await screen.findByRole("heading", { level: 2, name: "Seite nicht gefunden" })).toBeInTheDocument();
  });
});

describe("collectFeatures", () => {
  const page = () => Promise.resolve({ default: () => null });
  const manifest = (id: string, path: string, extra: Partial<FeatureManifest> = {}) =>
    defineFeature({ id, path, page, ...extra });

  it("sorts by section and order and puts features without nav last", () => {
    const sorted = collectFeatures({
      "../features/b/index.ts": {
        default: manifest("b", "/b", { nav: { section: "bottom", order: 10, icon: "settings", labelKey: "b" } }),
      },
      "../features/hidden/index.ts": { default: manifest("hidden", "/hidden") },
      "../features/a/index.ts": {
        default: manifest("a", "/a", { nav: { section: "top", order: 20, icon: "house", labelKey: "a" } }),
      },
      "../features/c/index.ts": {
        default: manifest("c", "/c", { nav: { section: "top", order: 10, icon: "plus", labelKey: "c" } }),
      },
    });
    expect(sorted.map((feature) => feature.id)).toEqual(["c", "a", "b", "hidden"]);
  });

  it("rejects an id that differs from its folder", () => {
    expect(() => collectFeatures({ "../features/x/index.ts": { default: manifest("y", "/y") } })).toThrow(
      /src\/features\/y/,
    );
  });

  it("rejects a route declared twice", () => {
    expect(() =>
      collectFeatures({
        "../features/x/index.ts": { default: manifest("x", "/same") },
        "../features/y/index.ts": { default: manifest("y", "/same") },
      }),
    ).toThrow(/declared by both/);
  });
});
