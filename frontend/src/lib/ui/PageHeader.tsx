// SPDX-License-Identifier: AGPL-3.0-only

import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Icon } from "./Icon";

/** Props of {@link PageHeader}. */
export interface PageHeaderProps {
  /** Title, shown small and centred (like "New Chat" in the reference). */
  readonly title: string;
  /** Optional controls at the right end. */
  readonly actions?: ReactNode;
  /** Optional path one level up; shows a back arrow at the left end (next to the sidebar button). */
  readonly backTo?: string;
}

/**
 * Slim top bar of a page: an optional back arrow, the title in the middle, controls at the right end.
 *
 * Title and controls share the row (no overlay): on narrow screens the title gives way and is truncated
 * instead of being covered by the buttons (UX-10). The left padding keeps room for the sidebar button.
 */
export function PageHeader({ title, actions, backTo }: PageHeaderProps) {
  const { t } = useTranslation("common");
  return (
    <header className="flex h-10 shrink-0 items-center gap-2 pr-3 pl-12 text-[11px] text-fg-muted">
      <div className="flex min-w-0 flex-1 basis-0 items-center">
        {backTo === undefined ? null : (
          <Link
            to={backTo}
            aria-label={t("back")}
            title={t("back")}
            className="-my-0.5 grid size-11 place-items-center rounded-md text-fg-muted transition-colors hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="chevron-left" size={20} />
          </Link>
        )}
      </div>
      <h1 className="min-w-0 truncate text-center">{title}</h1>
      <div className="flex min-w-max flex-1 basis-0 items-center justify-end gap-1">{actions}</div>
    </header>
  );
}
