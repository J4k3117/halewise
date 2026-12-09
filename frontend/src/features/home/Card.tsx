// SPDX-License-Identifier: AGPL-3.0-only

import type { ReactNode } from "react";
import { Link } from "react-router";

import { Icon, type IconName } from "../../lib/ui";

/** Props of {@link Card}. */
export interface CardProps {
  /** Id of the heading (the section is labelled by it). */
  readonly id: string;
  readonly title: string;
  readonly icon: IconName;
  /** Optional link in the header, e.g. to the weight page. */
  readonly link?: { readonly to: string; readonly label: string };
  readonly children: ReactNode;
}

/** A card of the start page: panel with an icon heading and an optional "more" link. */
export function Card({ id, title, icon, link, children }: CardProps) {
  return (
    <section aria-labelledby={id} className="rounded-2xl border border-line bg-panel p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 id={id} className="flex items-center gap-2 text-xs text-fg-muted">
          <Icon name={icon} size={14} />
          <span>{title}</span>
        </h3>
        {link === undefined ? null : (
          <Link
            to={link.to}
            aria-label={link.label}
            className="-m-2 flex h-10 w-10 items-center justify-center rounded-lg text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="chevron-right" size={18} />
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}
