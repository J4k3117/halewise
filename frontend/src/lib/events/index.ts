// SPDX-License-Identifier: AGPL-3.0-only

/**
 * App events from `GET /api/system/events` (Server-Sent Events): one shared `EventSource` for the whole app.
 *
 * Every domain event of the backend arrives as `data: <event JSON>` with a `type` field
 * (`backend/src/halewise/contracts/events.py`). Features subscribe with {@link useAppEvents}; the app root keeps the common
 * queries fresh with {@link useAppEventInvalidation}. Without `EventSource` (tests, old browsers) nothing
 * happens and pages fall back to polling.
 *
 * @packageDocumentation
 */
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

/** A domain event from `/api/events` (only the discriminator is typed here). */
export interface AppEvent {
  readonly type: string;
  readonly [key: string]: unknown;
}

/** Callback for app events. */
export type AppEventListener = (event: AppEvent) => void;

/** URL of the app event stream. */
export const EVENTS_URL = "/api/system/events";

/** Synthetic event sent to the listeners when the stream reconnects (events may have been missed meanwhile). */
export const RECONNECTED_EVENT = "system.reconnected";

const listeners = new Set<AppEventListener>();
let source: EventSource | null = null;
let lost = false;

function dispatch(event: AppEvent): void {
  for (const listener of [...listeners]) {
    listener(event);
  }
}

/**
 * Parses one `data:` payload.
 *
 * @param data - Raw message data.
 * @returns The event, or `null` for heartbeats and malformed lines.
 */
export function parseAppEvent(data: unknown): AppEvent | null {
  if (typeof data !== "string") {
    return null;
  }
  try {
    const value: unknown = JSON.parse(data);
    if (typeof value === "object" && value !== null && typeof (value as { type?: unknown }).type === "string") {
      return value as AppEvent;
    }
  } catch {
    // heartbeats and malformed lines are ignored
  }
  return null;
}

function open(): void {
  if (source !== null || typeof EventSource === "undefined") {
    return;
  }
  source = new EventSource(EVENTS_URL);
  source.onmessage = (message: MessageEvent) => {
    const event = parseAppEvent(message.data);
    if (event !== null) {
      dispatch(event);
    }
  };
  // EventSource reconnects by itself; whatever happened in between is refreshed once it is back.
  source.onerror = () => {
    lost = true;
  };
  source.onopen = () => {
    if (lost) {
      lost = false;
      dispatch({ type: RECONNECTED_EVENT });
    }
  };
}

function close(): void {
  source?.close();
  source = null;
  lost = false;
}

/**
 * Subscribes to all app events (opens the shared connection on the first subscriber).
 *
 * @param listener - Called for every event.
 * @returns Unsubscribe function; the connection closes with the last subscriber.
 */
export function subscribeToAppEvents(listener: AppEventListener): () => void {
  listeners.add(listener);
  open();
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) {
      close();
    }
  };
}

/** Options of {@link useAppEvents}. */
export interface AppEventOptions {
  /** Coalescing window in milliseconds: the callback runs once per burst (default `0`: every event). */
  readonly debounceMs?: number;
  /** Only events for which this returns `true` count (checked before coalescing). */
  readonly filter?: (event: AppEvent) => boolean;
}

/**
 * Calls `onEvent` for app events of the given types while the component is mounted. With `debounceMs`
 * bursts (job progress) are coalesced: the callback runs once per burst with the last matching event.
 *
 * @param types - Event types to receive (`"body.weight_logged"`, ...).
 * @param onEvent - Callback; the latest version is used without resubscribing.
 * @param options - Debounce and filter.
 */
export function useAppEvents(types: readonly string[], onEvent: AppEventListener, options: AppEventOptions = {}): void {
  const callback = useRef(onEvent);
  const filter = useRef(options.filter);
  useEffect(() => {
    callback.current = onEvent;
    filter.current = options.filter;
  });
  const debounceMs = options.debounceMs ?? 0;
  const key = [...types].sort().join(",");
  useEffect(() => {
    const wanted = new Set(key.split(","));
    let timer: ReturnType<typeof setTimeout> | undefined;
    let latest: AppEvent | null = null;
    const unsubscribe = subscribeToAppEvents((event) => {
      if (!wanted.has(event.type) || (filter.current !== undefined && !filter.current(event))) {
        return;
      }
      if (debounceMs <= 0) {
        callback.current(event);
        return;
      }
      latest = event;
      timer ??= setTimeout(() => {
        timer = undefined;
        if (latest !== null) {
          callback.current(latest);
        }
      }, debounceMs);
    });
    return () => {
      clearTimeout(timer);
      unsubscribe();
    };
  }, [key, debounceMs]);
}

/** Query keys refreshed per event type by {@link useAppEventInvalidation} (prefix match). */
export const EVENT_INVALIDATIONS: Readonly<Record<string, readonly (readonly string[])[]>> = {
  "exercises.exercise_deleted": [["exercises"], ["training"]],
  "training.workout_finished": [["training"], ["insights"]],
  "training.workout_updated": [["training"], ["insights"]],
  "training.workout_deleted": [["training"], ["insights"]],
  "nutrition.diary_changed": [["nutrition"], ["insights"]],
  "body.weight_logged": [["body"], ["insights"]],
  // A new weekly review: session list, its messages and the latest review of the coach feature.
  "coach.review_created": [["coach"]],
  [RECONNECTED_EVENT]: [["training"], ["insights"], ["nutrition"], ["body"], ["exercises"], ["coach"]],
};

/**
 * Refreshes the queries an event invalidates (see {@link EVENT_INVALIDATIONS}).
 *
 * @param queryClient - The app's query client.
 * @param event - The received event.
 */
export function invalidateFor(queryClient: QueryClient, event: AppEvent): void {
  for (const queryKey of EVENT_INVALIDATIONS[event.type] ?? []) {
    void queryClient.invalidateQueries({ queryKey: [...queryKey] });
  }
}

/** Debounce of the app-wide invalidation (a chat turn can log several items at once). */
const INVALIDATION_DEBOUNCE_MS = 400;

/**
 * App root: keeps the common queries fresh (dashboard, diary, weights, workouts) from `/api/system/events`,
 * coalescing bursts per event type (e.g. a chat turn that logs several foods).
 */
export function useAppEventInvalidation(): void {
  const queryClient = useQueryClient();
  useEffect(() => {
    const timers = new Map<string, ReturnType<typeof setTimeout>>();
    const unsubscribe = subscribeToAppEvents((event) => {
      if (!(event.type in EVENT_INVALIDATIONS) || timers.has(event.type)) {
        return;
      }
      timers.set(
        event.type,
        setTimeout(() => {
          timers.delete(event.type);
          invalidateFor(queryClient, event);
        }, INVALIDATION_DEBOUNCE_MS),
      );
    });
    return () => {
      for (const timer of timers.values()) {
        clearTimeout(timer);
      }
      unsubscribe();
    };
  }, [queryClient]);
}
