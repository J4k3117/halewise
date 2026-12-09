// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import type { PhotoAssessment, PhotoStatus, ProgressPhoto } from "./api";
import type * as PhotoModule from "./photo";
import { groupByWeek, isoWeek, weekStart } from "./photos";

const NEW_PHOTO = "data:image/jpeg;base64,/9j/TkVX";
vi.mock("./photo", async (importOriginal) => ({
  ...(await importOriginal<typeof PhotoModule>()),
  resizePhoto: vi.fn(() => Promise.resolve(NEW_PHOTO)),
}));

function photo(id: string, day: string, pose: ProgressPhoto["pose"]): ProgressPhoto {
  return { id, day, pose, mediaType: "image/jpeg", createdAt: `${day}T07:00:00Z` };
}

const PHOTOS: ProgressPhoto[] = [
  photo("01a0c450-6c00-7000-8000-0000000000a1", "2026-10-26", "front"),
  photo("01a0c450-6c00-7000-8000-0000000000a2", "2026-10-26", "side"),
  photo("01a0c450-6c00-7000-8000-0000000000a3", "2026-11-03", "front"),
];

function mockPhotos(status: PhotoStatus, photos: ProgressPhoto[] = PHOTOS, assessments: PhotoAssessment[] = []) {
  server.use(
    http.get("/api/body/photos", () => HttpResponse.json(photos)),
    http.get("/api/body/photos/status", () => HttpResponse.json(status)),
    http.get("/api/body/assessments", () => HttpResponse.json(assessments)),
  );
}

const ASSESSMENT: PhotoAssessment = {
  id: "01a0c450-6c00-7000-8000-0000000000c1",
  day: "2026-11-03",
  referenceDay: "2026-10-06",
  kfaVon: 15,
  kfaBis: 18.5,
  richtung: "besser",
  empfehlung: "diaet_weiter",
  begruendung: "Taille schmaler, Bauchlinie sichtbar.",
  createdAt: "2026-11-03T08:00:00Z",
};

describe("progress photo helpers", () => {
  it("finds the Monday and the ISO week of a day", () => {
    expect(weekStart("2026-11-13")).toBe("2026-11-09");
    expect(weekStart("2026-11-09")).toBe("2026-11-09");
    expect(weekStart("2026-11-15")).toBe("2026-11-09");
    expect(isoWeek("2026-11-09")).toBe(46);
    expect(isoWeek("2027-01-01")).toBe(53);
    expect(isoWeek("2025-12-29")).toBe(1);
  });

  it("groups photos by week, newest first, keeping the newest photo per pose", () => {
    const retaken = photo("01a0c450-6c00-7000-8000-0000000000a4", "2026-11-05", "front");
    const weeks = groupByWeek([...PHOTOS, retaken]);
    expect(weeks.map((week) => week.start)).toEqual(["2026-11-02", "2026-10-26"]);
    expect(weeks[0]?.photos.front?.id).toBe(retaken.id);
    expect(weeks[1]?.photos.side?.id).toBe(PHOTOS[1]?.id);
  });
});

describe("progress photos on the weight page", () => {
  it("says when photos are due and shows the timeline and the comparison", async () => {
    mockPhotos({ due: true, lastDay: "2026-11-03", daysSince: 10, intervalDays: 7 });
    renderApp("/weight");
    expect(await screen.findByTestId("photo-status")).toHaveTextContent(
      "Neue Fotos fällig – die letzten sind 10 Tage alt.",
    );
    expect(screen.getByText(/Die Fotos bleiben auf deinem eigenen Server/)).toBeInTheDocument();

    const weeks = within(await screen.findByRole("list", { name: "Zeitleiste" })).getAllByRole("listitem");
    expect(weeks).toHaveLength(2);
    expect(weeks[0]).toHaveTextContent("KW 45 · ab 02.11.2026");
    expect(screen.getByRole("img", { name: "Seitlich vom 26.10.2026" })).toHaveAttribute(
      "src",
      `/api/body/photos/${PHOTOS[1]?.id ?? ""}/image`,
    );

    // Only the front pose has two photos: oldest vs. newest by default.
    expect(screen.getByRole("heading", { name: "Vorher – nachher" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Vorher (26.10.2026)" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Nachher (03.11.2026)" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Vergleich verschieben" })).toHaveValue("50");
  });

  it("counts down to the next photos and asks for the first ones without photos", async () => {
    mockPhotos({ due: false, lastDay: "2026-11-10", daysSince: 3, intervalDays: 7 });
    const first = renderApp("/weight");
    expect(await screen.findByTestId("photo-status")).toHaveTextContent("Nächste Fotos in 4 Tagen.");
    first.unmount();

    mockPhotos({ due: true, intervalDays: 7 }, []);
    renderApp("/weight");
    expect(await screen.findByTestId("photo-status")).toHaveTextContent("Noch keine Fotos");
    expect(screen.queryByRole("list", { name: "Zeitleiste" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Vorher – nachher" })).not.toBeInTheDocument();
  });

  it("takes a photo with the last photo of the same pose as ghost image", async () => {
    mockPhotos({ due: true, lastDay: "2026-11-03", daysSince: 10, intervalDays: 7 });
    const posted: unknown[] = [];
    server.use(
      http.post("/api/body/photos", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json(photo("01a0c450-6c00-7000-8000-0000000000b1", "2026-11-13", "front"), {
          status: 201,
        });
      }),
    );
    const { user } = renderApp("/weight");
    await user.click(await screen.findByRole("button", { name: "Foto Vorne aufnehmen" }));
    const sheet = await screen.findByRole("dialog", { name: "Foto: Vorne" });
    expect(within(sheet).getByTestId("ghost")).toHaveAttribute("src", `/api/body/photos/${PHOTOS[2]?.id ?? ""}/image`);
    expect(within(sheet).getByText(/letztes Foto vom 03.11.2026/)).toBeInTheDocument();
    expect(within(sheet).getByText("Morgens, nüchtern und nach dem Toilettengang.")).toBeInTheDocument();
    const save = within(sheet).getByRole("button", { name: "Speichern" });
    expect(save).toBeDisabled();

    await user.upload(
      within(sheet).getByLabelText("Foto aufnehmen oder wählen"),
      new File(["jpeg"], "front.jpg", { type: "image/jpeg" }),
    );
    expect(await within(sheet).findByRole("img", { name: "Neues Foto" })).toHaveAttribute("src", NEW_PHOTO);
    await user.click(save);
    await waitFor(() => {
      expect(posted).toEqual([{ pose: "front", image: NEW_PHOTO }]);
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Foto: Vorne" })).not.toBeInTheDocument();
    });
  });

  it("falls back to the file input when the live camera cannot be opened", async () => {
    mockPhotos({ due: true, intervalDays: 7 }, []);
    const getUserMedia = vi.fn(() => Promise.reject(new Error("denied")));
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
    try {
      const { user } = renderApp("/weight");
      await user.click(await screen.findByRole("button", { name: "Foto Hinten aufnehmen" }));
      const sheet = await screen.findByRole("dialog", { name: "Foto: Hinten" });
      expect(within(sheet).queryByTestId("ghost")).not.toBeInTheDocument();
      await user.click(within(sheet).getByRole("button", { name: "Kamera starten" }));
      expect(await within(sheet).findByText(/Die Kamera ließ sich nicht öffnen/)).toBeInTheDocument();
      expect(getUserMedia).toHaveBeenCalledWith(expect.objectContaining({ audio: false }));
      expect(within(sheet).queryByRole("button", { name: "Kamera starten" })).not.toBeInTheDocument();
      expect(within(sheet).getByRole("button", { name: "Foto wählen" })).toBeInTheDocument();
    } finally {
      Reflect.deleteProperty(navigator, "mediaDevices");
    }
  });

  it("deletes a photo after confirming", async () => {
    mockPhotos({ due: false, lastDay: "2026-11-10", daysSince: 3, intervalDays: 7 });
    let deleted: string | null = null;
    server.use(
      http.delete("/api/body/photos/:id", ({ params }) => {
        deleted = String(params.id);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/weight");
    await user.click(await screen.findByRole("button", { name: "Foto Seitlich vom 26.10.2026 löschen" }));
    await user.click(await screen.findByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(deleted).toBe(PHOTOS[1]?.id);
    });
  });

  it("shows the latest rough assessment with its disclaimer", async () => {
    mockPhotos({ due: false, lastDay: "2026-11-03", daysSince: 3, intervalDays: 7 }, PHOTOS, [ASSESSMENT]);
    renderApp("/weight");
    const card = await screen.findByTestId("assessment");
    expect(card).toHaveTextContent("Diät weiterführen");
    expect(card).toHaveTextContent("Körperfett etwa 15–18,5 %");
    expect(card).toHaveTextContent("besser als vorher");
    expect(card).toHaveTextContent("Taille schmaler, Bauchlinie sichtbar.");
    expect(card).toHaveTextContent("Fotos vom 03.11.2026 im Vergleich zum 06.10.2026");
    expect(screen.getByText("grobe Schätzung")).toBeInTheDocument();
    expect(screen.getByText(/gehen die Fotos an das eingestellte KI-Modell/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Neu einschätzen" })).toBeEnabled();
  });

  it("assesses the newest photos on request and explains a missing model", async () => {
    mockPhotos({ due: false, lastDay: "2026-11-03", daysSince: 3, intervalDays: 7 });
    let calls = 0;
    server.use(
      http.post("/api/body/photos/assess", () => {
        calls += 1;
        if (calls === 1) {
          return HttpResponse.json(
            { type: "about:blank", title: "LLM unavailable", status: 503, code: "llm_unavailable", detail: "x" },
            { status: 503 },
          );
        }
        server.use(http.get("/api/body/assessments", () => HttpResponse.json([{ ...ASSESSMENT, referenceDay: null }])));
        return HttpResponse.json({ ...ASSESSMENT, referenceDay: null }, { status: 201 });
      }),
    );
    const { user } = renderApp("/weight");
    expect(await screen.findByText(/Noch keine Einschätzung/)).toBeInTheDocument();
    const start = screen.getByRole("button", { name: "Fotos einschätzen lassen" });
    await user.click(start);
    expect(await screen.findByRole("alert")).toHaveTextContent("Kein KI-Modell erreichbar.");

    await user.click(start);
    const card = await screen.findByTestId("assessment");
    expect(card).toHaveTextContent("Fotos vom 03.11.2026 · noch kein Vergleich");
    expect(card).not.toHaveTextContent("besser als vorher");
    expect(calls).toBe(2);
  });

  it("cannot assess without photos", async () => {
    mockPhotos({ due: true, intervalDays: 7 }, []);
    renderApp("/weight");
    expect(await screen.findByRole("button", { name: "Fotos einschätzen lassen" })).toBeDisabled();
  });
});
