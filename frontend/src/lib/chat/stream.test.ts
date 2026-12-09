// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

import { applyPart, EMPTY_TURN, parseStream, readStream, SseParser, type TurnState } from "./stream";
import type { ChatMessage, StreamPart } from "./types";

/** A turn as the backend streams it (with a heartbeat comment in between). */
const FIXTURE = [
  'data: {"type":"start","messageId":"a1"}',
  'data: {"type":"start-step"}',
  'data: {"type":"data-status","transient":true,"data":{"phase":"thinking","label":"Denke nach …"}}',
  ": heartbeat",
  'data: {"type":"data-action","id":"action-1","data":{"tool":"body_add_weight","summary":"Gewicht 82,4 kg eingetragen","link":"/weight","undo":{"name":"body_delete_weight","arguments":{"measurement_id":"m1"}},"undone":false}}',
  'data: {"type":"text-start","id":"text-1"}',
  'data: {"type":"text-delta","id":"text-1","delta":"Erledigt: "}',
  'data: {"type":"text-delta","id":"text-1","delta":"82,4 kg."}',
  'data: {"type":"text-end","id":"text-1"}',
  'data: {"type":"finish-step"}',
  'data: {"type":"finish"}',
  "data: [DONE]",
]
  .map((line) => `${line}\n\n`)
  .join("");

function run(parts: readonly StreamPart[], start: readonly ChatMessage[] = []) {
  let messages = start;
  let turn: TurnState = EMPTY_TURN;
  let assistantId: string | null = null;
  for (const part of parts) {
    ({ messages, turn, assistantId } = applyPart(messages, turn, assistantId, part));
  }
  return { messages, turn };
}

describe("SseParser", () => {
  it("returns complete events only, across arbitrary chunk boundaries", () => {
    const parser = new SseParser();
    const events: string[] = [];
    for (let index = 0; index < FIXTURE.length; index += 7) {
      events.push(...parser.push(FIXTURE.slice(index, index + 7)));
    }
    expect(events).toHaveLength(11);
    expect(events.at(-1)).toBe("[DONE]");
    expect(JSON.parse(events[0] ?? "")).toEqual({ type: "start", messageId: "a1" });
  });

  it("handles CRLF line endings", () => {
    expect(new SseParser().push('data: {"type":"finish"}\r\n\r\n')).toEqual(['{"type":"finish"}']);
  });
});

describe("parseStream / readStream", () => {
  it("decodes the parts without the DONE marker", () => {
    expect(parseStream(FIXTURE).map((part) => part.type)).toEqual([
      "start",
      "start-step",
      "data-status",
      "data-action",
      "text-start",
      "text-delta",
      "text-delta",
      "text-end",
      "finish-step",
      "finish",
    ]);
  });

  it("reads a byte stream split in the middle of a multi-byte character", async () => {
    const bytes = new TextEncoder().encode(FIXTURE);
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let index = 0; index < bytes.length; index += 5) {
          controller.enqueue(bytes.slice(index, index + 5));
        }
        controller.close();
      },
    });
    const parts: StreamPart[] = [];
    for await (const part of readStream(body)) {
      parts.push(part);
    }
    expect(parts).toEqual(parseStream(FIXTURE));
  });
});

describe("applyPart", () => {
  it("builds the assistant message from text deltas and action cards", () => {
    const user: ChatMessage = { id: "u1", role: "user", parts: [{ type: "text", text: "82,4 kg" }] };
    const { messages, turn } = run(parseStream(FIXTURE), [user]);
    expect(messages).toHaveLength(2);
    const assistant = messages[1];
    expect(assistant?.id).toBe("a1");
    expect(assistant?.parts).toEqual([
      expect.objectContaining({ type: "data-action", id: "action-1" }),
      { type: "text", id: "text-1", text: "Erledigt: 82,4 kg." },
    ]);
    expect(turn.status).toBeNull();
  });

  it("replaces a card sent again with the same id", () => {
    const card = { tool: "body_add_weight", summary: "Gewicht eingetragen" };
    const { messages } = run([
      { type: "start", messageId: "a1" },
      { type: "data-action", id: "action-1", data: card },
      { type: "data-action", id: "action-1", data: { ...card, undone: true } },
    ]);
    expect(messages[0]?.parts).toEqual([{ type: "data-action", id: "action-1", data: { ...card, undone: true } }]);
  });

  it("keeps notices and errors out of the message", () => {
    const { messages, turn } = run([
      { type: "start", messageId: "a1" },
      { type: "data-notice", data: { kind: "warning", text: "Pause", retryAfterS: 60 } },
      { type: "error", errorText: "Kaputt" },
      { type: "finish" },
    ]);
    expect(messages[0]?.parts).toEqual([]);
    expect(turn.notices).toEqual([{ kind: "warning", text: "Pause", retryAfterS: 60 }]);
    expect(turn.error).toBe("Kaputt");
  });
});
