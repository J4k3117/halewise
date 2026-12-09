// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";

import { Icon, type IconName } from "../../lib/ui";

/** Props of {@link IconButton}. */
export interface IconButtonProps {
  readonly icon: IconName;
  /** Accessible name (the button shows only the icon). */
  readonly label: string;
  readonly onClick: () => void;
  readonly disabled?: boolean;
  readonly danger?: boolean;
  readonly className?: string;
}

/** Square icon button with a thumb-sized touch target (44 px). */
export function IconButton({ icon, label, onClick, disabled = false, danger = false, className }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className={clsx(
        "grid size-11 shrink-0 place-items-center rounded-xl text-fg-subtle hover:bg-accent-hover disabled:opacity-30",
        danger ? "hover:text-danger" : "hover:text-fg",
        className,
      )}
    >
      <Icon name={icon} size={18} />
    </button>
  );
}
