// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect, useRef, type RefObject } from "react";

/** Elements that can take the keyboard focus. */
const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function focusables(container: HTMLElement): HTMLElement[] {
  return [...container.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (element) => !element.hasAttribute("inert") && element.closest("[inert]") === null,
  );
}

/** Options of {@link useFocusTrap}. */
export interface FocusTrapOptions {
  /** The trap only works while this is `true` (e.g. while an overlay is open). */
  readonly active: boolean;
  /** Called on Escape (the dialog closes itself). */
  readonly onEscape?: () => void;
}

/**
 * Keeps the keyboard inside a modal element (UX-07, UX-08): focuses its first control when it opens, cycles
 * Tab/Shift+Tab inside it, closes on Escape wherever the focus is, and gives the focus back to the element
 * that had it before when the trap ends.
 *
 * @param container - The dialog or overlay element.
 * @param options - Whether the trap is active and what Escape does.
 */
export function useFocusTrap(container: RefObject<HTMLElement | null>, { active, onEscape }: FocusTrapOptions): void {
  const escape = useRef(onEscape);
  useEffect(() => {
    escape.current = onEscape;
  }, [onEscape]);

  useEffect(() => {
    if (!active) {
      return;
    }
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const element = container.current;
    if (element !== null && !element.contains(document.activeElement)) {
      const preferred = element.querySelector<HTMLElement>("[data-autofocus]") ?? focusables(element)[0];
      (preferred ?? element).focus();
    }
    const onKeyDown = (event: KeyboardEvent) => {
      const root = container.current;
      if (root === null) {
        return;
      }
      if (event.key === "Escape" && escape.current !== undefined) {
        event.preventDefault();
        event.stopPropagation();
        escape.current();
        return;
      }
      if (event.key !== "Tab") {
        return;
      }
      // move the focus ourselves: the browser's tab order may include elements outside the trap
      event.preventDefault();
      const items = focusables(root);
      if (items.length === 0) {
        return;
      }
      const index = items.indexOf(document.activeElement as HTMLElement);
      const step = event.shiftKey ? -1 : 1;
      const next =
        index === -1 ? (event.shiftKey ? items.length - 1 : 0) : (index + step + items.length) % items.length;
      items[next]?.focus();
    };
    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("keydown", onKeyDown, true);
      if (previous?.isConnected) {
        previous.focus();
      }
    };
  }, [active, container]);
}
