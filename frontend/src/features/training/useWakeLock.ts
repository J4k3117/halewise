// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect } from "react";

/**
 * Keeps the screen on while `active` (Screen Wake Lock API). Does nothing where the API is missing or denied; the
 * lock is requested again when the page becomes visible (browsers drop it when the tab is hidden).
 *
 * @param active - Whether the screen should stay on.
 */
export function useWakeLock(active: boolean): void {
  useEffect(() => {
    if (!active || !("wakeLock" in navigator)) {
      return;
    }
    const wakeLock = navigator.wakeLock;
    let sentinel: WakeLockSentinel | null = null;
    let cancelled = false;
    const acquire = () => {
      wakeLock
        .request("screen")
        .then((lock) => {
          if (cancelled) {
            void lock.release();
          } else {
            sentinel = lock;
          }
        })
        .catch(() => {
          // denied (e.g. battery saver) - the workout works without it
        });
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") {
        acquire();
      }
    };
    acquire();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisible);
      if (sentinel !== null) {
        sentinel.release().catch(() => undefined);
      }
    };
  }, [active]);
}
