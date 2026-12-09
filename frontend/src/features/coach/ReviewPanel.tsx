// SPDX-License-Identifier: AGPL-3.0-only

import { useId } from "react";
import { useTranslation } from "react-i18next";

import { describeError } from "../../lib/api";
import { Button, Spinner } from "../../lib/ui";
import {
  useCreateReview,
  useReviewSettings,
  useUpdateReviewSettings,
  type CoachReview,
  type ReviewSettings,
} from "./api";

/** Weekdays in the backend's numbering (0 = Monday … 6 = Sunday). */
const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;

/** Props of {@link ReviewPanel}. */
export interface ReviewPanelProps {
  /** Called with the new review so the window can open its session. */
  readonly onCreated: (review: CoachReview) => void;
}

/**
 * Weekly review in the history view: when the coach writes it (on/off, weekday, time; saved on change) and a
 * button to let him write it right now.
 */
export function ReviewPanel({ onCreated }: ReviewPanelProps) {
  const { t } = useTranslation("coach");
  const settings = useReviewSettings();
  const update = useUpdateReviewSettings();
  const create = useCreateReview();
  const enabledId = useId();
  const weekdayId = useId();
  const timeId = useId();
  const current = update.isPending ? update.variables : settings.data;

  function save(change: Partial<ReviewSettings>) {
    if (current !== undefined) {
      update.mutate({ ...current, ...change });
    }
  }

  return (
    <section aria-label={t("review.title")} className="flex flex-col gap-2 rounded-xl border border-line p-3">
      <h3 className="text-xs text-fg-muted">{t("review.title")}</h3>
      {current === undefined ? (
        <Spinner label={t("common:loading")} />
      ) : (
        <div className="flex flex-wrap items-center gap-3 text-sm text-fg">
          <label htmlFor={enabledId} className="flex items-center gap-2">
            <input
              id={enabledId}
              type="checkbox"
              checked={current.enabled}
              onChange={(event) => {
                save({ enabled: event.target.checked });
              }}
              className="size-4 accent-accent"
            />
            {t("review.enabled")}
          </label>
          <label htmlFor={weekdayId} className="sr-only">
            {t("review.weekday")}
          </label>
          <select
            id={weekdayId}
            value={current.weekday}
            disabled={!current.enabled}
            onChange={(event) => {
              save({ weekday: Number(event.target.value) });
            }}
            className="h-9 rounded-lg border border-line bg-panel px-2 text-sm text-fg disabled:opacity-50"
          >
            {WEEKDAYS.map((day) => (
              <option key={day} value={day}>
                {t(`review.weekdays.${String(day)}`)}
              </option>
            ))}
          </select>
          <label htmlFor={timeId} className="sr-only">
            {t("review.time")}
          </label>
          <input
            id={timeId}
            type="time"
            value={current.time}
            disabled={!current.enabled}
            onChange={(event) => {
              if (/^\d{2}:\d{2}$/.test(event.target.value)) {
                save({ time: event.target.value });
              }
            }}
            className="h-9 rounded-lg border border-line bg-panel px-2 text-sm text-fg disabled:opacity-50"
          />
        </div>
      )}
      <p className="text-xs text-fg-muted">{t("review.hint")}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          disabled={create.isPending}
          onClick={() => {
            create.mutate(undefined, { onSuccess: onCreated });
          }}
        >
          {create.isPending ? t("review.creating") : t("review.create")}
        </Button>
        {create.isPending ? <Spinner label={t("review.creating")} size={14} /> : null}
      </div>
      {create.error === null ? null : (
        <p role="alert" className="text-sm text-danger">
          {describeError(create.error, t)}
        </p>
      )}
      {update.error === null ? null : (
        <p role="alert" className="text-sm text-danger">
          {describeError(update.error, t)}
        </p>
      )}
    </section>
  );
}
