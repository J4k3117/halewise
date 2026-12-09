// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderApp } from "../test/render";
import { LEGACY_PATHS, translateLegacySearch } from "./legacyRoutes";

describe("old German paths", () => {
  it.each(Object.entries(LEGACY_PATHS).filter(([, to]) => to !== "/coach"))("forwards %s to %s", async (from, to) => {
    const { router } = renderApp(from);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(to);
    });
  });

  it("translates the old query parameters", async () => {
    const { router } = renderApp("/statistiken?tab=koerper&range=4w");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/statistics");
    });
    expect(router.state.location.search).toBe("?tab=body&range=4w");
    expect(await screen.findByRole("tab", { name: "Körper", selected: true })).toBeInTheDocument();
  });

  it("keeps the Withings result of old settings links", async () => {
    const { router } = renderApp("/einstellungen?withings=fehler");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/settings");
    });
    expect(router.state.location.search).toBe("?withings=error");
  });

  it("maps every old parameter name and value", () => {
    expect(translateLegacySearch("?tag=2026-01-31&scan=1")).toBe("?day=2026-01-31&scan=1");
    expect(translateLegacySearch("tab=ernaehrung")).toBe("?tab=nutrition");
    expect(translateLegacySearch("?tab=zusammenhaenge")).toBe("?tab=relations");
    expect(translateLegacySearch("?tab=training")).toBe("?tab=training");
    expect(translateLegacySearch("")).toBe("");
  });
});
