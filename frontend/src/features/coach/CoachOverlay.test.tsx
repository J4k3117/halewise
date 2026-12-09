// SPDX-License-Identifier: AGPL-3.0-only

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";

import { closeCoach, openCoach } from "../../lib/chat";
import { renderApp } from "../../test/render";
import { server } from "../../test/server";

const SESSION = {
  id: "01a0c450-6c00-7000-8000-0000000000c1",
  title: "",
  createdAt: "2026-10-30T12:00:00Z",
  updatedAt: "2026-10-30T12:00:00Z",
};

const UNDO = { name: "body_delete_weight", arguments: { measurement_id: "m1" } };

/** Encodes stream parts as the backend does (one `data:` line per part, then `[DONE]`). */
function sse(...parts: readonly object[]): string {
  return [...parts.map((part) => JSON.stringify(part)), "[DONE]"].map((data) => `data: ${data}\n\n`).join("");
}

const WEIGHT_TURN = sse(
  { type: "start", messageId: "a1" },
  { type: "start-step" },
  { type: "data-status", transient: true, data: { phase: "thinking", label: "Denke nach …" } },
  {
    type: "data-action",
    id: "action-1",
    data: { tool: "body_add_weight", summary: "Gewicht 82,4 kg eingetragen", link: "/weight", undo: UNDO },
  },
  { type: "text-start", id: "text-1" },
  { type: "text-delta", id: "text-1", delta: "Erledigt: " },
  { type: "text-delta", id: "text-1", delta: "82,4 kg. Weiter so!" },
  { type: "text-end", id: "text-1" },
  { type: "finish-step" },
  { type: "finish" },
);

/** Mocks the coach API; returns what the client sent. */
function mockCoach(turn: string = WEIGHT_TURN) {
  const sent: { turns: unknown[]; undo: unknown[] } = { turns: [], undo: [] };
  server.use(
    http.get("/api/coach/reviews/latest", () => HttpResponse.json(null)),
    http.get("/api/coach/sessions", () => HttpResponse.json([SESSION])),
    http.post("/api/coach/sessions/today", () => HttpResponse.json(SESSION)),
    http.get("/api/coach/sessions/:sessionId/messages", () => HttpResponse.json([])),
    http.post("/api/coach/sessions", () => HttpResponse.json(SESSION, { status: 201 })),
    http.post("/api/coach/sessions/:sessionId/turns", async ({ request }) => {
      sent.turns.push(await request.json());
      return new HttpResponse(turn, {
        headers: { "Content-Type": "text/event-stream", "x-vercel-ai-ui-message-stream": "v1" },
      });
    }),
    http.post("/api/coach/actions/undo", async ({ request }) => {
      sent.undo.push(await request.json());
      return HttpResponse.json({ summary: "Gewichtseintrag gelöscht", data: {}, link: "/weight" });
    }),
  );
  return sent;
}

/** Opens the coach window on the settings page (a page without data of its own) and returns it. */
async function openWindow() {
  const result = renderApp("/settings");
  await result.user.click(await screen.findByRole("button", { name: "Trainer öffnen" }));
  const dialog = await screen.findByRole("dialog", { name: "Trainer" });
  await within(dialog).findByLabelText("Nachricht an deinen Trainer"); // today's chat is loaded
  return { ...result, dialog };
}

/** The coach store is module-wide: close a window a test left open. */
afterEach(() => {
  act(() => {
    closeCoach();
  });
});

describe("coach window", () => {
  it("sends a message and shows the streamed answer with an action card", async () => {
    const sent = mockCoach();
    const { user, dialog } = await openWindow();
    await user.type(within(dialog).getByLabelText("Nachricht an deinen Trainer"), "82,4 kg");
    await user.click(within(dialog).getByRole("button", { name: "Senden" }));

    expect(await within(dialog).findByText("Erledigt: 82,4 kg. Weiter so!")).toBeInTheDocument();
    const card = within(dialog).getByRole("group", { name: "Gewicht 82,4 kg eingetragen" });
    expect(within(card).getByRole("link", { name: "Öffnen" })).toHaveAttribute("href", "/weight");
    expect(within(dialog).getByText("82,4 kg", { selector: "p" })).toBeInTheDocument();
    expect(sent.turns).toEqual([{ clientMessageId: expect.any(String) as string, text: "82,4 kg" }]);
  });

  it("undoes an action card through the undo endpoint", async () => {
    const sent = mockCoach();
    const { user, dialog } = await openWindow();
    await user.type(within(dialog).getByLabelText("Nachricht an deinen Trainer"), "82,4 kg{Enter}");
    const card = await within(dialog).findByRole("group", { name: "Gewicht 82,4 kg eingetragen" });
    await user.click(within(card).getByRole("button", { name: "Rückgängig" }));

    expect(await within(card).findByText("Rückgängig gemacht")).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Rückgängig" })).not.toBeInTheDocument();
    expect(sent.undo).toEqual([{ call: UNDO, messageId: "a1", actionId: "action-1" }]);
  });

  it("shows a pause notice with the time when the usage limit is reached", async () => {
    mockCoach(
      sse(
        { type: "start", messageId: "a2" },
        {
          type: "data-notice",
          transient: true,
          data: { kind: "warning", text: "Der Trainer pausiert bis 15:00.", retryAfterS: 3600 },
        },
        { type: "finish" },
      ),
    );
    const { user, dialog } = await openWindow();
    await user.type(within(dialog).getByLabelText("Nachricht an deinen Trainer"), "Hallo{Enter}");
    expect(await within(dialog).findByText(/Der Trainer pausiert bis \d{2}:\d{2} Uhr/)).toBeInTheDocument();
  });

  it("closes with X and stays on the page", async () => {
    mockCoach();
    const { user, dialog, router } = await openWindow();
    await user.click(within(dialog).getAllByRole("button", { name: "Schließen" })[0]!);
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(router.state.location.pathname).toBe("/settings");
  });
});

describe("hand-over", () => {
  it("opens the window with a message from another page (openCoach) and sends it once", async () => {
    const sent = mockCoach();
    renderApp("/settings");
    await screen.findByRole("button", { name: "Trainer öffnen" });
    act(() => {
      openCoach({ message: "82,4 kg" });
    });
    const dialog = await screen.findByRole("dialog", { name: "Trainer" });
    expect(await within(dialog).findByText("Erledigt: 82,4 kg. Weiter so!")).toBeInTheDocument();
    expect(sent.turns).toHaveLength(1);
  });

  it("turns an old /trainer link with a photo into the window on the start page", async () => {
    const sent = mockCoach();
    server.use(http.get("/api/insights/dashboard", () => HttpResponse.json({ regions: [], groups: [] })));
    const photo = "data:image/jpeg;base64,/9j/QUJD";
    const { router } = renderApp("/");
    await act(() => router.navigate("/trainer", { state: { message: "Was ist das?", image: photo } }));

    const dialog = await screen.findByRole("dialog", { name: "Trainer" });
    expect(await within(dialog).findByText("Erledigt: 82,4 kg. Weiter so!")).toBeInTheDocument();
    expect(within(dialog).getByRole("img", { name: "Foto" })).toHaveAttribute("src", photo);
    expect(sent.turns).toEqual([expect.objectContaining({ text: "Was ist das?", image: photo })]);
    expect(router.state.location.pathname).toBe("/");
  });
});

describe("today's chat and history", () => {
  const OLD = {
    id: "01a0c450-6c00-7000-8000-0000000000c0",
    title: "Brustplan anpassen",
    createdAt: "2026-10-28T09:00:00Z",
    updatedAt: "2026-10-28T09:30:00Z",
  };
  const OLD_MESSAGES = [
    { id: "u1", role: "user", parts: [{ type: "text", text: "Mehr Brust bitte" }] },
    { id: "a1", role: "assistant", parts: [{ type: "text", text: "Ich habe zwei Sätze ergänzt." }] },
  ];

  it("opens today's chat with its messages and lists, opens and deletes earlier chats", async () => {
    const sent = mockCoach();
    const deleted: string[] = [];
    let sessions = [SESSION, OLD];
    server.use(
      http.get("/api/coach/sessions", () => HttpResponse.json(sessions)),
      http.get("/api/coach/sessions/:sessionId/messages", ({ params }) =>
        HttpResponse.json(
          params.sessionId === OLD.id
            ? OLD_MESSAGES
            : [{ id: "t1", role: "user", parts: [{ type: "text", text: "Heute schon 2 Eier" }] }],
        ),
      ),
      http.delete("/api/coach/sessions/:sessionId", ({ params }) => {
        deleted.push(String(params.sessionId));
        sessions = sessions.filter((session) => session.id !== params.sessionId);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, dialog } = await openWindow();
    expect(await within(dialog).findByText("Heute schon 2 Eier")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Verlauf" }));
    const list = await within(dialog).findByRole("region", { name: "Frühere Chats" });
    await user.click(await within(list).findByRole("button", { name: /Brustplan anpassen/ }));
    expect(await within(dialog).findByText("Ich habe zwei Sätze ergänzt.")).toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: /^Trainer · / })).toBeInTheDocument();

    // continuing an old chat sends into that chat
    await user.type(within(dialog).getByLabelText("Nachricht an deinen Trainer"), "Danke{Enter}");
    await waitFor(() => {
      expect(sent.turns).toHaveLength(1);
    });

    await user.click(within(dialog).getByRole("button", { name: "Verlauf" }));
    const again = await within(dialog).findByRole("region", { name: "Frühere Chats" });
    const oldRow = within(again).getByText("Brustplan anpassen").closest("li") as HTMLElement;
    await user.click(within(oldRow).getByRole("button", { name: /^Chat vom .* löschen$/ }));
    await user.click(await screen.findByRole("button", { name: "Löschen" }));
    await waitFor(() => {
      expect(deleted).toEqual([OLD.id]);
    });
    await waitFor(() => {
      expect(within(again).queryByText("Brustplan anpassen")).not.toBeInTheDocument();
    });
  });
});

describe("coach button", () => {
  it("hides the button while scrolling down and shows it again when scrolling up", async () => {
    mockCoach();
    const { container } = renderApp("/settings");
    await screen.findByRole("button", { name: "Trainer öffnen" });
    const scroller = await waitFor(() => {
      const element = container.querySelector<HTMLElement>("[data-page-scroll]");
      if (element === null) {
        throw new Error("page not rendered yet");
      }
      return element;
    });
    expect(scroller.className).toContain("pb-[calc(5rem+env(safe-area-inset-bottom))]");

    scroller.scrollTop = 300;
    fireEvent.scroll(scroller);
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Trainer öffnen" })).not.toBeInTheDocument();
    });
    expect(document.querySelector('button[title="Trainer öffnen"]')).toHaveAttribute("data-hidden");

    scroller.scrollTop = 100;
    fireEvent.scroll(scroller);
    expect(await screen.findByRole("button", { name: "Trainer öffnen" })).not.toHaveAttribute("data-hidden");
  });
});

describe("weekly review", () => {
  const REVIEW_SESSION = {
    id: "01a0c450-6c00-7000-8000-0000000000r1",
    title: "Wochenrückblick KW 46",
    createdAt: "2026-11-15T18:00:00Z",
    updatedAt: "2026-11-15T18:00:00Z",
  };
  const REVIEW = {
    id: "01a0c450-6c00-7000-8000-0000000000f1",
    week: "2026-W46",
    weekStart: "2026-11-09",
    sessionId: REVIEW_SESSION.id,
    summary: "Starke Woche.",
    createdAt: "2026-11-15T18:00:00Z",
    readAt: null,
  };
  const REVIEW_TEXT = "Fazit: Starke Woche.";

  it("shows a dot until the review is opened and opens its session first", async () => {
    mockCoach();
    const read: string[] = [];
    let latest: typeof REVIEW | (Omit<typeof REVIEW, "readAt"> & { readAt: string }) = REVIEW;
    server.use(
      http.get("/api/coach/reviews/latest", () => HttpResponse.json(latest)),
      http.post("/api/coach/reviews/:reviewId/read", ({ params }) => {
        read.push(String(params.reviewId));
        latest = { ...REVIEW, readAt: "2026-11-16T07:00:00Z" };
        return HttpResponse.json(latest);
      }),
      http.get("/api/coach/sessions/:sessionId/messages", ({ params }) =>
        HttpResponse.json(
          params.sessionId === REVIEW_SESSION.id
            ? [{ id: "r1", role: "assistant", parts: [{ type: "text", text: REVIEW_TEXT }] }]
            : [],
        ),
      ),
    );
    const { user } = renderApp("/settings");
    const button = await screen.findByRole("button", { name: "Trainer öffnen – neuer Wochenrückblick" });
    expect(screen.getByTestId("coach-review-dot")).toBeInTheDocument();

    await user.click(button);
    const dialog = await screen.findByRole("dialog", { name: "Wochenrückblick KW 46" });
    expect(await within(dialog).findByText(REVIEW_TEXT)).toBeInTheDocument();
    await waitFor(() => {
      expect(read).toEqual([REVIEW.id]);
    });
    expect(screen.queryByTestId("coach-review-dot")).not.toBeInTheDocument();
  });

  it("writes a review on demand and saves the schedule", async () => {
    mockCoach();
    const saved: unknown[] = [];
    let created = false;
    server.use(
      http.get("/api/coach/reviews/latest", () => HttpResponse.json(created ? REVIEW : null)),
      http.post("/api/coach/reviews", () => {
        created = true;
        return HttpResponse.json(REVIEW, { status: 201 });
      }),
      http.post("/api/coach/reviews/:reviewId/read", () => HttpResponse.json({ ...REVIEW, readAt: REVIEW.createdAt })),
      http.get("/api/coach/review-settings", () => HttpResponse.json({ enabled: true, weekday: 6, time: "19:00" })),
      http.put("/api/coach/review-settings", async ({ request }) => {
        const body = await request.json();
        saved.push(body);
        return HttpResponse.json(body);
      }),
    );
    const { user, dialog } = await openWindow();
    await user.click(within(dialog).getByRole("button", { name: "Verlauf" }));
    const panel = await within(dialog).findByRole("region", { name: "Wochenrückblick" });
    await user.selectOptions(await within(panel).findByLabelText("Wochentag"), "Samstag");
    await waitFor(() => {
      expect(saved).toEqual([{ enabled: true, weekday: 5, time: "19:00" }]);
    });

    await user.click(within(panel).getByRole("button", { name: "Rückblick jetzt erstellen" }));
    expect(await screen.findByRole("heading", { name: "Wochenrückblick KW 46" })).toBeInTheDocument();
  });

  it("shows why a review could not be written", async () => {
    mockCoach();
    server.use(
      http.get("/api/coach/review-settings", () => HttpResponse.json({ enabled: true, weekday: 6, time: "19:00" })),
      http.post("/api/coach/reviews", () =>
        HttpResponse.json(
          {
            type: "about:blank",
            title: "Conflict",
            status: 409,
            code: "conflict",
            detail: "Für KW 46 gibt es schon einen Rückblick.",
          },
          { status: 409, headers: { "Content-Type": "application/problem+json" } },
        ),
      ),
    );
    const { user, dialog } = await openWindow();
    await user.click(within(dialog).getByRole("button", { name: "Verlauf" }));
    const panel = await within(dialog).findByRole("region", { name: "Wochenrückblick" });
    await user.click(within(panel).getByRole("button", { name: "Rückblick jetzt erstellen" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent("Für KW 46 gibt es schon einen Rückblick.");
  });
});
