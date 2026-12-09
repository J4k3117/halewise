// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { PagePlaceholder } from "../../lib/ui/PagePlaceholder";

/** Shown for addresses that no feature declares. */
export function NotFoundPage() {
  const { t } = useTranslation("app");
  return (
    <PagePlaceholder icon="flag" title={t("notFound.title")} description={t("notFound.description")}>
      <Link to="/" className="mt-6 text-sm text-accent underline underline-offset-2">
        {t("notFound.home")}
      </Link>
    </PagePlaceholder>
  );
}
