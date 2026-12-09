// SPDX-License-Identifier: AGPL-3.0-only

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiUrl, createApiClient, HALEWISE_HEADER, unwrap } from "../../lib/api";
import type { components, paths } from "../../lib/api/gen/coach";
import type { ChatMessage, ToolCall } from "../../lib/chat";

/** A stored chat session. */
export type CoachSession = components["schemas"]["CoachSession"];
/** A weekly review the coach wrote into its own session. */
export type CoachReview = components["schemas"]["CoachReview"];
/** When the weekly review is written (weekday 0 = Monday … 6 = Sunday, time `HH:MM`). */
export type ReviewSettings = Required<components["schemas"]["ReviewSettings"]>;
/** Whether voice messages work (speech recognition is set up on the server). */
export type VoiceStatus = components["schemas"]["VoiceStatus"];
/** Result of a tool call (the undo of a card). */
export type ToolResult = components["schemas"]["ToolResult"];

const coach = createApiClient<paths>();

/** Query keys of this feature. */
export const COACH_KEYS = {
  all: ["coach"] as const,
  sessions: ["coach", "sessions"] as const,
  today: ["coach", "today"] as const,
  messages: (sessionId: string) => ["coach", "messages", sessionId] as const,
  latestReview: ["coach", "review", "latest"] as const,
  reviewSettings: ["coach", "review", "settings"] as const,
  voice: ["coach", "voice"] as const,
};

/** The chat sessions, most recently used first. */
export function useSessions(enabled = true) {
  return useQuery({
    queryKey: COACH_KEYS.sessions,
    queryFn: async () => unwrap(await coach.GET("/api/coach/sessions")),
    enabled,
  });
}

/** Stored messages of a session (`null`: a new chat without messages). */
export function useMessages(sessionId: string | null) {
  return useQuery({
    queryKey: COACH_KEYS.messages(sessionId ?? ""),
    queryFn: async () =>
      unwrap(
        await coach.GET("/api/coach/sessions/{session_id}/messages", {
          params: { path: { session_id: sessionId ?? "" } },
        }),
      ) as unknown as ChatMessage[],
    enabled: sessionId !== null,
    staleTime: Number.POSITIVE_INFINITY,
  });
}

/** Today's session (started today in the user's time zone; the server creates it if needed). */
export function useTodaySession() {
  return useQuery({
    queryKey: COACH_KEYS.today,
    queryFn: async () => unwrap(await coach.POST("/api/coach/sessions/today")),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
}

/** Deletes a session with its messages. */
export function useDeleteSession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (sessionId: string) => {
      unwrap(await coach.DELETE("/api/coach/sessions/{session_id}", { params: { path: { session_id: sessionId } } }));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: COACH_KEYS.all }),
  });
}

/**
 * Starts a new session.
 *
 * @returns The session.
 */
export async function createSession(): Promise<CoachSession> {
  return unwrap(await coach.POST("/api/coach/sessions", { body: {} }));
}

/**
 * Sends a message to the coach; the response body is the UI message stream.
 *
 * @param sessionId - Session to continue.
 * @param text - The user's message.
 * @param clientMessageId - Client-generated ID of the message.
 * @param signal - Aborts the request (e.g. when the chat closes).
 * @returns The streaming response.
 */
export function requestTurn(
  sessionId: string,
  text: string,
  clientMessageId: string,
  signal: AbortSignal,
  image?: string,
): Promise<Response> {
  return globalThis.fetch(apiUrl(`/api/coach/sessions/${encodeURIComponent(sessionId)}/turns`), {
    method: "POST",
    headers: { ...HALEWISE_HEADER, "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(image === undefined ? { clientMessageId, text } : { clientMessageId, text, image }),
    signal,
  });
}

/** What the undo of a card needs. */
export interface UndoInput {
  readonly call: ToolCall;
  readonly messageId: string;
  readonly actionId: string;
}

/** Reverts the change of an action card; refreshes everything afterwards (the change may be on any page). */
export function useUndo() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ call, messageId, actionId }: UndoInput) =>
      unwrap(
        await coach.POST("/api/coach/actions/undo", {
          body: { call: { name: call.name, arguments: call.arguments ?? {} }, messageId, actionId },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

/** The newest weekly review (`null`: none yet); refreshed by the `coach.review_created` event. */
export function useLatestReview() {
  return useQuery({
    queryKey: COACH_KEYS.latestReview,
    queryFn: async () => unwrap(await coach.GET("/api/coach/reviews/latest")) ?? null,
    retry: false,
  });
}

/** Whether a review is waiting to be read (shows the dot at the coach button). */
export function isUnread(review: CoachReview | null | undefined): review is CoachReview {
  return Boolean(review?.sessionId) && !review?.readAt;
}

/** Marks a review as read (its session was opened). */
export function useMarkReviewRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (reviewId: string) =>
      unwrap(await coach.POST("/api/coach/reviews/{review_id}/read", { params: { path: { review_id: reviewId } } })),
    onSuccess: (review) => {
      queryClient.setQueryData(COACH_KEYS.latestReview, review);
    },
  });
}

/** Lets the coach write the weekly review now. */
export function useCreateReview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await coach.POST("/api/coach/reviews")),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: COACH_KEYS.all }),
  });
}

/** When the weekly review is written. */
export function useReviewSettings() {
  return useQuery({
    queryKey: COACH_KEYS.reviewSettings,
    queryFn: async () => unwrap(await coach.GET("/api/coach/review-settings")) as ReviewSettings,
  });
}

/** Changes when the weekly review is written. */
export function useUpdateReviewSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (settings: ReviewSettings) =>
      unwrap(await coach.PUT("/api/coach/review-settings", { body: settings })) as ReviewSettings,
    onSuccess: (settings) => {
      queryClient.setQueryData(COACH_KEYS.reviewSettings, settings);
    },
  });
}

/** Whether voice messages work; the microphone button shows only then. */
export function useVoiceStatus() {
  return useQuery({
    queryKey: COACH_KEYS.voice,
    queryFn: async () => unwrap(await coach.GET("/api/coach/voice")),
    staleTime: 5 * 60_000,
    retry: false,
  });
}

/**
 * Turns a voice message into text (nothing is sent to the coach).
 *
 * @param audio - The recording as a data URL (`data:audio/webm;codecs=opus;base64,…`).
 * @param language - ISO 639-1 code of the spoken language.
 * @returns The recognized text (empty if nothing was understood).
 */
export async function transcribe(audio: string, language: string): Promise<string> {
  return unwrap(await coach.POST("/api/coach/transcribe", { body: { audio, language } })).text;
}
