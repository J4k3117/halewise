// SPDX-License-Identifier: AGPL-3.0-only

import { useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";

import { openCoach } from "../../lib/chat";
import { Button, Icon } from "../../lib/ui";
import { useStartRoutine, type Today } from "./api";
import { Card } from "./Card";
import { formatNumber } from "./format";

/** Props of {@link TodayCard}. */
export interface TodayCardProps {
  readonly today: Today;
  /** Training module on: next routine with start/continue. */
  readonly training: boolean;
  /** Nutrition module on: what is left today and the quick food entry. */
  readonly nutrition: boolean;
  /** Coach module on: the quick food entry goes to the coach. */
  readonly coach: boolean;
}

/** "Heute dran": next routine (start or continue), kcal and protein left today, quick food entry. */
export function TodayCard({ today, training, nutrition, coach }: TodayCardProps) {
  const { t } = useTranslation("home");
  return (
    <Card id="home-today" title={t("today.title")} icon="calendar">
      <div className="flex flex-col gap-4">
        {training ? <NextWorkout today={today} /> : null}
        {nutrition ? <FoodLeft today={today} coach={coach} /> : null}
      </div>
    </Card>
  );
}

const BIG_BUTTON = "h-12 shrink-0 px-5 text-base";

/** The open workout (continue) or the next routine of the active plan (start). */
function NextWorkout({ today }: { readonly today: Today }) {
  const { t } = useTranslation("home");
  const navigate = useNavigate();
  const start = useStartRoutine();
  const open = today.openWorkout ?? null;
  const next = today.nextRoutine ?? null;

  function goTo(workoutId: string) {
    void navigate(`/training/workout/${workoutId}`);
  }

  if (open !== null) {
    return (
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] text-fg-muted">{t("today.running")}</p>
          <p className="truncate text-base text-fg">{open.name}</p>
        </div>
        <Button
          variant="primary"
          size="md"
          className={BIG_BUTTON}
          onClick={() => {
            goTo(open.id);
          }}
        >
          <Icon name="play" size={18} />
          {t("today.continue")}
        </Button>
      </div>
    );
  }
  if (next === null) {
    return (
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-fg-muted">{t("today.noPlan")}</p>
        <Link
          to="/training"
          className="flex h-12 shrink-0 items-center rounded-lg border border-line px-4 text-sm text-fg hover:bg-accent-hover"
        >
          {t("today.toTraining")}
        </Link>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] text-fg-muted">{next.planName ?? t("today.nextRoutine")}</p>
          <p className="truncate text-base text-fg">{next.name}</p>
        </div>
        <Button
          variant="primary"
          size="md"
          className={BIG_BUTTON}
          disabled={start.isPending}
          onClick={() => {
            start.mutate(next.id, {
              onSuccess: (workout) => {
                goTo(workout.id);
              },
            });
          }}
        >
          <Icon name="play" size={18} />
          {t("today.start")}
        </Button>
      </div>
      {start.isError ? (
        <p role="alert" className="text-xs text-danger">
          {t("today.startFailed")}
        </p>
      ) : null}
    </div>
  );
}

/** kcal and protein left today, plus the quick food entry. */
function FoodLeft({ today, coach }: { readonly today: Today; readonly coach: boolean }) {
  const { t, i18n } = useTranslation("home");
  const [text, setText] = useState("");
  const values = [
    { key: "kcal", unit: "kcal", left: today.kcal.budget - today.kcal.eaten },
    { key: "protein", unit: "g", left: today.protein.budget - today.protein.eaten },
  ] as const;

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const food = text.trim();
    if (food === "") {
      return;
    }
    openCoach({ message: t("today.food.message", { food }) });
    setText("");
  }

  return (
    <div className="flex flex-col gap-3 border-t border-line pt-4 first:border-t-0 first:pt-0">
      <dl className="grid grid-cols-2 gap-3">
        {values.map(({ key, unit, left }) => (
          <div key={key} className="rounded-xl bg-main px-3 py-2" data-testid={`home-left-${key}`}>
            <dt className="text-[11px] text-fg-muted">{t(`today.left.${key}`)}</dt>
            <dd className={left < 0 ? "text-lg text-danger" : "text-lg text-fg"}>
              {left < 0
                ? t("today.over", { value: formatNumber(-left, i18n.language), unit })
                : `${formatNumber(left, i18n.language)} ${unit}`}
            </dd>
          </div>
        ))}
      </dl>
      <div className="flex items-center gap-2">
        {coach ? (
          <form onSubmit={submit} className="flex min-w-0 flex-1 items-center gap-2">
            <input
              type="text"
              value={text}
              onChange={(event) => {
                setText(event.target.value);
              }}
              aria-label={t("today.food.label")}
              placeholder={t("today.food.placeholder")}
              className="h-12 min-w-0 flex-1 rounded-lg border border-line bg-main px-3 text-base text-fg placeholder:text-fg-faint focus:border-accent focus:outline-none"
            />
            <Button
              type="submit"
              variant="secondary"
              size="md"
              className="h-12 w-12 shrink-0 px-0"
              aria-label={t("today.food.send")}
              disabled={text.trim() === ""}
            >
              <Icon name="plus" size={20} />
            </Button>
          </form>
        ) : (
          <Link
            to="/nutrition"
            className="flex h-12 flex-1 items-center justify-center gap-2 rounded-lg border border-line text-sm text-fg hover:bg-accent-hover"
          >
            <Icon name="utensils" size={18} />
            {t("today.food.diary")}
          </Link>
        )}
        <Link
          to="/nutrition?scan=1"
          aria-label={t("today.food.scan")}
          className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-line text-fg hover:bg-accent-hover"
        >
          <Icon name="scan-barcode" size={20} />
        </Link>
      </div>
    </div>
  );
}
