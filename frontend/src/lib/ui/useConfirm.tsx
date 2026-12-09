// SPDX-License-Identifier: AGPL-3.0-only

import { useCallback, useState, type ReactNode } from "react";

import { ConfirmDialog, type ConfirmRequest } from "./ConfirmDialog";

/**
 * Asks for confirmation with a {@link ConfirmDialog}.
 *
 * @returns `confirm(request)` (resolves `true` when confirmed) and the dialog element to render.
 */
export function useConfirm(): {
  readonly confirm: (request: ConfirmRequest) => Promise<boolean>;
  readonly dialog: ReactNode;
} {
  const [pending, setPending] = useState<{ request: ConfirmRequest; resolve: (ok: boolean) => void } | null>(null);
  const confirm = useCallback(
    (request: ConfirmRequest) =>
      new Promise<boolean>((resolve) => {
        setPending({ request, resolve });
      }),
    [],
  );
  const settle = (ok: boolean) => {
    pending?.resolve(ok);
    setPending(null);
  };
  const dialog =
    pending === null ? null : (
      <ConfirmDialog
        {...pending.request}
        onConfirm={() => {
          settle(true);
        }}
        onCancel={() => {
          settle(false);
        }}
      />
    );
  return { confirm, dialog };
}
