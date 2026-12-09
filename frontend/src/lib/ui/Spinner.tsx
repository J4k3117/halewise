// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";

import { Icon } from "./Icon";

/** Props of {@link Spinner}. */
export interface SpinnerProps {
  /** Accessible text announced while loading. */
  readonly label: string;
  readonly size?: number;
  readonly className?: string;
}

/** Rotating loading indicator with an accessible label. */
export function Spinner({ label, size = 16, className }: SpinnerProps) {
  return (
    <span role="status" className={clsx("inline-flex items-center gap-2", className)}>
      <Icon name="loader-circle" size={size} className="animate-spin text-accent" />
      <span className="sr-only">{label}</span>
    </span>
  );
}
