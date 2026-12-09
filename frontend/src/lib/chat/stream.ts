// SPDX-License-Identifier: AGPL-3.0-only

import type { ChatMessage, MessagePart, NoticeData, StatusData, StreamPart } from "./types";

/** Payload of the final SSE event. */
export const DONE_MARKER = "[DONE]";

/**
 * Incremental Server-Sent-Events parser: feed decoded text chunks, get the `data:` payloads of complete events.
 * Comment lines (`: heartbeat`) and `event:`/`id:`/`retry:` fields are ignored.
 */
export class SseParser {
  private buffer = "";

  /**
   * Adds a chunk of the stream.
   *
   * @param chunk - Decoded text (may end in the middle of an event).
   * @returns The `data` of every event completed by this chunk.
   */
  push(chunk: string): string[] {
    this.buffer += chunk.replace(/\r\n?/g, "\n");
    const events: string[] = [];
    let end = this.buffer.indexOf("\n\n");
    while (end !== -1) {
      const block = this.buffer.slice(0, end);
      this.buffer = this.buffer.slice(end + 2);
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(line.startsWith("data: ") ? 6 : 5));
      if (data.length > 0) {
        events.push(data.join("\n"));
      }
      end = this.buffer.indexOf("\n\n");
    }
    return events;
  }
}

/**
 * Parses a complete stream text into its parts (tests, replays).
 *
 * @param raw - The whole SSE body.
 * @returns Parts in order (without the `[DONE]` marker).
 */
export function parseStream(raw: string): StreamPart[] {
  return new SseParser()
    .push(raw.endsWith("\n\n") ? raw : `${raw}\n\n`)
    .filter((data) => data !== DONE_MARKER)
    .map((data) => JSON.parse(data) as StreamPart);
}

/**
 * Reads a UI message stream from a response body.
 *
 * @param body - `response.body` of the turn request.
 * @returns The parts as they arrive; ends at `[DONE]` or when the body ends.
 */
export async function* readStream(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamPart> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      const events = parser.push(done ? decoder.decode() + "\n\n" : decoder.decode(value, { stream: true }));
      for (const data of events) {
        if (data === DONE_MARKER) {
          return;
        }
        yield JSON.parse(data) as StreamPart;
      }
      if (done) {
        return;
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/** Transient state of a running turn (not part of any message). */
export interface TurnState {
  /** What the coach is doing right now ("Denke nach …"). */
  readonly status: StatusData | null;
  /** Notices of this turn (e.g. the rate limit). */
  readonly notices: readonly NoticeData[];
  /** Error text if the turn failed. */
  readonly error: string | null;
}

/** State before a turn starts. */
export const EMPTY_TURN: TurnState = { status: null, notices: [], error: null };

function updateMessage(
  messages: readonly ChatMessage[],
  id: string,
  update: (parts: readonly MessagePart[]) => readonly MessagePart[],
): readonly ChatMessage[] {
  return messages.map((message) => (message.id === id ? { ...message, parts: update(message.parts) } : message));
}

/**
 * Applies one stream part to the conversation (pure; the assistant message is the one started by `start`).
 *
 * @param messages - Messages so far.
 * @param turn - Transient state of the turn so far.
 * @param assistantId - ID from the `start` part (or `null` before it).
 * @param part - The new part.
 * @returns The new messages, turn state and assistant ID.
 */
export function applyPart(
  messages: readonly ChatMessage[],
  turn: TurnState,
  assistantId: string | null,
  part: StreamPart,
): { messages: readonly ChatMessage[]; turn: TurnState; assistantId: string | null } {
  switch (part.type) {
    case "start":
      return {
        messages: messages.some((message) => message.id === part.messageId)
          ? messages
          : [...messages, { id: part.messageId, role: "assistant", parts: [] }],
        turn,
        assistantId: part.messageId,
      };
    case "text-start":
      return assistantId === null
        ? { messages, turn, assistantId }
        : {
            messages: updateMessage(messages, assistantId, (parts) => [
              ...parts,
              { type: "text", id: part.id, text: "" },
            ]),
            turn: { ...turn, status: null },
            assistantId,
          };
    case "text-delta":
      return assistantId === null
        ? { messages, turn, assistantId }
        : {
            messages: updateMessage(messages, assistantId, (parts) =>
              parts.some((item) => item.type === "text" && item.id === part.id)
                ? parts.map((item) =>
                    item.type === "text" && item.id === part.id ? { ...item, text: item.text + part.delta } : item,
                  )
                : [...parts, { type: "text", id: part.id, text: part.delta }],
            ),
            turn: { ...turn, status: null },
            assistantId,
          };
    case "data-action":
      return assistantId === null
        ? { messages, turn, assistantId }
        : {
            messages: updateMessage(messages, assistantId, (parts) =>
              parts.some((item) => item.type === "data-action" && item.id === part.id)
                ? parts.map((item) =>
                    item.type === "data-action" && item.id === part.id ? { ...item, data: part.data } : item,
                  )
                : [...parts, { type: "data-action", id: part.id, data: part.data }],
            ),
            turn,
            assistantId,
          };
    case "data-status":
      return { messages, turn: { ...turn, status: part.data }, assistantId };
    case "data-notice":
      return { messages, turn: { ...turn, notices: [...turn.notices, part.data] }, assistantId };
    case "error":
      return { messages, turn: { ...turn, status: null, error: part.errorText }, assistantId };
    case "finish":
    case "abort":
      return { messages, turn: { ...turn, status: null }, assistantId };
    default:
      return { messages, turn, assistantId };
  }
}
