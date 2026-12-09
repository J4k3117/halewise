// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

import { defaultValueFormatter, type ValueFormatter } from "./theme";

/** Status of a heatmap cell: below, inside or above the target range. */
export type HeatStatus = "low" | "ok" | "high";

/** One cell (one row in one column); `value: null` = no data. */
export interface HeatCell {
  readonly value: number | null;
  /** Status colour; `null` = neutral (e.g. no target for this row). */
  readonly status: HeatStatus | null;
}

/** One row, e.g. a muscle group; `cells` follow the order of the columns. */
export interface HeatRow {
  readonly id: string;
  readonly label: string;
  readonly cells: readonly HeatCell[];
}

/** One column, e.g. a week. */
export interface HeatColumn {
  readonly id: string;
  /** Short head text, e.g. "KW 46" or "10.11.". */
  readonly label: string;
}

/** Props of {@link StatusHeatmap}. */
export interface StatusHeatmapProps {
  /** Accessible name (table caption), e.g. "Sets per muscle group and week". */
  readonly label: string;
  readonly rows: readonly HeatRow[];
  readonly columns: readonly HeatColumn[];
  /** Number format of the cell values (default: up to one decimal). */
  readonly formatValue?: ValueFormatter;
  /** Print the value inside each cell (default: with up to 12 columns). */
  readonly showValues?: boolean;
  /** Show the colour legend below (default on). */
  readonly legend?: boolean;
  /** Text when there are no rows or columns. */
  readonly emptyText?: string;
  readonly className?: string;
}

const CELL: Readonly<Record<HeatStatus, string>> = {
  low: "bg-warning/35",
  ok: "bg-success/35",
  high: "bg-danger/40",
};
const SWATCH: Readonly<Record<HeatStatus, string>> = {
  low: "bg-warning",
  ok: "bg-success",
  high: "bg-danger",
};
const STATUSES: readonly HeatStatus[] = ["low", "ok", "high"];

/**
 * Grid of rows × columns (e.g. muscle group × week), each cell coloured by its status: yellow too little, green in
 * range, red too much. A real table, so screen readers read row and column; each cell also names value and status.
 * Many columns scroll sideways while the row names stay visible.
 */
export function StatusHeatmap({
  label,
  rows,
  columns,
  formatValue,
  showValues,
  legend = true,
  emptyText,
  className,
}: StatusHeatmapProps) {
  const { t, i18n } = useTranslation("common");
  const format = formatValue ?? defaultValueFormatter(i18n.language);
  const values = showValues ?? columns.length <= 12;

  if (rows.length === 0 || columns.length === 0) {
    return (
      <figure aria-label={label} className={clsx("w-full", className)}>
        <div className="flex h-24 items-center justify-center rounded-lg border border-dashed border-line px-4 text-center text-sm text-fg-muted">
          {emptyText ?? t("charts.empty")}
        </div>
      </figure>
    );
  }

  return (
    <figure aria-label={label} className={clsx("flex w-full flex-col gap-2", className)}>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0.5 text-[11px]">
          <caption className="sr-only">{label}</caption>
          <thead>
            <tr>
              <td className="sticky left-0 bg-main" />
              {columns.map((column) => (
                <th key={column.id} scope="col" className="min-w-6 px-0.5 pb-1 text-center font-normal text-fg-subtle">
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <th
                  scope="row"
                  className="sticky left-0 max-w-28 truncate bg-main pr-2 text-left font-normal text-fg-muted"
                >
                  {row.label}
                </th>
                {columns.map((column, index) => {
                  const cell = row.cells[index] ?? { value: null, status: null };
                  const text = cellText(cell, format, t);
                  return (
                    <td
                      key={column.id}
                      aria-label={`${row.label}, ${column.label}: ${text}`}
                      title={`${row.label}, ${column.label}: ${text}`}
                      data-status={cell.status ?? "none"}
                      className={clsx(
                        "h-7 min-w-6 rounded text-center text-fg",
                        cell.value === null ? "bg-surface/60" : cell.status === null ? "bg-surface" : CELL[cell.status],
                      )}
                    >
                      {values && cell.value !== null ? <span aria-hidden="true">{format(cell.value)}</span> : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {legend ? (
        <ul aria-label={t("charts.legend")} className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-fg-muted">
          {STATUSES.map((status) => (
            <li key={status} className="flex items-center gap-1.5">
              <span className={clsx("size-2.5 rounded-sm", SWATCH[status])} aria-hidden="true" />
              {t(`charts.status.${status}`)}
            </li>
          ))}
        </ul>
      ) : null}
    </figure>
  );
}

/** "14 – im Ziel", "14", or "keine Daten". */
function cellText(cell: HeatCell, format: ValueFormatter, t: (key: string) => string): string {
  if (cell.value === null) {
    return t("charts.noValue");
  }
  const value = format(cell.value);
  return cell.status === null ? value : `${value} – ${t(`charts.status.${cell.status}`)}`;
}
