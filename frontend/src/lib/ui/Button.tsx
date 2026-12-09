// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import type { ButtonHTMLAttributes } from "react";

/** Visual style of a {@link Button}. */
export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

/** Props of {@link Button}. */
export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  readonly variant?: ButtonVariant;
  readonly size?: "sm" | "md";
}

const VARIANTS: Record<ButtonVariant, string> = {
  primary: "bg-accent text-on-accent hover:brightness-110 disabled:brightness-100",
  secondary: "border border-line text-fg hover:bg-accent-hover",
  ghost: "text-fg-muted hover:bg-accent-hover hover:text-fg",
  danger: "border border-danger text-danger hover:bg-danger/10",
};

/** Button with the design tokens applied. Defaults to `type="button"`. */
export function Button({ variant = "secondary", size = "sm", className, type = "button", ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={clsx(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-40",
        size === "sm" ? "h-7 px-3 text-xs" : "h-9 px-4 text-sm",
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}
