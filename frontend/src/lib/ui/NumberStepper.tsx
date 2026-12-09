// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "./Icon";

/** Props of {@link NumberStepper}. */
export interface NumberStepperProps {
  /** Accessible name, e.g. "Gewicht". */
  readonly label: string;
  readonly value: number;
  readonly onChange: (value: number) => void;
  /** Amount added or removed per tap (default 1). */
  readonly step?: number;
  readonly min?: number;
  readonly max?: number;
  /** Unit shown after the value, e.g. "kg". */
  readonly unit?: string;
  /** Number of decimals shown and accepted (default: from `step`). */
  readonly decimals?: number;
  /** BCP 47 locale for the decimal separator (default: the UI language). */
  readonly locale?: string;
  /** Show the label above the control (default: screen readers only). */
  readonly showLabel?: boolean;
  readonly className?: string;
}

function decimalsOf(step: number): number {
  const text = String(step);
  return text.includes(".") ? (text.split(".")[1]?.length ?? 0) : 0;
}

function clamp(value: number, min: number | undefined, max: number | undefined): number {
  return Math.min(max ?? Number.POSITIVE_INFINITY, Math.max(min ?? Number.NEGATIVE_INFINITY, value));
}

/**
 * Big −/+ buttons around a number field – made for thumbs in the gym. Typing accepts a decimal comma or point;
 * the value is committed on blur or Enter.
 */
export function NumberStepper({
  label,
  value,
  onChange,
  step = 1,
  min = 0,
  max,
  unit,
  decimals,
  locale,
  showLabel = false,
  className,
}: NumberStepperProps) {
  const id = useId();
  const { i18n } = useTranslation();
  const places = decimals ?? decimalsOf(step);
  const format = (number: number) =>
    new Intl.NumberFormat(locale ?? i18n.language, { maximumFractionDigits: places, useGrouping: false }).format(
      number,
    );
  // what the user is typing; `null` shows the formatted value
  const [draft, setDraft] = useState<string | null>(null);

  const commit = (raw: string) => {
    setDraft(null);
    const parsed = Number(raw.trim().replace(",", "."));
    if (raw.trim() === "" || !Number.isFinite(parsed)) {
      return;
    }
    const next = clamp(Number(parsed.toFixed(places)), min, max);
    if (next !== value) {
      onChange(next);
    }
  };
  const bump = (direction: 1 | -1) => {
    onChange(clamp(Number((value + direction * step).toFixed(places)), min, max));
  };

  return (
    <div className={clsx("flex flex-col gap-1", className)}>
      <label htmlFor={id} className={showLabel ? "text-[11px] text-fg-muted" : "sr-only"}>
        {label}
      </label>
      <div className="flex items-center gap-1">
        <button
          type="button"
          aria-label={`${label} −${format(step)}`}
          onClick={() => {
            bump(-1);
          }}
          disabled={value <= min}
          className="grid size-11 place-items-center rounded-xl border border-line bg-panel text-fg active:bg-accent-active disabled:opacity-40"
        >
          <Icon name="minus" size={18} />
        </button>
        <div className="flex min-w-0 flex-1 items-baseline justify-center gap-1">
          <input
            id={id}
            inputMode="decimal"
            autoComplete="off"
            value={draft ?? format(value)}
            onChange={(event) => {
              setDraft(event.target.value);
            }}
            onBlur={(event) => {
              commit(event.target.value);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                commit(event.currentTarget.value);
              }
            }}
            className="h-11 w-full min-w-0 rounded-lg bg-transparent text-center text-xl text-fg focus:bg-panel"
          />
          {unit === undefined ? null : <span className="text-xs text-fg-muted">{unit}</span>}
        </div>
        <button
          type="button"
          aria-label={`${label} +${format(step)}`}
          onClick={() => {
            bump(1);
          }}
          disabled={max !== undefined && value >= max}
          className="grid size-11 place-items-center rounded-xl border border-line bg-panel text-fg active:bg-accent-active disabled:opacity-40"
        >
          <Icon name="plus" size={18} />
        </button>
      </div>
    </div>
  );
}
