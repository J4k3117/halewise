// SPDX-License-Identifier: AGPL-3.0-only

/** Props of {@link Logo}. */
export interface LogoProps {
  readonly className?: string;
  /** Accessible name; without it the logo is decorative. */
  readonly title?: string;
}

/**
 * Halewise logo: a dumbbell.
 * Uses `currentColor`, so colour it with a text colour class (usually `text-accent`).
 */
export function Logo({ className, title }: LogoProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      role={title === undefined ? undefined : "img"}
      aria-hidden={title === undefined ? true : undefined}
    >
      {title === undefined ? null : <title>{title}</title>}
      <path d="M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11" />
    </svg>
  );
}
