// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { useRouteError } from "react-router";

import { Button } from "../../lib/ui/Button";
import { PagePlaceholder } from "../../lib/ui/PagePlaceholder";

/**
 * Error boundary of the pages: a page failed to render or its chunk could not be loaded
 * (typically after Halewise was updated while the tab stayed open). The sidebar stays usable.
 */
export function RouteErrorPage() {
  const { t } = useTranslation("app");
  const error = useRouteError();
  const detail = error instanceof Error ? error.message : null;
  return (
    <PagePlaceholder icon="triangle-alert" title={t("routeError.title")} description={t("routeError.description")}>
      {detail === null ? null : <p className="mt-4 max-w-md font-mono text-[11px] text-fg-subtle">{detail}</p>}
      <Button
        className="mt-6"
        onClick={() => {
          window.location.reload();
        }}
      >
        {t("routeError.reload")}
      </Button>
    </PagePlaceholder>
  );
}
