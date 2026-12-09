// SPDX-License-Identifier: AGPL-3.0-only

import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";

import type { components as BodyComponents } from "../../lib/api/gen/body";
import type { components as CoachComponents } from "../../lib/api/gen/coach";
import type { components } from "../../lib/api/gen/insights";
import { closeCoach } from "../../lib/chat";
import { ALL_MODULES, TEST_TODAY, testCapabilities } from "../../test/handlers";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";

type Schemas = components["schemas"];

const BUDGET = { kcal: 2200, protein: 150, carbs: 250, fat: 70 };

function group(name: string, label: string, sets: number, status: string): Schemas["MuscleVolume"] {
  return { group: name, label, sets, status, region: name, regionLabel: label };
}

const WEEK: Schemas["WeekReview"] = {
  weekStart: "2026-10-26",
  weekEnd: "2026-11-01",
  isoWeek: 44,
  daysElapsed: 4,
  training: {
    workouts: 3,
    planned: 4,
    volume: [
      group("chest", "Brust", 22, "high"),
      group("quads", "Quadrizeps", 12, "ok"),
      group("calves", "Waden", 4, "low"),
      group("biceps", "Bizeps", 6, "low"),
    ],
    records: [],
    exercises: [],
  },
  nutrition: { daysLogged: 5, proteinGoalDays: 2, avgKcal: 2100, budget: BUDGET, days: [] },
  weight: { measurements: 3, rateKgWeek: -0.4 },
};

function dashboard(weightDays: readonly string[]): Schemas["Dashboard"] {
  return {
    today: TEST_TODAY,
    volume: [],
    workoutsWeek: 3,
    nutrition: [],
    kcalBudget: 2200,
    weight: weightDays.map((day, index) => ({ day, scaleKg: 82.6 - index * 0.1, trendKg: 82.6 - index * 0.1 })),
  };
}

type CoachReview = CoachComponents["schemas"]["CoachReview"];
type PhotoStatus = BodyComponents["schemas"]["PhotoStatus"];

const REVIEW: CoachReview = {
  id: "01a0c450-6c00-7000-8000-0000000000f1",
  week: "2026-W44",
  weekStart: "2026-10-26",
  sessionId: "01a0c450-6c00-7000-8000-0000000000s1",
  summary: "Starke Woche, nur Protein am Wochenende zu knapp.",
  createdAt: "2026-11-01T18:00:00Z",
  readAt: null,
};

const ASSESSMENT: Schemas["PhotoAssessment"] = {
  day: "2026-10-28",
  referenceDay: "2026-09-30",
  bodyFatFromPct: 16.5,
  bodyFatToPct: 19,
  direction: "better",
  recommendation: "continue_cut",
  reason: "Bauch flacher als vor vier Wochen.",
};

const NOT_DUE: PhotoStatus = { due: false, lastDay: "2026-10-26", daysSince: 3, intervalDays: 7 };

/**
 * Week and dashboard (weight) responses, the latest coach review and the photo status; the default handlers serve
 * `/api/insights/today`.
 */
function mockInsights({
  week = WEEK,
  weightDays = ["2026-10-27", "2026-10-28"],
  review = REVIEW,
  photos = NOT_DUE,
}: {
  week?: Schemas["WeekReview"];
  weightDays?: readonly string[];
  review?: CoachReview | null;
  photos?: PhotoStatus;
} = {}) {
  server.use(
    http.get("/api/insights/week", () => HttpResponse.json(week)),
    http.get("/api/insights/dashboard", () => HttpResponse.json(dashboard(weightDays))),
    http.get("/api/coach/reviews/latest", () => HttpResponse.json(review)),
    http.get("/api/body/photos/status", () => HttpResponse.json(photos)),
  );
}

afterEach(() => {
  closeCoach();
});

describe("home page", () => {
  it("shows the cards in the order today, weight trend, consistency, coach – without the long volume list", async () => {
    mockInsights({ review: { ...REVIEW, readAt: "2026-11-02T07:00:00Z" } });
    renderApp("/");
    await screen.findByRole("region", { name: "Konstanz der Woche" });
    await screen.findByRole("region", { name: "Trainer-Fazit" });
    const titles = screen.getAllByRole("region").map((section) => section.getAttribute("aria-labelledby"));
    expect(titles).toEqual(["home-today", "home-weight", "home-week", "home-coach"]);
    expect(screen.queryByRole("list", { name: /Sätze pro Muskelgruppe/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Nachricht an deinen Trainer")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trainer öffnen" })).toBeInTheDocument();
  });

  describe("today", () => {
    it("shows the next routine and what is left of kcal and protein", async () => {
      mockInsights();
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Heute dran" });
      expect(within(card).getByText("Oberkörper A")).toBeInTheDocument();
      expect(within(card).getByText("4er-Split")).toBeInTheDocument();
      expect(within(card).getByTestId("home-left-kcal")).toHaveTextContent("kcal übrig950 kcal");
      expect(within(card).getByTestId("home-left-protein")).toHaveTextContent("Protein übrig58 g");
    });

    it("starts the next routine and opens the workout", async () => {
      mockInsights();
      const started: unknown[] = [];
      server.use(
        http.post("/api/training/workouts", async ({ request }) => {
          started.push(await request.json());
          return HttpResponse.json({ id: "w-new", name: "Oberkörper A" }, { status: 201 });
        }),
      );
      const { user, router } = renderApp("/");
      await user.click(await screen.findByRole("button", { name: "Starten" }));
      await waitFor(() => {
        expect(router.state.location.pathname).toBe("/training/workout/w-new");
      });
      expect(started).toEqual([{ routineId: TEST_TODAY.nextRoutine?.id }]);
    });

    it("continues an open workout instead of starting a new one", async () => {
      mockInsights();
      server.use(
        http.get("/api/insights/today", () =>
          HttpResponse.json({ ...TEST_TODAY, openWorkout: { id: "w-open", name: "Beine", day: "2026-10-29" } }),
        ),
      );
      const { user, router } = renderApp("/");
      const card = await screen.findByRole("region", { name: "Heute dran" });
      expect(await within(card).findByText("Beine")).toBeInTheDocument();
      expect(within(card).queryByRole("button", { name: "Starten" })).not.toBeInTheDocument();
      await user.click(within(card).getByRole("button", { name: "Fortsetzen" }));
      expect(router.state.location.pathname).toBe("/training/workout/w-open");
    });

    it("shows what is over budget", async () => {
      mockInsights();
      server.use(
        http.get("/api/insights/today", () =>
          HttpResponse.json({ ...TEST_TODAY, kcal: { eaten: 2400, budget: 2200 } }),
        ),
      );
      renderApp("/");
      expect(await screen.findByTestId("home-left-kcal")).toHaveTextContent("200 kcal drüber");
    });

    it("hands a quick food entry to the coach", async () => {
      mockInsights();
      const turns: unknown[] = [];
      const session = { id: "s1", title: "", createdAt: "2026-10-29T12:00:00Z", updatedAt: "2026-10-29T12:00:00Z" };
      server.use(
        http.get("/api/coach/sessions", () => HttpResponse.json([session])),
        http.post("/api/coach/sessions/today", () => HttpResponse.json(session)),
        http.get("/api/coach/sessions/:sessionId/messages", () => HttpResponse.json([])),
        http.post("/api/coach/sessions/:sessionId/turns", async ({ request }) => {
          turns.push(await request.json());
          return new HttpResponse(
            'data: {"type":"start","messageId":"a1"}\n\ndata: {"type":"finish"}\n\ndata: [DONE]\n\n',
            {
              headers: { "Content-Type": "text/event-stream", "x-vercel-ai-ui-message-stream": "v1" },
            },
          );
        }),
      );
      const { user } = renderApp("/");
      const input = await screen.findByRole("textbox", { name: "Schnell-Eintrag Essen" });
      await user.type(input, "200 g Skyr{Enter}");
      expect(await screen.findByRole("dialog", { name: "Trainer" })).toBeInTheDocument();
      await waitFor(() => {
        expect(turns).toEqual([expect.objectContaining({ text: "Gegessen: 200 g Skyr" })]);
      });
      expect(input).toHaveValue("");
      expect(screen.getByRole("link", { name: "Barcode scannen" })).toHaveAttribute("href", "/nutrition?scan=1");
    });
  });

  describe("weight trend", () => {
    it("shows the trend weight, the rate with its direction and the sparkline", async () => {
      mockInsights();
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Gewichtstrend" });
      expect(within(card).getByTestId("home-trend-kg")).toHaveTextContent("82,3 kg");
      expect(within(card).getByTestId("home-trend-rate")).toHaveTextContent("-0,4 kg/Woche");
      expect(within(card).getByRole("img", { name: "fallend" })).toBeInTheDocument();
      expect(within(card).getByRole("img", { name: "Trendgewicht der letzten 30 Tage" })).toBeInTheDocument();
      expect(await within(card).findByText("Heute noch nicht gewogen")).toBeInTheDocument();
    });

    it("has no hint once weighed today", async () => {
      mockInsights({ weightDays: ["2026-10-28", TEST_TODAY.day] });
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Gewichtstrend" });
      await waitFor(() => {
        expect(within(card).queryByTestId("sparkline-empty")).not.toBeInTheDocument();
      });
      expect(within(card).queryByText("Heute noch nicht gewogen")).not.toBeInTheDocument();
    });
  });

  describe("consistency of the week", () => {
    it("shows workouts done/planned, logged days, protein days and only groups off target", async () => {
      mockInsights();
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Konstanz der Woche" });
      expect(within(card).getByTestId("home-week-workouts")).toHaveTextContent("Trainings3/4");
      expect(within(card).getByTestId("home-week-logged")).toHaveTextContent("Essen erfasst5/7");
      expect(within(card).getByTestId("home-week-protein")).toHaveTextContent("Protein-Ziel2/7");
      const low = within(card).getByRole("list", { name: "Unter dem Ziel" });
      expect(
        within(low)
          .getAllByRole("listitem")
          .map((item) => item.textContent),
      ).toEqual(["Waden", "Bizeps"]);
      const high = within(card).getByRole("list", { name: "Über dem Ziel" });
      expect(
        within(high)
          .getAllByRole("listitem")
          .map((item) => item.textContent),
      ).toEqual(["Brust"]);
      expect(within(card).queryByText("Quadrizeps")).not.toBeInTheDocument();
    });

    it("says so when every group is on target", async () => {
      const training = WEEK.training;
      if (training === null || training === undefined) {
        throw new Error("fixture needs training");
      }
      mockInsights({ week: { ...WEEK, training: { ...training, volume: [group("quads", "Quadrizeps", 12, "ok")] } } });
      renderApp("/");
      expect(await screen.findByText("Alle Muskelgruppen im Ziel.")).toBeInTheDocument();
    });
  });

  describe("coach summary", () => {
    it("shows the conclusion of an unread review and opens its session in the coach", async () => {
      mockInsights();
      const read: string[] = [];
      const session = { id: REVIEW.sessionId, title: "", createdAt: REVIEW.createdAt, updatedAt: REVIEW.createdAt };
      server.use(
        http.get("/api/coach/sessions", () => HttpResponse.json([session])),
        http.post("/api/coach/sessions/today", () => HttpResponse.json({ ...session, id: "today" })),
        http.get("/api/coach/sessions/:sessionId/messages", () => HttpResponse.json([])),
        http.post("/api/coach/reviews/:reviewId/read", ({ params }) => {
          read.push(String(params.reviewId));
          return HttpResponse.json({ ...REVIEW, readAt: "2026-11-02T07:00:00Z" });
        }),
      );
      const { user } = renderApp("/");
      const card = await screen.findByRole("region", { name: "Trainer-Fazit" });
      const review = await within(card).findByTestId("home-coach-review");
      expect(review).toHaveTextContent("Fazit KW 44");
      expect(review).toHaveTextContent("Neu");
      expect(review).toHaveTextContent(REVIEW.summary);

      await user.click(within(review).getByRole("button", { name: "Rückblick lesen" }));
      expect(await screen.findByRole("dialog", { name: "Wochenrückblick KW 44" })).toBeInTheDocument();
      await waitFor(() => {
        expect(read).toEqual([REVIEW.id]);
      });
      expect(await within(review).findByRole("button", { name: "Mit dem Trainer besprechen" })).toBeInTheDocument();
      expect(review).not.toHaveTextContent("Neu");
    });

    it("says so when there is no review yet", async () => {
      mockInsights({ review: null });
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Trainer-Fazit" });
      expect(await within(card).findByText("Noch kein Wochenrückblick vom Trainer.")).toBeInTheDocument();
    });

    it("shows the latest photo assessment with recommendation, body fat range and direction", async () => {
      mockInsights({ week: { ...WEEK, photoAssessment: ASSESSMENT } });
      renderApp("/");
      const assessment = await screen.findByTestId("home-coach-assessment");
      expect(assessment).toHaveTextContent("Foto-Einschätzung vom 28. Okt.");
      expect(assessment).toHaveTextContent("Diät weiterführen");
      expect(assessment).toHaveTextContent("ca. 16,5–19 % Körperfett · besser als vorher");
    });

    it("invites to the first progress photo instead of reminding", async () => {
      mockInsights({ photos: { due: true, lastDay: null, daysSince: null, intervalDays: 7 } });
      renderApp("/");
      const photo = await screen.findByTestId("home-coach-photo");
      expect(photo).toHaveTextContent("Mach dein erstes Fortschrittsfoto");
      expect(photo).not.toHaveTextContent("fällig");
      expect(within(photo).getByRole("link", { name: "Erstes Foto machen" })).toHaveAttribute("href", "/weight");
    });

    it("reminds when new progress photos are due and links to taking them", async () => {
      mockInsights({ photos: { due: true, lastDay: "2026-10-20", daysSince: 9, intervalDays: 7 } });
      const { user, router } = renderApp("/");
      const photo = await screen.findByTestId("home-coach-photo");
      expect(photo).toHaveTextContent("Fortschrittsfoto fällig – das letzte ist 9 Tage alt.");
      await user.click(within(photo).getByRole("link", { name: "Foto aufnehmen" }));
      expect(router.state.location.pathname).toBe("/weight");
    });

    it("tells when the next photo is due", async () => {
      mockInsights();
      renderApp("/");
      expect(await screen.findByTestId("home-coach-photo")).toHaveTextContent("Nächstes Fortschrittsfoto in 4 Tagen.");
    });

    it("leaves out the review without the coach module", async () => {
      mockInsights({ week: { ...WEEK, photoAssessment: ASSESSMENT } });
      server.use(
        http.get("/api/system/capabilities", () =>
          HttpResponse.json(testCapabilities(ALL_MODULES.filter((name) => name !== "coach"))),
        ),
      );
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Trainer-Fazit" });
      expect(await within(card).findByTestId("home-coach-photo")).toBeInTheDocument();
      expect(within(card).getByTestId("home-coach-assessment")).toBeInTheDocument();
      expect(within(card).queryByTestId("home-coach-review")).not.toBeInTheDocument();
    });

    it("leaves out the photo parts without the body module", async () => {
      mockInsights({ week: { ...WEEK, photoAssessment: ASSESSMENT } });
      server.use(
        http.get("/api/system/capabilities", () =>
          HttpResponse.json(testCapabilities(ALL_MODULES.filter((name) => name !== "body"))),
        ),
      );
      renderApp("/");
      const card = await screen.findByRole("region", { name: "Trainer-Fazit" });
      expect(await within(card).findByTestId("home-coach-review")).toBeInTheDocument();
      expect(within(card).queryByTestId("home-coach-photo")).not.toBeInTheDocument();
      expect(within(card).queryByTestId("home-coach-assessment")).not.toBeInTheDocument();
    });
  });

  it("hides the cards and parts of switched-off modules", async () => {
    mockInsights({ week: { ...WEEK, nutrition: null, weight: null } });
    server.use(
      http.get("/api/system/capabilities", () =>
        HttpResponse.json(
          testCapabilities(ALL_MODULES.filter((name) => !["nutrition", "body", "coach"].includes(name))),
        ),
      ),
    );
    renderApp("/");
    const today = await screen.findByRole("region", { name: "Heute dran" });
    expect(await within(today).findByRole("button", { name: "Starten" })).toBeInTheDocument();
    expect(within(today).queryByTestId("home-left-kcal")).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Schnell-Eintrag Essen" })).not.toBeInTheDocument();
    const week = await screen.findByRole("region", { name: "Konstanz der Woche" });
    expect(within(week).queryByTestId("home-week-logged")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Gewichtstrend" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Trainer-Fazit" })).not.toBeInTheDocument();
  });
});
