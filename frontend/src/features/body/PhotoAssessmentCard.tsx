// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { ApiError, describeError } from "../../lib/api";
import { Button, Icon, type IconName } from "../../lib/ui";
import { useAssessments, useAssessPhotos, type PhotoAssessment } from "./api";
import { formatDay } from "./format";

/** Props of {@link PhotoAssessmentCard}. */
export interface PhotoAssessmentCardProps {
  /** Day of the newest photo (`YYYY-MM-DD`), `undefined` without photos. */
  readonly lastPhotoDay: string | undefined;
}

const DIRECTION_ICONS: Readonly<Record<PhotoAssessment["richtung"], IconName>> = {
  besser: "circle-check",
  gleich: "minus",
  schlechter: "triangle-alert",
};

/**
 * Rough AI assessment of the progress photos: body fat range, direction compared with about four weeks ago and the
 * recommendation "keep cutting / maintain / bulk / recomp". Deliberately marked as a rough estimate; the button sends
 * the newest photos to the configured model.
 */
export function PhotoAssessmentCard({ lastPhotoDay }: PhotoAssessmentCardProps) {
  const { t, i18n } = useTranslation("body");
  const assessments = useAssessments();
  const assess = useAssessPhotos();
  const latest = assessments.data?.at(-1);
  const outdated = lastPhotoDay !== undefined && (latest === undefined || latest.day < lastPhotoDay);
  const pct = (value: number) => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(value);
  const errorText = (error: unknown) =>
    error instanceof ApiError && error.problem?.code === "llm_unavailable"
      ? t("assessment.noModel")
      : describeError(error, t);

  return (
    <section
      aria-labelledby="assessment-heading"
      className="flex flex-col gap-2 rounded-lg border border-line px-3 py-2"
    >
      <div className="flex items-baseline justify-between gap-2">
        <h3 id="assessment-heading" className="text-xs text-fg-muted">
          {t("assessment.title")}
        </h3>
        <span className="text-[11px] text-fg-faint">{t("assessment.rough")}</span>
      </div>

      {latest === undefined ? (
        <p className="text-sm text-fg-muted">{t("assessment.none")}</p>
      ) : (
        <div className="flex flex-col gap-1" data-testid="assessment">
          <p className="text-base text-accent">{t(`assessment.recommendation.${latest.empfehlung}`)}</p>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-fg">
            <span>{t("assessment.bodyFat", { from: pct(latest.kfaVon), to: pct(latest.kfaBis) })}</span>
            {latest.referenceDay === null || latest.referenceDay === undefined ? null : (
              <span className="flex items-center gap-1 text-fg-muted">
                <Icon name={DIRECTION_ICONS[latest.richtung]} size={14} />
                {t(`assessment.direction.${latest.richtung}`)}
              </span>
            )}
          </p>
          {latest.begruendung === "" ? null : <p className="text-sm text-fg-muted">{latest.begruendung}</p>}
          <p className="text-[11px] text-fg-subtle">
            {latest.referenceDay === null || latest.referenceDay === undefined
              ? t("assessment.first", { day: formatDay(latest.day, i18n.language) })
              : t("assessment.compared", {
                  day: formatDay(latest.day, i18n.language),
                  reference: formatDay(latest.referenceDay, i18n.language),
                })}
          </p>
        </div>
      )}

      <div>
        <Button
          variant={outdated ? "primary" : "secondary"}
          disabled={lastPhotoDay === undefined || assess.isPending}
          onClick={() => {
            assess.mutate();
          }}
        >
          <Icon
            name={assess.isPending ? "loader-circle" : "bot"}
            size={14}
            className={assess.isPending ? "animate-spin" : undefined}
          />
          {assess.isPending
            ? t("assessment.running")
            : latest === undefined
              ? t("assessment.start")
              : t("assessment.again")}
        </Button>
      </div>
      {assess.isError ? (
        <p role="alert" className="text-xs text-danger">
          {errorText(assess.error)}
        </p>
      ) : null}
      <p className="flex items-start gap-1 text-[11px] text-fg-faint">
        <Icon name="info" size={11} className="mt-0.5 shrink-0" />
        {t("assessment.privacy")}
      </p>
    </section>
  );
}
