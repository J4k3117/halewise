// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";

import { useFocusTrap } from "../hooks";
import { Icon } from "./Icon";

/** Props of {@link Sheet}. */
export interface SheetProps {
  readonly title: string;
  readonly onClose: () => void;
  readonly children: ReactNode;
  /** Optional controls in the footer (e.g. "Add"). */
  readonly footer?: ReactNode;
  /** Optional controls in the header, left of the close button. */
  readonly actions?: ReactNode;
  /** `full`: the whole screen on phones and a tall dialog on wider screens (e.g. the chat); default: fits content. */
  readonly size?: "default" | "full";
}

/**
 * Modal panel for pickers and small forms: a bottom sheet on phones (thumb reach), a centred dialog on wider
 * screens. Tab stays inside, Escape and the backdrop close it, the focus returns afterwards.
 */
export function Sheet({ title, onClose, children, footer, actions, size = "default" }: SheetProps) {
  const { t } = useTranslation("common");
  const titleId = useId();
  const panel = useRef<HTMLDivElement>(null);
  useFocusTrap(panel, { active: true, onEscape: onClose });
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4">
      <button type="button" aria-label={t("close")} onClick={onClose} className="absolute inset-0 bg-black/60" />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={clsx(
          "relative flex w-full flex-col border border-line bg-panel font-ui text-sm shadow-2xl sm:max-w-lg sm:rounded-2xl",
          size === "full"
            ? "h-dvh pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] sm:h-[80vh] sm:pt-0 sm:pb-0"
            : "max-h-[85vh] rounded-t-2xl",
        )}
      >
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 id={titleId} className="min-w-0 flex-1 truncate text-fg">
            {title}
          </h2>
          {actions}
          <button
            type="button"
            aria-label={t("close")}
            onClick={onClose}
            className="grid size-8 place-items-center rounded-md text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="x" size={16} />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">{children}</div>
        {footer === undefined ? null : (
          <footer className="flex justify-end gap-2 border-t border-line px-4 py-3">{footer}</footer>
        )}
      </div>
    </div>,
    document.body,
  );
}
