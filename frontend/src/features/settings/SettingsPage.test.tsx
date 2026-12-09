// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp } from "../../test/render";
import { server } from "../../test/server";

const CONNECTED = {
  configured: true,
  connected: true,
  lastSyncAt: "2026-11-10T08:00:00Z",
  lastError: null,
  imported: 12,
};

afterEach(() => {
  vi.restoreAllMocks();
});

async function connections() {
  return screen.findByRole("region", { name: "Verbindungen" });
}

describe("settings – language", () => {
  it("switches the UI live, sets <html lang> and saves the language on the server", async () => {
    const saved: unknown[] = [];
    server.use(
      http.patch("/api/settings", async ({ request }) => {
        const body = (await request.json()) as { language: string };
        saved.push(body);
        return HttpResponse.json(body);
      }),
    );
    const { user } = renderApp("/settings");
    const language = await screen.findByRole("group", { name: "Sprache" });
    expect(within(language).getByRole("radio", { name: "Deutsch" })).toBeChecked();
    expect(document.documentElement.lang).toBe("de");

    await user.click(within(language).getByRole("radio", { name: "English" }));

    expect(await screen.findByRole("group", { name: "Language" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Settings", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "English" })).toBeChecked();
    expect(document.documentElement.lang).toBe("en");
    await waitFor(() => {
      expect(saved).toEqual([{ language: "en" }]);
    });
  });
});

describe("settings – Withings", () => {
  it("explains what is missing when Withings is not set up", async () => {
    renderApp("/settings");
    const section = await connections();
    expect(await within(section).findByText(/Noch nicht eingerichtet/)).toBeInTheDocument();
    expect(within(section).getByText(/docs\/operations\.md/)).toBeInTheDocument();
    expect(within(section).queryByRole("link")).not.toBeInTheDocument();
  });

  it("starts the login at Withings", async () => {
    const assign = vi.fn();
    const { href, origin, protocol, host, hostname, port, pathname, search, hash } = window.location;
    const location = { href, origin, protocol, host, hostname, port, pathname, search, hash, assign };
    vi.spyOn(window, "location", "get").mockReturnValue(location as unknown as Location);
    server.use(
      http.get("/api/integrations/withings", () =>
        HttpResponse.json({ configured: true, connected: false, imported: 0 }),
      ),
      http.post("/api/integrations/withings/connect", () =>
        HttpResponse.json({ url: "https://account.withings.com/oauth2_user/authorize2?state=s1" }),
      ),
    );
    const { user } = renderApp("/settings");
    const section = await connections();
    await user.click(await within(section).findByRole("button", { name: "Mit Withings verbinden" }));
    await waitFor(() => {
      expect(assign).toHaveBeenCalledWith("https://account.withings.com/oauth2_user/authorize2?state=s1");
    });
  });

  it("shows the connection, fetches now and confirms the login", async () => {
    server.use(
      http.get("/api/integrations/withings", () => HttpResponse.json(CONNECTED)),
      http.post("/api/integrations/withings/sync", () => HttpResponse.json({ imported: 2, duplicates: 0 })),
    );
    const { user } = renderApp("/settings?withings=ok");
    const section = await connections();
    expect(await within(section).findByTestId("withings-status")).toHaveTextContent("12 Messungen übernommen");
    expect(within(section).getByText("Withings ist verbunden.")).toBeInTheDocument();
    await user.click(within(section).getByRole("button", { name: "Jetzt abrufen" }));
    expect(await within(section).findByText("2 neue Gewichte übernommen.")).toBeInTheDocument();
  });

  it("reports a failed login", async () => {
    renderApp("/settings?withings=error");
    const section = await connections();
    expect(await within(section).findByText(/hat nicht geklappt/)).toBeInTheDocument();
  });
});
