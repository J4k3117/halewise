// SPDX-License-Identifier: AGPL-3.0-only

import { QueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EVENT_INVALIDATIONS, invalidateFor, RECONNECTED_EVENT, subscribeToAppEvents, type AppEvent } from "./index";

class FakeEventSource {
  static last: FakeEventSource | null = null;
  onmessage: ((message: MessageEvent) => void) | null = null;
  onerror: (() => void) | null = null;
  onopen: (() => void) | null = null;
  closed = false;

  readonly url: string;

  constructor(url: string) {
    this.url = url;
    FakeEventSource.last = this;
  }

  close() {
    this.closed = true;
  }
}

afterEach(() => {
  vi.unstubAllGlobals();
  FakeEventSource.last = null;
});

describe("app events", () => {
  it("delivers events, ignores heartbeats and reports a reconnect once", () => {
    vi.stubGlobal("EventSource", FakeEventSource);
    const received: AppEvent[] = [];
    const unsubscribe = subscribeToAppEvents((event) => received.push(event));
    const source = FakeEventSource.last;
    if (source === null) {
      throw new Error("no EventSource");
    }
    source.onopen?.();
    source.onmessage?.(new MessageEvent("message", { data: '{"type":"training.workout_deleted","day":"2026-11-02"}' }));
    source.onmessage?.(new MessageEvent("message", { data: "ping" }));
    source.onerror?.();
    source.onopen?.();
    source.onopen?.();
    expect(received.map((event) => event.type)).toEqual(["training.workout_deleted", RECONNECTED_EVENT]);
    unsubscribe();
    expect(source.closed).toBe(true);
  });

  it("refreshes training and dashboard queries for workout changes", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(["insights", "dashboard"], {});
    queryClient.setQueryData(["training", "workouts", "list", 10], []);
    queryClient.setQueryData(["nutrition", "day"], {});
    invalidateFor(queryClient, { type: "training.workout_updated" });
    await Promise.resolve();
    expect(queryClient.getQueryState(["insights", "dashboard"])?.isInvalidated).toBe(true);
    expect(queryClient.getQueryState(["training", "workouts", "list", 10])?.isInvalidated).toBe(true);
    expect(queryClient.getQueryState(["nutrition", "day"])?.isInvalidated).toBe(false);
    expect(EVENT_INVALIDATIONS[RECONNECTED_EVENT]).toContainEqual(["nutrition"]);
  });

  it("refreshes the coach queries when a weekly review was written", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(["coach", "sessions"], []);
    queryClient.setQueryData(["coach", "review", "latest"], null);
    queryClient.setQueryData(["body", "weights"], []);
    invalidateFor(queryClient, { type: "coach.review_created", sessionId: "s-1", week: "2026-W46" });
    await Promise.resolve();
    expect(queryClient.getQueryState(["coach", "sessions"])?.isInvalidated).toBe(true);
    expect(queryClient.getQueryState(["coach", "review", "latest"])?.isInvalidated).toBe(true);
    expect(queryClient.getQueryState(["body", "weights"])?.isInvalidated).toBe(false);
    expect(EVENT_INVALIDATIONS[RECONNECTED_EVENT]).toContainEqual(["coach"]);
  });
});
