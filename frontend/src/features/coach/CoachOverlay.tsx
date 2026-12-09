// SPDX-License-Identifier: AGPL-3.0-only

import { lazy, Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { closeCoach, openCoach, useCoachLauncher } from "../../lib/chat";
import { Icon } from "../../lib/ui";
import { isUnread, useLatestReview } from "./api";

/** The chat panel is loaded only when it is opened (the button is on every page). */
const OverlayChat = lazy(() => import("./OverlayChat"));

/** Scroll distance (px) that counts as a direction change; smaller jitters are ignored. */
const SCROLL_THRESHOLD = 8;

/**
 * Whether the user scrolls down (then the button hides so it covers nothing) or up / not at all.
 *
 * Pages scroll inside their own container, so the listener runs in the capture phase on the document and reads
 * the `scrollTop` of whatever element scrolled.
 */
function useScrollingDown(): boolean {
  const [down, setDown] = useState(false);
  useEffect(() => {
    const last = new WeakMap<EventTarget, number>();
    function onScroll(event: Event) {
      const target = event.target;
      const element = target instanceof Element ? target : document.scrollingElement;
      // scrolling inside a window (e.g. the chat itself) says nothing about the page
      const inWindow = element?.closest('[role="dialog"]') ?? null;
      if (element === null || inWindow !== null) {
        return;
      }
      const top = element.scrollTop;
      const before = last.get(element) ?? 0;
      if (Math.abs(top - before) < SCROLL_THRESHOLD) {
        return;
      }
      last.set(element, top);
      setDown(top > before && top > 0);
    }
    document.addEventListener("scroll", onScroll, { capture: true, passive: true });
    return () => {
      document.removeEventListener("scroll", onScroll, { capture: true });
    };
  }, []);
  return down;
}

/**
 * Floating chat button bottom right on every page; opens the chat in a window above the current page. Other
 * pages open it through `openCoach()` from `lib/chat`, optionally with a message to send. A dot on the button
 * says that a new weekly review waits (until its session was opened).
 */
export function CoachOverlay() {
  const { t } = useTranslation("coach");
  const { open, request } = useCoachLauncher();
  const hidden = useScrollingDown();
  const review = useLatestReview();
  const unread = isUnread(review.data);
  const label = unread ? t("overlay.openReview") : t("overlay.open");
  return (
    <>
      <button
        type="button"
        aria-label={label}
        title={label}
        aria-hidden={hidden || undefined}
        tabIndex={hidden ? -1 : undefined}
        data-hidden={hidden || undefined}
        onClick={() => {
          openCoach();
        }}
        className="fixed right-4 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-30 grid size-12 place-items-center rounded-full bg-accent text-on-accent shadow-lg transition duration-200 hover:brightness-110 data-hidden:pointer-events-none data-hidden:translate-y-20 data-hidden:opacity-0"
      >
        <Icon name="bot" size={22} />
        {unread ? (
          <span
            data-testid="coach-review-dot"
            className="absolute top-0.5 right-0.5 size-3 rounded-full bg-danger ring-2 ring-main"
          />
        ) : null}
      </button>
      {open ? (
        <Suspense fallback={null}>
          <OverlayChat
            key={request?.id ?? "chat"}
            autoSend={request?.message}
            autoSendImage={request?.image}
            review={review.data ?? null}
            onClose={closeCoach}
          />
        </Suspense>
      ) : null}
    </>
  );
}
