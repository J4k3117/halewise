// SPDX-License-Identifier: AGPL-3.0-only

import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/render";
import { server } from "../../test/server";
import { Chat } from "./Chat";
import { formatDuration, MAX_RECORDING_MS } from "./useVoiceRecorder";

/** MediaRecorder stand-in: records one chunk "opus" and emits it on stop. */
class FakeRecorder extends EventTarget {
  static instances: FakeRecorder[] = [];
  static supported: readonly string[] = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  static isTypeSupported(type: string): boolean {
    return FakeRecorder.supported.includes(type);
  }

  state: RecordingState = "inactive";
  readonly stream: MediaStream;
  readonly mimeType: string;

  constructor(stream: MediaStream, options?: MediaRecorderOptions) {
    super();
    this.stream = stream;
    this.mimeType = options?.mimeType ?? "";
    FakeRecorder.instances.push(this);
  }

  start(): void {
    this.state = "recording";
  }

  stop(): void {
    this.state = "inactive";
    const event = new Event("dataavailable");
    Object.assign(event, { data: new Blob(["opus"], { type: this.mimeType }) });
    this.dispatchEvent(event);
    this.dispatchEvent(new Event("stop"));
  }
}

const track = { stop: vi.fn() };
const getUserMedia = vi.fn<(constraints: MediaStreamConstraints) => Promise<MediaStream>>();

/** Mocks the voice endpoints; returns the bodies sent to `/api/coach/transcribe` and to the turns. */
function mockVoice({ available = true, text = "Ich wiege heute 82,4 kg." } = {}) {
  const sent: { transcribe: { audio: string; language: string }[]; turns: unknown[] } = { transcribe: [], turns: [] };
  server.use(
    http.get("/api/coach/voice", () =>
      HttpResponse.json(available ? { available: true } : { available: false, detail: "nicht eingerichtet" }),
    ),
    http.post("/api/coach/transcribe", async ({ request }) => {
      sent.transcribe.push((await request.json()) as { audio: string; language: string });
      return HttpResponse.json({ text });
    }),
    http.post("/api/coach/sessions/:sessionId/turns", async ({ request }) => {
      sent.turns.push(await request.json());
      return new HttpResponse("data: [DONE]\n\n", { headers: { "Content-Type": "text/event-stream" } });
    }),
  );
  return sent;
}

beforeEach(() => {
  FakeRecorder.instances = [];
  FakeRecorder.supported = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  track.stop.mockClear();
  getUserMedia.mockReset();
  getUserMedia.mockResolvedValue({ getTracks: () => [track] } as unknown as MediaStream);
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

function renderChat() {
  return renderWithProviders(<Chat sessionId="01a0c450-6c00-7000-8000-0000000000c1" />);
}

describe("voice message", () => {
  it("shows no microphone when speech recognition is not set up", async () => {
    mockVoice({ available: false });
    renderChat();
    await screen.findByLabelText("Nachricht an deinen Trainer");
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Sprachnachricht aufnehmen" })).not.toBeInTheDocument();
    });
  });

  it("records, transcribes and puts the editable text into the input without sending", async () => {
    const sent = mockVoice();
    const { user } = renderChat();
    await user.click(await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" }));

    expect(getUserMedia).toHaveBeenCalledWith({ audio: true });
    expect(FakeRecorder.instances[0]?.mimeType).toBe("audio/webm;codecs=opus");
    expect(await screen.findByRole("timer")).toHaveTextContent("0:00 / 2:00");

    await user.click(screen.getByRole("button", { name: "Aufnahme beenden" }));
    const input = screen.getByLabelText("Nachricht an deinen Trainer");
    await waitFor(() => {
      expect(input).toHaveValue("Ich wiege heute 82,4 kg.");
    });
    expect(sent.transcribe).toHaveLength(1);
    expect(sent.transcribe[0]?.audio).toMatch(/^data:audio\/webm;codecs=opus;base64,/);
    expect(sent.transcribe[0]?.language).toBe("de");
    expect(track.stop).toHaveBeenCalled();
    expect(screen.queryByRole("timer")).not.toBeInTheDocument();
    expect(sent.turns).toHaveLength(0); // never sent on its own

    await user.clear(input);
    await user.type(input, "Ich wiege heute 82,1 kg.");
    await user.click(screen.getByRole("button", { name: "Senden" }));
    await waitFor(() => {
      expect(sent.turns).toEqual([expect.objectContaining({ text: "Ich wiege heute 82,1 kg." })]);
    });
  });

  it("falls back to MP4 (Safari)", async () => {
    FakeRecorder.supported = ["audio/mp4"];
    const sent = mockVoice({ text: "Zwei Eier" });
    const { user } = renderChat();
    const input = await screen.findByLabelText("Nachricht an deinen Trainer");
    await user.type(input, "Gegessen:");
    await user.click(await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" }));
    await user.click(await screen.findByRole("button", { name: "Aufnahme beenden" }));
    await waitFor(() => {
      expect(input).toHaveValue("Gegessen: Zwei Eier");
    });
    expect(FakeRecorder.instances[0]?.mimeType).toBe("audio/mp4");
    expect(sent.transcribe[0]?.audio).toMatch(/^data:audio\/mp4;base64,/);
  });

  it("explains a denied microphone", async () => {
    mockVoice();
    getUserMedia.mockRejectedValue(new DOMException("Permission denied", "NotAllowedError"));
    const { user } = renderChat();
    await user.click(await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Kein Zugriff aufs Mikrofon");
    expect(FakeRecorder.instances).toHaveLength(0);
  });

  it("explains that recording needs a secure context", async () => {
    mockVoice();
    Reflect.deleteProperty(navigator, "mediaDevices");
    const { user } = renderChat();
    await user.click(await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("nur über HTTPS");
  });

  it("reports when speech recognition fails", async () => {
    mockVoice();
    server.use(
      http.post("/api/coach/transcribe", () =>
        HttpResponse.json(
          { type: "about:blank", title: "LLM unavailable", status: 503, detail: "kaputt", code: "llm_unavailable" },
          { status: 503, headers: { "Content-Type": "application/problem+json" } },
        ),
      ),
    );
    const { user } = renderChat();
    await user.click(await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" }));
    await user.click(await screen.findByRole("button", { name: "Aufnahme beenden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Spracherkennung ist gerade nicht erreichbar");
    expect(screen.getByLabelText("Nachricht an deinen Trainer")).toHaveValue("");
  });

  it("says so when nothing was understood", async () => {
    mockVoice({ text: "  " });
    const { user } = renderChat();
    await user.click(await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" }));
    await user.click(await screen.findByRole("button", { name: "Aufnahme beenden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nichts verstanden");
  });

  it("shows the running timer and stops by itself after 2 minutes", async () => {
    const sent = mockVoice();
    renderChat();
    const button = await screen.findByRole("button", { name: "Sprachnachricht aufnehmen" });
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] });
    fireEvent.click(button);
    await screen.findByRole("timer");

    act(() => {
      vi.advanceTimersByTime(7_000);
    });
    expect(screen.getByRole("timer")).toHaveTextContent("0:07 / 2:00");

    act(() => {
      vi.advanceTimersByTime(MAX_RECORDING_MS);
    });
    expect(FakeRecorder.instances[0]?.state).toBe("inactive");
    vi.useRealTimers();
    await waitFor(() => {
      expect(screen.getByLabelText("Nachricht an deinen Trainer")).toHaveValue("Ich wiege heute 82,4 kg.");
    });
    expect(sent.transcribe).toHaveLength(1);
  });
});

describe("formatDuration", () => {
  it("formats minutes and seconds", () => {
    expect(formatDuration(0)).toBe("0:00");
    expect(formatDuration(65_400)).toBe("1:05");
    expect(formatDuration(MAX_RECORDING_MS)).toBe("2:00");
  });
});
