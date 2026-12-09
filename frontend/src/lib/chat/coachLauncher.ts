// SPDX-License-Identifier: AGPL-3.0-only

import { useSyncExternalStore } from "react";

import { newMessageId } from "./useChat";

/** A message (optionally with a photo as data URL) another page hands over to the coach. */
export interface CoachRequest {
  readonly message: string;
  readonly image?: string;
}

/** State of the coach window. */
export interface CoachLauncherState {
  readonly open: boolean;
  /** Message to send once when the window opens; `id` changes with every call of {@link openCoach}. */
  readonly request: (CoachRequest & { readonly id: string }) | null;
}

const CLOSED: CoachLauncherState = { open: false, request: null };
let state: CoachLauncherState = CLOSED;
const listeners = new Set<() => void>();

function set(next: CoachLauncherState) {
  state = next;
  for (const listener of listeners) {
    listener();
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/**
 * Opens the coach window above the current page, optionally sending a message right away (e.g. from the food
 * scanner). Features call this instead of navigating, so the user stays on their page.
 *
 * @param request - Message (and photo) to send, or nothing to just open the chat.
 */
export function openCoach(request?: CoachRequest): void {
  set({ open: true, request: request === undefined ? null : { ...request, id: newMessageId() } });
}

/** Closes the coach window. */
export function closeCoach(): void {
  set(CLOSED);
}

/** The coach window's state (open, pending hand-over); used by the coach overlay. */
export function useCoachLauncher(): CoachLauncherState {
  return useSyncExternalStore(
    subscribe,
    () => state,
    () => CLOSED,
  );
}
