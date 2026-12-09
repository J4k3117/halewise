// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import type { components } from "../../lib/api/gen/llm";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";

type Endpoint = components["schemas"]["Endpoint"];

const OLLAMA: Endpoint = {
  id: "e1",
  name: "Ollama zu Hause",
  kind: "openai_compatible",
  model: "qwen3:14b",
  baseUrl: "http://ollama:11434/v1",
  hasApiKey: true,
  createdAt: "2026-11-10T08:00:00Z",
};

const WHISPER: Endpoint = {
  id: "e2",
  name: "Whisper",
  kind: "whisper",
  model: "",
  baseUrl: "http://whisper:8000/v1",
  hasApiKey: false,
  createdAt: "2026-11-10T08:00:00Z",
};

async function section() {
  return screen.findByRole("region", { name: "KI-Modelle" });
}

describe("settings – AI models", () => {
  it("explains which features need vision and speech models", async () => {
    renderApp("/settings");
    const region = await section();
    const hints = within(region).getByRole("complementary", { name: "Was die Funktionen brauchen" });
    expect(hints).toHaveTextContent(/Essensfoto und Foto-Einschätzung: ein Modell mit Bildverständnis/);
    expect(hints).toHaveTextContent(/Spracheingabe: ein Spracherkennungsmodell \(Whisper\)/);
    expect(await within(region).findByText(/Noch keine Endpunkte/)).toBeInTheDocument();
    expect(await within(region).findByTestId("ai-status-coach")).toHaveTextContent("Bereit · fake:regeln");
  });

  it("shows stored endpoints without their key and tests the connection", async () => {
    server.use(
      http.get("/api/llm/endpoints", () => HttpResponse.json([OLLAMA])),
      http.post("/api/llm/endpoints/e1/test", () =>
        HttpResponse.json({ ok: true, model: "openai_compatible:qwen3:14b", latencyMs: 1234, reply: "OK" }),
      ),
    );
    const { user } = renderApp("/settings");
    const card = await within(await section()).findByRole("listitem", { name: "Ollama zu Hause" });
    expect(card).toHaveTextContent("API-Schlüssel: gesetzt");
    expect(card).toHaveTextContent("Modell: qwen3:14b");
    await user.click(within(card).getByRole("button", { name: "Verbindung testen" }));
    expect(await within(card).findByRole("status")).toHaveTextContent("Verbunden · Antwort nach 1,2 s: „OK“");
  });

  it("reports a failed connection test", async () => {
    server.use(
      http.get("/api/llm/endpoints", () => HttpResponse.json([OLLAMA])),
      http.post("/api/llm/endpoints/e1/test", () =>
        HttpResponse.json({ ok: false, detail: 'Sprachmodell-Fehler 404: model "qwen3:14b" not found' }),
      ),
    );
    const { user } = renderApp("/settings");
    const card = await within(await section()).findByRole("listitem", { name: "Ollama zu Hause" });
    await user.click(within(card).getByRole("button", { name: "Verbindung testen" }));
    expect(await within(card).findByRole("alert")).toHaveTextContent("Keine Verbindung: Sprachmodell-Fehler 404");
  });

  it("creates an endpoint", async () => {
    const created: unknown[] = [];
    server.use(
      http.post("/api/llm/endpoints", async ({ request }) => {
        const body = await request.json();
        created.push(body);
        return HttpResponse.json({ ...OLLAMA, hasApiKey: false }, { status: 201 });
      }),
    );
    const { user } = renderApp("/settings");
    const region = await section();
    await user.click(within(region).getByRole("button", { name: "Endpunkt anlegen" }));
    const form = within(region).getByRole("form", { name: "Neuer Endpunkt" });
    await user.type(within(form).getByLabelText("Name"), "Ollama zu Hause");
    await user.type(within(form).getByLabelText(/^Basis-URL/), "http://ollama:11434/v1");
    await user.type(within(form).getByLabelText(/^Modell/), "qwen3:14b");
    await user.click(within(form).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(created).toEqual([
        {
          kind: "openai_compatible",
          name: "Ollama zu Hause",
          baseUrl: "http://ollama:11434/v1",
          model: "qwen3:14b",
          apiKey: null,
        },
      ]);
    });
    await waitFor(() => {
      expect(within(region).queryByRole("form")).not.toBeInTheDocument();
    });
  });

  it("keeps a stored key unless it is replaced or removed", async () => {
    const patches: unknown[] = [];
    server.use(
      http.get("/api/llm/endpoints", () => HttpResponse.json([OLLAMA])),
      http.patch("/api/llm/endpoints/e1", async ({ request }) => {
        patches.push(await request.json());
        return HttpResponse.json({ ...OLLAMA, hasApiKey: false });
      }),
    );
    const { user } = renderApp("/settings");
    const card = await within(await section()).findByRole("listitem", { name: "Ollama zu Hause" });
    await user.click(within(card).getByRole("button", { name: "Bearbeiten" }));
    const form = within(card).getByRole("form", { name: "Endpunkt bearbeiten" });
    const key = within(form).getByLabelText("API-Schlüssel (optional)");
    expect(key).toHaveValue("");
    expect(key).toHaveAttribute("placeholder", "Gesetzt – leer lassen, um ihn zu behalten");
    await user.click(within(form).getByRole("checkbox", { name: "Gespeicherten Schlüssel entfernen" }));
    await user.click(within(form).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(patches).toEqual([
        { name: "Ollama zu Hause", baseUrl: "http://ollama:11434/v1", model: "qwen3:14b", apiKey: "" },
      ]);
    });
  });

  it("assigns endpoints to roles, offering only fitting kinds", async () => {
    const bindings: unknown[] = [];
    server.use(
      http.get("/api/llm/endpoints", () => HttpResponse.json([OLLAMA, WHISPER])),
      http.put("/api/llm/roles/:role", async ({ params, request }) => {
        const body = (await request.json()) as { endpointId: string | null };
        bindings.push({ role: params.role, ...body });
        return HttpResponse.json({ role: params.role, ...body });
      }),
      http.get("/api/llm/status/transcribe", () =>
        HttpResponse.json({ role: "transcribe", available: false, detail: "Keine Spracherkennung eingerichtet" }),
      ),
    );
    const { user } = renderApp("/settings");
    const region = await section();
    const coach = within(region).getByLabelText("Trainer");
    await within(region).findByRole("listitem", { name: "Whisper" });
    expect(
      within(coach)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Standard (Server-Konfiguration)", "Ollama zu Hause"]);
    const voice = within(region).getByLabelText("Spracheingabe");
    expect(
      within(voice)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Standard (Server-Konfiguration)", "Whisper"]);
    expect(await within(region).findByTestId("ai-status-transcribe")).toHaveTextContent(
      "Nicht verfügbar – Keine Spracherkennung eingerichtet",
    );
    await user.selectOptions(voice, "e2");
    await waitFor(() => {
      expect(bindings).toEqual([{ role: "transcribe", endpointId: "e2" }]);
    });
  });

  it("deletes an endpoint after confirmation", async () => {
    let deleted = false;
    server.use(
      http.get("/api/llm/endpoints", () => HttpResponse.json([OLLAMA])),
      http.delete("/api/llm/endpoints/e1", () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/settings");
    const card = await within(await section()).findByRole("listitem", { name: "Ollama zu Hause" });
    await user.click(within(card).getByRole("button", { name: "Löschen" }));
    const dialog = await screen.findByRole("alertdialog");
    await user.click(within(dialog).getByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(deleted).toBe(true);
    });
  });
});
