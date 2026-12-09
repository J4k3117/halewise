// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { openCoach } from "../../lib/chat";
import { Icon } from "../../lib/ui";
import { useLatestReview, usePhotoStatus, useWeek, type CoachReview, type PhotoAssessment } from "./api";
import { Card } from "./Card";
import { formatDay, formatNumber } from "./format";

/** Props of {@link CoachCard}. */
export interface CoachCardProps {
  /** Coach module on: conclusion of the latest weekly review. */
  readonly coach: boolean;
  /** Body module on: latest photo assessment and the photo reminder. */
  readonly body: boolean;
}

/** Days between two rounds of progress photos if the server does not say. */
const PHOTO_INTERVAL_DAYS = 7;

const ACTION =
  "flex h-11 shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-line px-4 text-sm text-fg hover:bg-accent-hover";

/**
 * "Trainer-Fazit": conclusion of the latest weekly review (opens the coach), the latest rough photo assessment
 * (recommendation and body fat range) and whether new progress photos are due. Parts of switched-off modules are
 * left out; without any part the card is hidden.
 */
export function CoachCard({ coach, body }: CoachCardProps) {
  const { t } = useTranslation("home");
  const review = useLatestReview(coach);
  const status = usePhotoStatus(body);
  const assessment = useWeek().data?.photoAssessment ?? null;
  const reviewPart = coach && review.isSuccess ? <Review review={review.data} /> : null;
  const assessmentPart = body && assessment !== null ? <Assessment assessment={assessment} /> : null;
  const photoPart = body && status.data !== undefined ? <PhotoReminder {...status.data} /> : null;
  if (reviewPart === null && assessmentPart === null && photoPart === null) {
    return null;
  }
  return (
    <Card id="home-coach" title={t("coach.title")} icon="bot">
      <div className="flex flex-col gap-4">
        {reviewPart}
        {assessmentPart}
        {photoPart}
      </div>
    </Card>
  );
}

/**
 * Conclusion of the latest weekly review. The button opens the coach window: an unread review opens its session
 * there (and is marked read), otherwise today's chat.
 */
function Review({ review }: { readonly review: CoachReview | null }) {
  const { t } = useTranslation("home");
  if (review === null) {
    return <p className="text-sm text-fg-muted">{t("coach.noReview")}</p>;
  }
  const unread = Boolean(review.sessionId) && !review.readAt;
  const week = Number(review.week.split("-W")[1]);
  return (
    <div className="flex flex-col gap-2" data-testid="home-coach-review">
      <p className="flex items-center gap-2 text-[11px] text-fg-muted">
        <span>{t("coach.review", { week })}</span>
        {unread ? <span className="rounded-full bg-accent px-2 py-0.5 text-on-accent">{t("coach.new")}</span> : null}
      </p>
      <p className="text-sm text-fg">{review.summary}</p>
      {review.sessionId ? (
        <button
          type="button"
          className={ACTION}
          onClick={() => {
            openCoach();
          }}
        >
          <Icon name="messages-square" size={16} />
          {unread ? t("coach.openReview") : t("coach.openCoach")}
        </button>
      ) : null}
    </div>
  );
}

/** A percentage without trailing ",0" (e.g. "18" or "16,5"). */
function percent(value: number, locale: string): string {
  return formatNumber(value, locale, Number.isInteger(value) ? 0 : 1);
}

/** The latest rough photo assessment: recommendation, body fat range and direction. */
function Assessment({ assessment }: { readonly assessment: PhotoAssessment }) {
  const { t, i18n } = useTranslation("home");
  const from = assessment.bodyFatFromPct ?? null;
  const to = assessment.bodyFatToPct ?? null;
  const recommendation = assessment.recommendation ?? null;
  const direction = assessment.direction ?? null;
  const details = [
    from === null || to === null
      ? null
      : t("coach.bodyFat", { from: percent(from, i18n.language), to: percent(to, i18n.language) }),
    direction === null ? null : t(`coach.direction.${direction}`),
  ].filter((part) => part !== null);
  return (
    <div className="flex flex-col gap-1" data-testid="home-coach-assessment">
      <p className="text-[11px] text-fg-muted">
        {t("coach.assessment", { day: formatDay(assessment.day, i18n.language) })}
      </p>
      {recommendation === null ? null : (
        <p className="text-base text-fg">{t(`coach.recommendation.${recommendation}`)}</p>
      )}
      {details.length > 0 ? <p className="text-sm text-fg-muted">{details.join(" · ")}</p> : null}
    </div>
  );
}

/** Props of {@link PhotoReminder} (the photo status of the body API). */
interface PhotoReminderProps {
  readonly due: boolean;
  readonly lastDay?: string | null;
  readonly daysSince?: number | null;
  readonly intervalDays?: number;
}

/** Reminder (or a gentle invitation before the first photo) with a link to the weight page; else when next. */
function PhotoReminder({ due, lastDay, daysSince, intervalDays }: PhotoReminderProps) {
  const { t } = useTranslation("home");
  const since = daysSince ?? null;
  if (!due && since !== null) {
    return (
      <p className="text-xs text-fg-muted" data-testid="home-coach-photo">
        {t("coach.photo.next", { count: Math.max(1, (intervalDays ?? PHOTO_INTERVAL_DAYS) - since) })}
      </p>
    );
  }
  const first = (lastDay ?? null) === null;
  return (
    <div className="flex flex-col gap-2" data-testid="home-coach-photo">
      {first ? (
        <p className="text-sm text-fg">{t("coach.photo.first")}</p>
      ) : (
        <p className="flex items-center gap-1 text-sm text-accent">
          <Icon name="camera" size={14} />
          {t("coach.photo.due", { count: since ?? 0 })}
        </p>
      )}
      <Link to="/weight" className={ACTION}>
        <Icon name="camera" size={16} />
        {first ? t("coach.photo.start") : t("coach.photo.take")}
      </Link>
    </div>
  );
}
