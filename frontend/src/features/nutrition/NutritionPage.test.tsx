// SPDX-License-Identifier: AGPL-3.0-only

import { act, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse, type JsonBodyType } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { closeCoach } from "../../lib/chat";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";
import type { DaySummary, DiaryEntry, Food, FoodUsage, NutrientInfo, PhotoEstimate, SavedMeal } from "./api";
import { entryAmount, isoDay, mealForHour, parseBarcode, parseDay, shiftDay } from "./format";

const PHOTO = "data:image/jpeg;base64,/9j/QUJD";
vi.mock("./photo", () => ({ resizePhoto: vi.fn(() => Promise.resolve(PHOTO)) }));

const TODAY = isoDay(new Date());
const YESTERDAY = shiftDay(TODAY, -1);

const SKYR: Food = {
  id: "01a0c450-6c00-7000-8000-00000000f001",
  source: "fake",
  sourceId: "skyr",
  name: "Skyr natur",
  brand: "Hofmolkerei",
  barcode: "4000000000013",
  nutrients: { kcal: 65, protein: 11, fat: 0.2, carbs: 4, calcium: 100 },
  servings: [{ label: "1 Becher", grams: 150 }],
};

const ENTRY: DiaryEntry = {
  id: "01a0c450-6c00-7000-8000-00000000e001",
  day: TODAY,
  meal: "breakfast",
  foodId: SKYR.id,
  foodName: "Skyr natur",
  foodBrand: "Hofmolkerei",
  amountG: 200,
  nutrients: { kcal: 130, protein: 22, fat: 0.4, carbs: 8, calcium: 200 },
  createdAt: `${TODAY}T07:00:00Z`,
};

const NUTRIENTS: NutrientInfo[] = [
  { code: "fiber", label: "Ballaststoffe", unit: "g", group: "macro", reference: 30, upperLimit: false },
  { code: "salt", label: "Salz", unit: "g", group: "macro", reference: 6, upperLimit: true },
  { code: "vitamin_c", label: "Vitamin C", unit: "mg", group: "vitamin", reference: 110, upperLimit: false },
  { code: "calcium", label: "Calcium", unit: "mg", group: "mineral", reference: 1000, upperLimit: false },
];

const BUDGET = { kcal: 2200, protein: 150, fat: 70, carbs: 250 };

function summaryOf(day: string, entries: DiaryEntry[]): DaySummary {
  const sum = (items: DiaryEntry[]) => {
    const totals: Record<string, number> = {};
    for (const item of items) {
      for (const [code, value] of Object.entries(item.nutrients)) {
        totals[code] = (totals[code] ?? 0) + value;
      }
    }
    return totals;
  };
  const totals = sum(entries);
  return {
    day,
    meals: (["breakfast", "lunch", "dinner", "snack"] as const).map((meal) => {
      const items = entries.filter((entry) => entry.meal === meal);
      return { meal, entries: items, totals: sum(items) };
    }),
    totals,
    budget: BUDGET,
    remaining: {
      kcal: BUDGET.kcal - (totals.kcal ?? 0),
      protein: BUDGET.protein - (totals.protein ?? 0),
      fat: BUDGET.fat - (totals.fat ?? 0),
      carbs: BUDGET.carbs - (totals.carbs ?? 0),
    },
  };
}

const RECENT: FoodUsage[] = [{ food: SKYR, count: 3, lastAmountG: 200, lastDay: YESTERDAY }];

/** Days the page asked for. */
let requestedDays: string[] = [];

beforeEach(() => {
  requestedDays = [];
  server.use(
    http.get("/api/nutrition/days/:day", ({ params }) => {
      const day = String(params.day);
      requestedDays.push(day);
      return HttpResponse.json(summaryOf(day, day === TODAY ? [ENTRY] : []));
    }),
    http.get("/api/foods/nutrients", () => HttpResponse.json(NUTRIENTS)),
    http.get("/api/nutrition/foods/recent", () => HttpResponse.json(RECENT)),
    http.get("/api/nutrition/foods/frequent", () => HttpResponse.json([])),
    http.get("/api/foods/search", ({ request }) => {
      const q = new URL(request.url).searchParams.get("q") ?? "";
      return HttpResponse.json(q.toLowerCase().includes("skyr") ? [SKYR] : []);
    }),
  );
});

/** Records the JSON body of the next request to `path` and answers with `response`. */
function capture(method: "post" | "patch" | "put", path: string, response: JsonBodyType, status = 200) {
  const calls: unknown[] = [];
  server.use(
    http[method](path, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(response, { status });
    }),
  );
  return calls;
}

/** Mocks the coach API and records the turns the coach window sends (it opens above the page). */
function coachTurns(): { text: string; image?: string }[] {
  const turns: { text: string; image?: string }[] = [];
  server.use(
    http.post("/api/coach/sessions", () =>
      HttpResponse.json(
        { id: "01a0c450-6c00-7000-8000-0000000000c1", title: "", createdAt: TODAY, updatedAt: TODAY },
        { status: 201 },
      ),
    ),
    http.post("/api/coach/sessions/:id/turns", async ({ request }) => {
      turns.push((await request.json()) as { text: string; image?: string });
      const parts = [{ type: "start", messageId: "a1" }, { type: "finish" }];
      const body = [...parts.map((part) => JSON.stringify(part)), "[DONE]"].map((data) => `data: ${data}\n\n`);
      return new HttpResponse(body.join(""), { headers: { "Content-Type": "text/event-stream" } });
    }),
  );
  return turns;
}

/** The coach window is a module-wide store: close it after each test. */
afterEach(() => {
  act(() => {
    closeCoach();
  });
});

describe("nutrition page", () => {
  it("shows kcal and macros against the budget and the meals", async () => {
    renderApp("/nutrition");
    expect(await screen.findByTestId("kcal-eaten")).toHaveTextContent("130 von 2.200 kcal");
    expect(screen.getByTestId("kcal-left")).toHaveTextContent("Noch 2.070 kcal");
    const protein = screen.getByRole("progressbar", { name: "Protein" });
    expect(protein).toHaveAttribute("aria-valuenow", "22");
    expect(protein).toHaveAttribute("aria-valuemax", "150");
    expect(screen.getByText("22 / 150 g")).toBeInTheDocument();
    const breakfast = screen.getByRole("list", { name: "Frühstück" });
    expect(within(breakfast).getByText("Skyr natur")).toBeInTheDocument();
    expect(within(breakfast).getByText(/200 g · Hofmolkerei/)).toBeInTheDocument();
  });

  it("adds a recent food in three taps with the last amount", async () => {
    const posted = capture("post", "/api/nutrition/entries", ENTRY, 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Zu Frühstück hinzufügen" }));
    const sheet = await screen.findByRole("dialog", { name: "Zu Frühstück hinzufügen" });
    await user.click(await within(sheet).findByRole("button", { name: /Skyr natur/ }));
    expect(within(sheet).getByTestId("amount-preview")).toHaveTextContent("130 kcal · P 22 g");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Hinzufügen" }));
    await waitFor(() => {
      expect(posted).toEqual([{ foodId: SKYR.id, meal: "breakfast", amountG: 200, day: TODAY }]);
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("searches a food and adds servings", async () => {
    const posted = capture("post", "/api/nutrition/entries", ENTRY, 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Zu Snacks hinzufügen" }));
    const sheet = await screen.findByRole("dialog");
    await user.type(within(sheet).getByRole("searchbox"), "skyr");
    expect(within(sheet).getByRole("tab", { name: "Suche" })).toHaveAttribute("aria-selected", "true");
    await user.click(await within(sheet).findByRole("button", { name: /Skyr natur/ }));
    expect(within(sheet).getByRole("tab", { name: "1 Becher (150 g)" })).toHaveAttribute("aria-selected", "true");
    expect(within(sheet).getByTestId("amount-preview")).toHaveTextContent("98 kcal");
    await user.click(within(sheet).getByRole("button", { name: "Menge +0,5" }));
    await user.click(within(sheet).getByRole("button", { name: "Hinzufügen" }));
    await waitFor(() => {
      expect(posted).toEqual([{ foodId: SKYR.id, meal: "snack", servings: 1.5, servingLabel: "1 Becher", day: TODAY }]);
    });
  });

  it("switches between grams and servings", async () => {
    const posted = capture("post", "/api/nutrition/entries", ENTRY, 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Zu Mittagessen hinzufügen" }));
    const sheet = await screen.findByRole("dialog");
    await user.click(await within(sheet).findByRole("button", { name: /Skyr natur/ }));
    await user.click(within(sheet).getByRole("tab", { name: "1 Becher (150 g)" }));
    await user.click(within(sheet).getByRole("tab", { name: "Gramm" }));
    await user.click(within(sheet).getByRole("tab", { name: "Abendessen" }));
    await user.click(within(sheet).getByRole("button", { name: "Hinzufügen" }));
    await waitFor(() => {
      expect(posted).toEqual([{ foodId: SKYR.id, meal: "dinner", amountG: 225, day: TODAY }]);
    });
  });

  it("edits and deletes entries", async () => {
    const patched = capture("patch", "/api/nutrition/entries/:id", ENTRY);
    let deleted: string | null = null;
    server.use(
      http.delete("/api/nutrition/entries/:id", ({ params }) => {
        deleted = String(params.id);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Details zu Skyr natur" }));
    await user.click(await screen.findByRole("button", { name: "Skyr natur bearbeiten" }));
    const sheet = await screen.findByRole("dialog", { name: "Eintrag bearbeiten" });
    await user.click(within(sheet).getByRole("button", { name: "Menge +10" }));
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(patched).toEqual([{ amountG: 210 }]);
    });

    await user.click(await screen.findByRole("button", { name: "Skyr natur löschen" }));
    await waitFor(() => {
      expect(deleted).toBe(ENTRY.id);
    });
  });

  it("shows the details of an entry per 100 g below it and hides them on a second tap", async () => {
    const { user } = renderApp("/nutrition");
    const row = await screen.findByRole("button", { name: "Details zu Skyr natur" });
    expect(row).toHaveAttribute("aria-expanded", "false");
    await user.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    const per100 = await screen.findByRole("region", { name: "Pro 100 g" });
    expect(per100).toHaveTextContent("65 kcal");
    expect(per100).toHaveTextContent("11 g");
    expect(per100).toHaveTextContent("Ballaststoffekeine Angabe");
    const minerals = screen.getByRole("region", { name: "Mineralstoffe" });
    expect(minerals).toHaveTextContent("Calcium100 mg / 100 g · 20 % des Tagesbedarfs");
    expect(screen.getByText("1 weiterer Nährwert ohne Angabe")).toBeInTheDocument();
    await user.click(row);
    expect(screen.queryByRole("region", { name: "Pro 100 g" })).not.toBeInTheDocument();
  });

  it("links the web source of a food in the details", async () => {
    server.use(
      http.get(`/api/foods/${SKYR.id}`, () =>
        HttpResponse.json({ ...SKYR, sourceUrl: "https://www.hersteller.de/skyr" }),
      ),
    );
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Details zu Skyr natur" }));
    const link = await screen.findByRole("link", { name: "www.hersteller.de" });
    expect(link).toHaveAttribute("href", "https://www.hersteller.de/skyr");
  });

  it("copies yesterday", async () => {
    const posted = capture("post", "/api/nutrition/days/copy", [ENTRY], 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Gestern kopieren" }));
    await waitFor(() => {
      expect(posted).toEqual([{ sourceDay: YESTERDAY, targetDay: TODAY }]);
    });
    expect(await screen.findByRole("status")).toHaveTextContent("1 Eintrag kopiert.");
  });

  it("edits the budget", async () => {
    const put = capture("put", "/api/nutrition/budget", { ...BUDGET, protein: 155 });
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Budget" }));
    const sheet = await screen.findByRole("dialog", { name: "Tagesbudget" });
    await user.click(within(sheet).getByRole("button", { name: "Protein +5" }));
    expect(within(sheet).getByText("Die Makros ergeben 2.250 kcal.")).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(put).toEqual([{ ...BUDGET, protein: 155 }]);
    });
  });

  it("shows micronutrients in percent of the reference values", async () => {
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("tab", { name: "Mikros" }));
    expect(await screen.findByText("200 / 1.000 mg · 20 %")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Calcium" })).toHaveAttribute("aria-valuenow", "200");
    expect(screen.getByText("0 / max. 6 g")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Vitamine" })).toBeInTheDocument();
  });

  it("navigates between days", async () => {
    const { user } = renderApp("/nutrition");
    await screen.findByTestId("kcal-eaten");
    expect(screen.getByRole("button", { name: "Heute" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Vorheriger Tag" }));
    await waitFor(() => {
      expect(requestedDays).toContain(YESTERDAY);
    });
    expect(await screen.findByRole("button", { name: "Vortag kopieren" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Heute" }));
    expect(await screen.findByRole("button", { name: "Gestern kopieren" })).toBeInTheDocument();
  });

  it("opens a day from the URL", async () => {
    renderApp(`/nutrition?day=${YESTERDAY}`);
    await screen.findByTestId("kcal-eaten");
    expect(requestedDays).toEqual([YESTERDAY]);
  });

  it("opens the scanner with ?scan=1 and falls back to typing the number without camera", async () => {
    server.use(http.get("/api/foods/barcode/:code", () => HttpResponse.json(SKYR)));
    const { user } = renderApp("/nutrition?scan=1");
    const sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByRole("tab", { name: "Scannen" })).toHaveAttribute("aria-selected", "true");
    expect(await within(sheet).findByText(/Keine Kamera verfügbar/)).toBeInTheDocument();
    const input = within(sheet).getByLabelText("Barcode (EAN)");

    await user.type(input, "123");
    await user.click(within(sheet).getByRole("button", { name: "Suchen" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent("Ein Barcode hat 8 bis 14 Ziffern.");

    await user.clear(input);
    await user.type(input, "4000 0000 00013");
    await user.click(within(sheet).getByRole("button", { name: "Suchen" }));
    expect(await within(sheet).findByText("Skyr natur")).toBeInTheDocument();
    expect(within(sheet).getByRole("button", { name: "Hinzufügen" })).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Zurück" }));
    expect(await within(sheet).findByLabelText("Barcode (EAN)")).toBeInTheDocument();
  });

  it("scans with the camera and opens the amount for the meal of the pressed plus", async () => {
    const stop = vi.fn();
    const detect = vi.fn().mockResolvedValue([{ rawValue: "https://example.org" }, { rawValue: SKYR.barcode }]);
    vi.stubGlobal(
      "BarcodeDetector",
      class {
        detect = detect;
      },
    );
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) },
    });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    const lookedUp: string[] = [];
    server.use(
      http.get("/api/foods/barcode/:code", ({ params }) => {
        lookedUp.push(String(params.code));
        return HttpResponse.json(SKYR);
      }),
    );
    try {
      const { user } = renderApp("/nutrition");
      await user.click(await screen.findByRole("button", { name: "Zu Mittagessen hinzufügen" }));
      const sheet = await screen.findByRole("dialog");
      await user.click(within(sheet).getByRole("tab", { name: "Scannen" }));
      expect(await within(sheet).findByText("Skyr natur")).toBeInTheDocument();
      expect(lookedUp).toEqual([SKYR.barcode]);
      expect(within(sheet).getByRole("tab", { name: "Mittagessen" })).toHaveAttribute("aria-selected", "true");
      expect(stop).toHaveBeenCalled(); // the camera is released once the scanner is gone
    } finally {
      vi.unstubAllGlobals();
      Reflect.deleteProperty(navigator, "mediaDevices");
      vi.restoreAllMocks();
    }
  });

  it("hands an unknown product with its amount over to the coach", async () => {
    server.use(
      http.get("/api/foods/barcode/:code", () =>
        HttpResponse.json(
          { title: "Not found", status: 404, code: "not_found", detail: "Kein Lebensmittel." },
          { status: 404 },
        ),
      ),
    );
    const { user, router } = renderApp("/nutrition");
    const turns = coachTurns();
    await user.click(await screen.findByRole("button", { name: "Zu Abendessen hinzufügen" }));
    const sheet = await screen.findByRole("dialog");
    await user.click(within(sheet).getByRole("tab", { name: "Scannen" }));
    await user.type(await within(sheet).findByLabelText("Barcode (EAN)"), "4000000999990");
    await user.click(within(sheet).getByRole("button", { name: "Suchen" }));
    expect(await within(sheet).findByText("Produkt unbekannt")).toBeInTheDocument();
    expect(within(sheet).getByText(/Barcode 4000000999990 ist weder/)).toBeInTheDocument();
    await user.click(within(sheet).getByRole("tab", { name: "1 Packung" }));
    await user.click(within(sheet).getByRole("button", { name: "Vom Trainer suchen lassen" }));
    expect(await screen.findByRole("dialog", { name: "Trainer" })).toBeInTheDocument();
    await waitFor(() => {
      expect(turns).toHaveLength(1);
    });
    expect(turns[0]).toEqual({
      clientMessageId: expect.any(String) as string,
      text:
        "Trag 1 Packung des Produkts mit dem Barcode 4000000999990 heute bei „Abendessen“ ein. Es ist nicht in " +
        "der Datenbank – such es im Internet und leg es mit dem Barcode an.",
    });
    expect(router.state.location.pathname).toBe("/nutrition"); // the window opens above the diary
  });
});

describe("unknown product with photo", () => {
  it("shrinks the photo and hands it over to the coach with the message", async () => {
    server.use(
      http.get("/api/foods/barcode/:code", () =>
        HttpResponse.json({ title: "Not found", status: 404, code: "not_found" }, { status: 404 }),
      ),
    );
    const { user, router } = renderApp("/nutrition?scan=1");
    const turns = coachTurns();
    const sheet = await screen.findByRole("dialog");
    await user.type(await within(sheet).findByLabelText("Barcode (EAN)"), "4000000999990");
    await user.click(within(sheet).getByRole("button", { name: "Suchen" }));
    await within(sheet).findByText("Produkt unbekannt");

    await user.upload(
      within(sheet).getByLabelText("Foto hinzufügen"),
      new File(["x"], "p.jpg", { type: "image/jpeg" }),
    );
    expect(await within(sheet).findByRole("img", { name: "Foto des Produkts" })).toHaveAttribute("src", PHOTO);
    await user.click(within(sheet).getByRole("button", { name: "Vom Trainer suchen lassen" }));
    await waitFor(() => {
      expect(turns).toHaveLength(1);
    });
    const [turn] = turns as [{ text: string; image?: string }];
    expect(turn.image).toBe(PHOTO);
    expect(turn.text).toMatch(/^Trag 100 g des Produkts mit dem Barcode 4000000999990 /);
    expect(turn.text).toMatch(/Auf dem Foto siehst du das Produkt\.$/);
    expect(router.state.location.pathname).toBe("/nutrition");
  });
});

const CAKE: PhotoEstimate = {
  name: "Stück Torte",
  components: [
    {
      name: "Biskuitboden",
      amountG: 60,
      nutrients: { kcal: 180, protein: 6, fat: 3, carbs: 30 },
      confidence: "medium",
    },
    {
      name: "Frischkäsecreme",
      amountG: 50,
      nutrients: { kcal: 150, protein: 3, fat: 13, carbs: 5 },
      confidence: "low",
    },
  ],
  totals: { kcal: 330, protein: 9, fat: 16, carbs: 35 },
  note: "Die Creme ist schwer zu erkennen.",
  model: "fake:regeln",
};

/** Opens the add sheet, switches to "Foto" and takes a photo with the camera. */
async function photoSheet(user: ReturnType<typeof renderApp>["user"]) {
  await user.click(await screen.findByRole("button", { name: "Zu Snacks hinzufügen" }));
  const sheet = await screen.findByRole("dialog");
  await user.click(within(sheet).getByRole("tab", { name: "Foto" }));
  await user.upload(within(sheet).getByLabelText("Kamera"), new File(["x"], "torte.jpg", { type: "image/jpeg" }));
  return sheet;
}

describe("photo estimate", () => {
  it("estimates a photo, lets the user adjust grams, swap and remove, then logs one entry", async () => {
    const estimated = capture("post", "/api/nutrition/photo/estimate", CAKE);
    const saved = capture("post", "/api/nutrition/entries/composite", ENTRY, 201);
    const { user } = renderApp("/nutrition");
    const sheet = await photoSheet(user);

    expect(await within(sheet).findByRole("img", { name: "Foto des Essens" })).toHaveAttribute("src", PHOTO);
    expect(estimated).toEqual([{ image: PHOTO }]);
    expect(within(sheet).getByLabelText("Name des Gerichts")).toHaveValue("Stück Torte");
    expect(within(sheet).getByTestId("photo-kcal")).toHaveTextContent("330 kcal");
    expect(within(sheet).getByText("Menge unsicher – bitte prüfen")).toBeInTheDocument();
    expect(within(sheet).getByText("Die Creme ist schwer zu erkennen.")).toBeInTheDocument();

    // more sponge: the totals follow live (180 kcal for 60 g -> 195 kcal for 65 g)
    await user.click(within(sheet).getByRole("button", { name: "Menge – Biskuitboden +5" }));
    expect(within(sheet).getByTestId("photo-kcal")).toHaveTextContent("345 kcal");

    // swap the cream for a stored food: the grams stay (50 g Skyr = 32,5 kcal)
    await user.click(within(sheet).getByRole("button", { name: "Frischkäsecreme austauschen" }));
    await user.type(within(sheet).getByRole("searchbox"), "skyr");
    await user.click(await within(sheet).findByRole("button", { name: /Skyr natur/ }));
    expect(within(sheet).getByTestId("photo-kcal")).toHaveTextContent("228 kcal");
    expect(within(sheet).getByText(/aus der Datenbank/)).toBeInTheDocument();

    await user.click(within(sheet).getByRole("tab", { name: "Abendessen" }));
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(saved).toEqual([
        {
          name: "Stück Torte",
          meal: "dinner",
          day: TODAY,
          ingredients: [
            { name: "Biskuitboden", amountG: 65, nutrients: { kcal: 195, protein: 6.5, fat: 3.25, carbs: 32.5 } },
            { foodId: SKYR.id, amountG: 50 },
          ],
        },
      ]);
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("adds a free-text ingredient, removes one and estimates again with a hint", async () => {
    capture("post", "/api/nutrition/photo/estimate", CAKE);
    const described = capture("post", "/api/nutrition/photo/component", {
      name: "Olivenöl",
      amountG: 10,
      nutrients: { kcal: 90, protein: 0, fat: 10, carbs: 0 },
      confidence: "medium",
    });
    const refined = capture("post", "/api/nutrition/photo/refine", {
      ...CAKE,
      name: "Buttercremetorte",
      components: [{ ...CAKE.components[0], name: "Buttercreme", nutrients: { kcal: 300 } }],
      note: null,
    });
    const { user } = renderApp("/nutrition");
    const sheet = await photoSheet(user);
    await within(sheet).findByTestId("photo-kcal");

    await user.click(within(sheet).getByRole("button", { name: "Zutat" }));
    await user.type(within(sheet).getByLabelText("Zutat frei beschreiben (wird geschätzt)"), "1 EL Olivenöl{Enter}");
    expect(await within(sheet).findByText("Olivenöl")).toBeInTheDocument();
    expect(described).toEqual([{ text: "1 EL Olivenöl" }]);
    expect(within(sheet).getByTestId("photo-kcal")).toHaveTextContent("420 kcal");

    await user.click(within(sheet).getByRole("button", { name: "Biskuitboden entfernen" }));
    expect(within(sheet).getByTestId("photo-kcal")).toHaveTextContent("240 kcal");

    await user.type(within(sheet).getByLabelText("Hinweis für die KI"), "Die Creme ist Buttercreme");
    await user.click(within(sheet).getByRole("button", { name: "Neu schätzen" }));
    expect(await within(sheet).findByText("Buttercreme")).toBeInTheDocument();
    expect(refined).toEqual([
      {
        name: "Stück Torte",
        image: PHOTO,
        hint: "Die Creme ist Buttercreme",
        components: [
          {
            name: "Frischkäsecreme",
            brand: null,
            amountG: 50,
            nutrients: { kcal: 150, protein: 3, fat: 13, carbs: 5 },
            foodId: null,
          },
          {
            name: "Olivenöl",
            brand: null,
            amountG: 10,
            nutrients: { kcal: 90, protein: 0, fat: 10, carbs: 0 },
            foodId: null,
          },
        ],
      },
    ]);
    expect(within(sheet).getByLabelText("Name des Gerichts")).toHaveValue("Buttercremetorte");
    expect(within(sheet).getByTestId("photo-kcal")).toHaveTextContent("300 kcal");
  });

  it("explains when no image-capable model is set up", async () => {
    capture(
      "post",
      "/api/nutrition/photo/estimate",
      { title: "LLM unavailable", status: 503, code: "llm_unavailable", detail: "binary missing" },
      503,
    );
    const { user } = renderApp("/nutrition");
    const sheet = await photoSheet(user);
    expect(await within(sheet).findByRole("alert")).toHaveTextContent(/Kein KI-Modell mit Bilderkennung/);
  });
});

describe("format helpers", () => {
  it("moves days across month ends", () => {
    expect(shiftDay("2026-10-31", 1)).toBe("2026-11-01");
    expect(shiftDay("2026-03-01", -1)).toBe("2026-02-28");
    expect(parseDay("2026-02-30")).toBeNull();
  });

  it.each([
    ["4000000000013", "4000000000013"],
    ["4000 0000 0001 3", "4000000000013"],
    ["1234567", null],
    ["abc12345678", null],
  ])("parses barcode %s", (text, expected) => {
    expect(parseBarcode(text)).toBe(expected);
  });

  it("describes amounts as entered", () => {
    expect(entryAmount(ENTRY, "de")).toBe("200 g");
    expect(entryAmount({ ...ENTRY, servings: 2, servingLabel: "1 Becher", amountG: 300 }, "de")).toBe(
      "2 × 1 Becher (300 g)",
    );
  });

  it("picks the meal by the hour", () => {
    expect([3, 7, 12, 16, 19, 23].map(mealForHour)).toEqual([
      "snack",
      "breakfast",
      "lunch",
      "snack",
      "dinner",
      "snack",
    ]);
  });
});

const OATS: SavedMeal = {
  id: "01a0c450-6c00-7000-8000-00000000m001",
  name: "Night Oats",
  items: [
    { foodId: SKYR.id, foodName: "Skyr natur", amountG: 150, nutrients: { kcal: 97.5, protein: 16.5 } },
    { foodId: "food-oats", foodName: "Haferflocken", amountG: 50, nutrients: { kcal: 185, protein: 6.5 } },
  ],
  totalG: 200,
  nutrients: { kcal: 282.5, protein: 23, fat: 4, carbs: 30 },
  createdAt: `${TODAY}T07:00:00Z`,
};

const MEAL_ENTRY: DiaryEntry = {
  ...ENTRY,
  id: "01a0c450-6c00-7000-8000-00000000e002",
  foodId: null,
  foodName: "Night Oats",
  foodBrand: null,
  amountG: 300,
  servings: 1.5,
  servingLabel: "Portion",
  savedMealId: OATS.id,
  nutrients: { kcal: 423.75, protein: 34.5 },
  ingredients: OATS.items.map((item) => ({
    ...item,
    amountG: item.amountG * 1.5,
    nutrients: Object.fromEntries(Object.entries(item.nutrients).map(([code, value]) => [code, value * 1.5])),
  })),
};

describe("saved meals", () => {
  it("logs a saved meal in portions from the meals tab", async () => {
    server.use(http.get("/api/nutrition/meals", () => HttpResponse.json([OATS])));
    const logged = capture("post", "/api/nutrition/meals/:id/log", MEAL_ENTRY, 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Zu Frühstück hinzufügen" }));
    const sheet = await screen.findByRole("dialog", { name: "Zu Frühstück hinzufügen" });
    await user.click(within(sheet).getByRole("tab", { name: "Mahlzeiten" }));
    await user.click(await within(sheet).findByText("Night Oats"));
    expect(within(sheet).getByText("1 Portion = ganzes Rezept (200 g)")).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Portionen +0,25" }));
    await user.click(within(sheet).getByRole("button", { name: "Portionen +0,25" }));
    expect(within(sheet).getByTestId("meal-preview")).toHaveTextContent("424 kcal");
    await user.click(screen.getByRole("button", { name: "Hinzufügen" }));
    await waitFor(() => {
      expect(logged).toEqual([{ portions: 1.5, day: TODAY, meal: "breakfast" }]);
    });
  });

  it("creates a new meal with ingredients", async () => {
    server.use(http.get("/api/nutrition/meals", () => HttpResponse.json([])));
    const created = capture("post", "/api/nutrition/meals", OATS, 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Zu Frühstück hinzufügen" }));
    const sheet = await screen.findByRole("dialog", { name: "Zu Frühstück hinzufügen" });
    await user.click(within(sheet).getByRole("tab", { name: "Mahlzeiten" }));
    await user.click(await within(sheet).findByRole("button", { name: "Neue Mahlzeit" }));
    const editor = await screen.findByRole("dialog", { name: "Neue Mahlzeit" });
    await user.type(within(editor).getByLabelText("Name"), "Skyr-Bowl");
    await user.click(await within(editor).findByText("Skyr natur"));
    await user.click(within(editor).getByRole("button", { name: "Menge – Skyr natur +10" }));
    await user.click(within(editor).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(created).toEqual([{ name: "Skyr-Bowl", items: [{ foodId: SKYR.id, amountG: 210 }] }]);
    });
  });

  it("shows the ingredients of a logged meal and splits it after confirming", async () => {
    let exploded = false;
    server.use(
      http.get("/api/nutrition/days/:day", ({ params }) =>
        HttpResponse.json(summaryOf(String(params.day), String(params.day) === TODAY ? [MEAL_ENTRY] : [])),
      ),
      http.post("/api/nutrition/entries/:id/explode", () => {
        exploded = true;
        return HttpResponse.json([]);
      }),
    );
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Details zu Night Oats" }));
    const ingredients = await screen.findByRole("region", { name: "Zutaten" });
    expect(ingredients).toHaveTextContent("1,5 Portion(en)");
    expect(ingredients).toHaveTextContent("Haferflocken75 g · 278 kcal");
    await user.click(screen.getByRole("button", { name: "Night Oats in Zutaten zerlegen" }));
    await user.click(await screen.findByRole("button", { name: "Zerlegen" }));
    await waitFor(() => {
      expect(exploded).toBe(true);
    });
  });

  it("saves a day's meal as a saved meal", async () => {
    const saved = capture("post", "/api/nutrition/meals/from-day", OATS, 201);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Frühstück als Mahlzeit speichern" }));
    const sheet = await screen.findByRole("dialog", { name: "Als Mahlzeit speichern" });
    await user.type(within(sheet).getByLabelText("Name"), "Mein Frühstück");
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(saved).toEqual([{ day: TODAY, meal: "breakfast", name: "Mein Frühstück" }]);
    });
  });
});

const CAKE_ENTRY: DiaryEntry = {
  ...ENTRY,
  id: "01a0c450-6c00-7000-8000-00000000e003",
  meal: "snack",
  foodId: null,
  foodName: "Stück Torte",
  foodBrand: null,
  amountG: 100,
  estimated: true,
  nutrients: { kcal: 400, protein: 6, fat: 23, carbs: 43 },
  ingredients: [
    { foodId: "food-sponge", foodName: "Biskuit", amountG: 60, nutrients: { kcal: 180, protein: 5 }, estimated: false },
    { foodId: null, foodName: "Buttercreme", amountG: 40, nutrients: { kcal: 220, protein: 1 }, estimated: true },
  ],
};

describe("estimated entries", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/nutrition/days/:day", ({ params }) =>
        HttpResponse.json(summaryOf(String(params.day), String(params.day) === TODAY ? [CAKE_ENTRY] : [])),
      ),
    );
  });

  it("marks estimated entries and ingredients quietly", async () => {
    const { user } = renderApp("/nutrition");
    const row = await screen.findByRole("button", { name: "Details zu Stück Torte" });
    expect(row).toHaveTextContent("100 g · geschätzt");
    await user.click(row);
    expect(await screen.findByText("Menge und Nährwerte sind geschätzt, z. B. aus einem Foto.")).toBeInTheDocument();
    const ingredients = screen.getByRole("region", { name: "Zutaten" });
    expect(ingredients).not.toHaveTextContent("Portion");
    expect(ingredients).toHaveTextContent("Buttercreme · geschätzt40 g · 220 kcal");
    expect(ingredients).toHaveTextContent("Biskuit60 g · 180 kcal");
  });

  it("changes the grams of one ingredient", async () => {
    const patched = capture("patch", "/api/nutrition/entries/:id", CAKE_ENTRY);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Details zu Stück Torte" }));
    await user.click(await screen.findByRole("button", { name: "Stück Torte bearbeiten" }));
    const sheet = await screen.findByRole("dialog", { name: "Eintrag bearbeiten" });
    await user.click(within(sheet).getByRole("button", { name: "Buttercreme (geschätzt) +5" }));
    await user.click(within(sheet).getByRole("button", { name: "Buttercreme (geschätzt) +5" }));
    expect(within(sheet).getByText(/455 kcal/)).toBeInTheDocument(); // 180 + 220 × 50 / 40
    expect(within(sheet).getByLabelText("Menge")).toHaveValue("110");
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(patched).toEqual([{ ingredientAmounts: [60, 50] }]);
    });
  });

  it("scales all ingredients with the total amount", async () => {
    const patched = capture("patch", "/api/nutrition/entries/:id", CAKE_ENTRY);
    const { user } = renderApp("/nutrition");
    await user.click(await screen.findByRole("button", { name: "Details zu Stück Torte" }));
    await user.click(await screen.findByRole("button", { name: "Stück Torte bearbeiten" }));
    const sheet = await screen.findByRole("dialog", { name: "Eintrag bearbeiten" });
    await user.click(within(sheet).getByRole("button", { name: "Menge −10" }));
    expect(within(sheet).getByLabelText("Biskuit")).toHaveValue("54");
    expect(within(sheet).getByLabelText("Buttercreme (geschätzt)")).toHaveValue("36");
    await user.click(within(sheet).getByRole("button", { name: "Speichern" }));
    await waitFor(() => {
      expect(patched).toEqual([{ amountG: 90 }]);
    });
  });
});
