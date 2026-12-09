// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

import { builtAt, formatBuild, useBuildInfo } from "./buildInfo";

/** Props of {@link BuildLabel}. */
export interface BuildLabelProps {
  /** Extra classes (size, colour, spacing). */
  readonly className?: string;
  /** Also show the build time after the label. */
  readonly withDate?: boolean;
  /** Visible prefix, e.g. "Version"; without one, screen readers still hear "Version". */
  readonly prefix?: string;
}

/**
 * Small version label: `dev · fcc2af7`, or `lokal` when the backend runs without build information.
 * Renders nothing while the health check loads or fails.
 */
export function BuildLabel({ className, withDate = false, prefix }: BuildLabelProps) {
  const { t, i18n } = useTranslation("common");
  const build = useBuildInfo();
  if (build === undefined) {
    return null;
  }
  const label = formatBuild(build) ?? t("build.local");
  const time = builtAt(build);
  const date =
    time === null
      ? null
      : new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" }).format(time);
  const details = [
    build.commit ? t("build.commit", { commit: build.commit }) : null,
    date === null ? null : t("build.builtAt", { date }),
  ].filter((line): line is string => line !== null);
  return (
    <span
      data-testid="build-label"
      title={details.length > 0 ? details.join("\n") : undefined}
      className={clsx("font-mono", className)}
    >
      {prefix === undefined ? <span className="sr-only">{t("build.version")} </span> : `${prefix}: `}
      {label}
      {withDate && date !== null ? ` · ${t("build.builtAt", { date })}` : null}
    </span>
  );
}
