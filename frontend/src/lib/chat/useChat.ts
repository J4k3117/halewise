// SPDX-License-Identifier: AGPL-3.0-only

import { useCallback, useEffect, useRef, useState } from "react";

import { toApiError } from "../api";
import { applyPart, EMPTY_TURN, readStream, type TurnState } from "./stream";
import type { ActionCard, ChatMessage } from "./types";

/**
 * Creates a client-side message ID (also outside secure contexts, where `crypto.randomUUID` is missing).
 *
 * @returns A random ID.
 */
export function newMessageId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

/** Media type of a data URL (`data:image/jpeg;base64,…` → `image/jpeg`). */
function mediaTypeOf(url: string): string {
  return /^data:([^;,]+)/.exec(url)?.[1] ?? "application/octet-stream";
}

/** Sends one user message (optionally with a photo as data URL); resolves with the streaming response. */
export type TurnRequester = (
  text: string,
  clientMessageId: string,
  signal: AbortSignal,
  image?: string,
) => Promise<Response>;

/** Options of {@link useChat}. */
export interface UseChatOptions {
  /** Messages already stored on the server. */
  readonly initialMessages?: readonly ChatMessage[];
  /** Sends a message (the server holds the history, so only the new text goes out). */
  readonly request: TurnRequester;
  /** Called after every finished turn (e.g. to refresh data the coach changed). */
  readonly onFinish?: () => void;
}

/** What {@link useChat} returns. */
export interface UseChatResult {
  readonly messages: readonly ChatMessage[];
  /** Transient state of the current/last turn: status, notices, stream error. */
  readonly turn: TurnState;
  /** Whether a turn is running. */
  readonly busy: boolean;
  /** Error of the request itself (HTTP problem or network), if it failed before streaming. */
  readonly failure: unknown;
  /** Sends a message, optionally with a photo (data URL) that only this turn's model call gets. */
  readonly send: (text: string, image?: string) => Promise<void>;
  /** Updates an action card locally (e.g. `{ undone: true }` after the undo succeeded). */
  readonly updateAction: (messageId: string, actionId: string, patch: Partial<ActionCard>) => void;
}

/**
 * Minimal chat state for the coach's UI message stream (no AI SDK): optimistic user message, streamed assistant
 * message, transient status and notices.
 */
export function useChat({ initialMessages = [], request, onFinish }: UseChatOptions): UseChatResult {
  const [state, setState] = useState<{ messages: readonly ChatMessage[]; turn: TurnState }>({
    messages: initialMessages,
    turn: EMPTY_TURN,
  });
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const controller = useRef<AbortController | null>(null);
  const busyRef = useRef(false);

  useEffect(
    () => () => {
      controller.current?.abort();
    },
    [],
  );

  const send = useCallback(
    async (text: string, image?: string) => {
      const message = text.trim();
      if (message === "" || busyRef.current) {
        return;
      }
      busyRef.current = true;
      setBusy(true);
      setFailure(null);
      const abort = new AbortController();
      controller.current = abort;
      const clientMessageId = newMessageId();
      setState((previous) => ({
        messages: [
          ...previous.messages,
          {
            id: clientMessageId,
            role: "user",
            parts: [
              ...(image === undefined ? [] : [{ type: "file" as const, mediaType: mediaTypeOf(image), url: image }]),
              { type: "text", text: message },
            ],
          },
        ],
        turn: { ...EMPTY_TURN, status: { phase: "thinking", label: "" } },
      }));
      let assistantId: string | null = null;
      try {
        const response = await request(message, clientMessageId, abort.signal, image);
        if (!response.ok) {
          throw await toApiError(response);
        }
        if (response.body === null) {
          throw new TypeError("empty response");
        }
        for await (const part of readStream(response.body)) {
          if (part.type === "start") {
            assistantId = part.messageId;
          }
          const id = assistantId;
          const retry = part.type === "data-notice" ? part.data.retryAfterS : null;
          const received =
            part.type === "data-notice" && retry !== null && retry !== undefined
              ? { ...part, data: { ...part.data, resetAt: Date.now() + retry * 1000 } }
              : part;
          setState((previous) => {
            const next = applyPart(previous.messages, previous.turn, id, received);
            return { messages: next.messages, turn: next.turn };
          });
        }
      } catch (error) {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          setFailure(error);
        }
      } finally {
        setState((previous) => ({ ...previous, turn: { ...previous.turn, status: null } }));
        busyRef.current = false;
        setBusy(false);
        controller.current = null;
        onFinish?.();
      }
    },
    [request, onFinish],
  );

  const updateAction = useCallback((messageId: string, actionId: string, patch: Partial<ActionCard>) => {
    setState((previous) => ({
      ...previous,
      messages: previous.messages.map((message) =>
        message.id !== messageId
          ? message
          : {
              ...message,
              parts: message.parts.map((part) =>
                part.type === "data-action" && part.id === actionId
                  ? { ...part, data: { ...part.data, ...patch } }
                  : part,
              ),
            },
      ),
    }));
  }, []);

  return { messages: state.messages, turn: state.turn, busy, failure, send, updateAction };
}
