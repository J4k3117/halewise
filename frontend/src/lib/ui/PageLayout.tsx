// SPDX-License-Identifier: AGPL-3.0-only

import type { ReactNode } from "react";

import { PageHeader } from "./PageHeader";

/** Props of {@link PageLayout}. */
export interface PageLayoutProps {
  /** Page title for the top bar. */
  readonly title: string;
  readonly children: ReactNode;
  /** Optional controls at the right end of the top bar. */
  readonly actions?: ReactNode;
  /** Optional path one level up (back arrow in the top bar). */
  readonly backTo?: string;
}

/**
 * Standard page frame: slim top bar with the title and a scrollable content area. The content area keeps room at
 * the bottom for the floating coach button, so the last row can be scrolled above it.
 */
export function PageLayout({ title, children, actions, backTo }: PageLayoutProps) {
  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader title={title} actions={actions} backTo={backTo} />
      <div data-page-scroll className="min-h-0 flex-1 overflow-y-auto pb-[calc(5rem+env(safe-area-inset-bottom))]">
        {children}
      </div>
    </div>
  );
}
