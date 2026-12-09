// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { PagePlaceholder } from "../../lib/ui/PagePlaceholder";

/** Shown instead of a page whose module is switched off. */
export function UnavailablePage() {
  const { t } = useTranslation("app");
  return (
    <PagePlaceholder icon="flag" title={t("unavailable.title")} description={t("unavailable.description")}>
      <Link to="/settings" className="mt-6 text-sm text-accent underline underline-offset-2">
        {t("unavailable.modules")}
      </Link>
    </PagePlaceholder>
  );
}
