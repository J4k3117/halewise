// SPDX-License-Identifier: AGPL-3.0-only

import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "./Icon";
import type { IconName } from "./icons";
import { PageLayout } from "./PageLayout";

/** Props of {@link PagePlaceholder}. */
export interface PagePlaceholderProps {
  readonly icon: IconName;
  readonly title: string;
  /** One or two sentences: what the page will offer. */
  readonly description: string;
  /** GitHub issue that builds the page, e.g. "#12". */
  readonly issue?: string;
  readonly children?: ReactNode;
}

/** Friendly placeholder for pages that a later issue fills in. */
export function PagePlaceholder({ icon, title, description, issue, children }: PagePlaceholderProps) {
  const { t } = useTranslation("common");
  return (
    <PageLayout title={title}>
      <section className="mx-auto flex max-w-content flex-col items-center px-6 py-24 text-center">
        <span className="mb-5 grid size-12 place-items-center rounded-2xl bg-accent-active text-accent">
          <Icon name={icon} size={24} />
        </span>
        <h2 className="text-lg text-fg">{title}</h2>
        <p className="mt-2 max-w-md text-sm leading-relaxed text-fg-muted">{description}</p>
        {issue === undefined ? null : (
          <p className="mt-6 rounded-full border border-line px-3 py-1 text-[11px] text-fg-subtle">
            {t("placeholder.comingSoon", { issue })}
          </p>
        )}
        {children}
      </section>
    </PageLayout>
  );
}
