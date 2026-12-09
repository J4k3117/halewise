// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Wire types of the coach's chat stream (AI SDK UI message stream, protocol `v1`), as defined by
 * `backend/src/halewise/contracts/stream.py`. Kept here with a required `type` so parts narrow cleanly.
 */

/** A call of an assistant tool (e.g. the undo of an action card). */
export interface ToolCall {
  readonly name: string;
  readonly arguments?: Record<string, unknown>;
}

/** A change the coach made through a tool. */
export interface ActionCard {
  readonly tool: string;
  /** Short German sentence, e.g. "Gewicht 82,4 kg eingetragen". */
  readonly summary: string;
  /** In-app route that shows the affected item. */
  readonly link?: string | null;
  /** Tool call that reverts the change. */
  readonly undo?: ToolCall | null;
  readonly undone?: boolean;
}

/** Severity of a notice. */
export type NoticeKind = "info" | "success" | "warning" | "error";

/** Payload of a `data-notice` part. */
export interface NoticeData {
  readonly kind: NoticeKind;
  readonly text: string;
  readonly href?: string | null;
  /** For rate limits: seconds until the coach is available again. */
  readonly retryAfterS?: number | null;
  /** Client only: when the coach is available again (epoch ms), set by {@link useChat} on arrival. */
  readonly resetAt?: number;
}

/** Payload of a `data-status` part. */
export interface StatusData {
  readonly phase: "thinking" | "tool";
  readonly label: string;
}

/** One part of the stream. */
export type StreamPart =
  | { readonly type: "start"; readonly messageId: string }
  | { readonly type: "start-step" }
  | { readonly type: "finish-step" }
  | { readonly type: "text-start"; readonly id: string }
  | { readonly type: "text-delta"; readonly id: string; readonly delta: string }
  | { readonly type: "text-end"; readonly id: string }
  | { readonly type: "data-action"; readonly id: string; readonly data: ActionCard }
  | { readonly type: "data-status"; readonly transient?: boolean; readonly data: StatusData }
  | { readonly type: "data-notice"; readonly transient?: boolean; readonly data: NoticeData }
  | { readonly type: "error"; readonly errorText: string }
  | { readonly type: "abort" }
  | { readonly type: "finish" };

/** Part of a message as stored and rendered. */
export type MessagePart =
  | { readonly type: "text"; readonly text: string; readonly id?: string }
  | { readonly type: "step-start" }
  | { readonly type: "data-action"; readonly id: string; readonly data: ActionCard }
  /** Client only: a photo sent with the user's message (the server stores just a note). */
  | { readonly type: "file"; readonly mediaType: string; readonly url: string };

/** A chat message (AI SDK `UIMessage` shape). */
export interface ChatMessage {
  readonly id: string;
  readonly role: "user" | "assistant";
  readonly parts: readonly MessagePart[];
  readonly metadata?: { readonly createdAt?: string; readonly model?: string | null } | null;
}
