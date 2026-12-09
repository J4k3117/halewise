// SPDX-License-Identifier: AGPL-3.0-only

import type { LucideProps } from "lucide-react";

import { ICONS, type IconName } from "./icons";

/** Props of {@link Icon}. */
export interface IconProps extends Omit<LucideProps, "ref"> {
  /** Lucide icon name from the curated {@link ICONS} map. */
  readonly name: IconName;
}

/**
 * Renders a Lucide icon by name. Decorative by default (`aria-hidden`); pass `aria-label`
 * to make it meaningful for screen readers.
 */
export function Icon({ name, size = 16, strokeWidth = 1.75, ...props }: IconProps) {
  const Component = ICONS[name];
  return <Component size={size} strokeWidth={strokeWidth} {...props} />;
}
