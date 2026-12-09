// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Minimal client for the coach's chat stream (AI SDK UI message stream `v1` over SSE), without the AI SDK:
 * an incremental SSE parser, a pure reducer that applies stream parts to messages, and the {@link useChat} hook.
 *
 * @packageDocumentation
 */
export { applyPart, DONE_MARKER, EMPTY_TURN, parseStream, readStream, SseParser, type TurnState } from "./stream";
export type {
  ActionCard,
  ChatMessage,
  MessagePart,
  NoticeData,
  NoticeKind,
  StatusData,
  StreamPart,
  ToolCall,
} from "./types";
export { newMessageId, useChat, type TurnRequester, type UseChatOptions, type UseChatResult } from "./useChat";
export { closeCoach, openCoach, useCoachLauncher, type CoachLauncherState, type CoachRequest } from "./coachLauncher";
