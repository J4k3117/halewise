// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useRef } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";

import { useFocusTrap } from "../hooks";
import { Button } from "./Button";

/** What {@link useConfirm}'s `confirm` asks. */
export interface ConfirmRequest {
  /** The question, e.g. "Delete routine “Upper body A”?". */
  readonly message: string;
  /** Label of the confirming button (default: "OK"). */
  readonly confirmLabel?: string;
  /** Destructive action: the confirming button is red. */
  readonly danger?: boolean;
}

/** Props of {@link ConfirmDialog}. */
export interface ConfirmDialogProps extends ConfirmRequest {
  readonly onConfirm: () => void;
  readonly onCancel: () => void;
}

/**
 * Themed, modal confirmation (UX-24, instead of the browser's unstyled `window.confirm`): focus starts on
 * "Abbrechen", Tab stays inside, Escape cancels, the focus returns to the button that opened it.
 */
export function ConfirmDialog({ message, confirmLabel, danger = false, onConfirm, onCancel }: ConfirmDialogProps) {
  const { t } = useTranslation("common");
  const messageId = useId();
  const dialog = useRef<HTMLDivElement>(null);
  useFocusTrap(dialog, { active: true, onEscape: onCancel });
  return createPortal(
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4">
      <div
        ref={dialog}
        role="alertdialog"
        aria-modal="true"
        aria-describedby={messageId}
        aria-label={message}
        className="w-full max-w-sm rounded-2xl border border-line bg-panel p-5 font-dialog text-sm shadow-2xl"
      >
        <p id={messageId} className="text-fg">
          {message}
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" data-autofocus onClick={onCancel}>
            {t("cancel")}
          </Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm}>
            {confirmLabel ?? t("ok")}
          </Button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
