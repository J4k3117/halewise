// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { Button, Icon } from "../../lib/ui";
import { formatDay, parseDay, shiftDay } from "./format";

/** Props of {@link DayNav}. */
export interface DayNavProps {
  /** Shown day (`YYYY-MM-DD`). */
  readonly day: string;
  /** The user's today (`YYYY-MM-DD`). */
  readonly today: string;
  readonly onChange: (day: string) => void;
}

/** Previous/next day, a calendar field and "Heute". */
export function DayNav({ day, today, onChange }: DayNavProps) {
  const { t, i18n } = useTranslation("nutrition");
  const arrow = "grid size-10 place-items-center rounded-lg border border-line text-fg hover:bg-accent-hover";
  return (
    <nav aria-label={t("day.pick")} className="flex items-center gap-2">
      <button
        type="button"
        aria-label={t("day.previous")}
        onClick={() => {
          onChange(shiftDay(day, -1));
        }}
        className={arrow}
      >
        <Icon name="chevron-left" size={18} />
      </button>
      <label className="relative flex min-w-0 flex-1 items-center justify-center gap-2 rounded-lg border border-line px-3 py-2 text-sm text-fg">
        <Icon name="calendar" size={16} className="text-fg-muted" />
        <span data-testid="current-day">{formatDay(day, i18n.language)}</span>
        <input
          type="date"
          aria-label={t("day.pick")}
          value={day}
          onChange={(event) => {
            if (parseDay(event.target.value) !== null) {
              onChange(event.target.value);
            }
          }}
          className="absolute inset-0 cursor-pointer opacity-0"
        />
      </label>
      <button
        type="button"
        aria-label={t("day.next")}
        onClick={() => {
          onChange(shiftDay(day, 1));
        }}
        className={arrow}
      >
        <Icon name="chevron-right" size={18} />
      </button>
      <Button
        size="md"
        disabled={day === today}
        onClick={() => {
          onChange(today);
        }}
      >
        {t("day.today")}
      </Button>
    </nav>
  );
}
