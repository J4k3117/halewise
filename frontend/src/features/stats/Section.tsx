// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import type { ReactNode } from "react";

/** Props of {@link Section}. */
export interface SectionProps {
  /** Id of the heading (the section is labelled by it). */
  readonly id: string;
  readonly title: string;
  /** Short explanation below the content. */
  readonly hint?: ReactNode;
  /** Controls right of the title (e.g. a picker). */
  readonly actions?: ReactNode;
  /**
   * Without panel background: for the heatmap, whose sticky row names use the page background.
   */
  readonly plain?: boolean;
  readonly children: ReactNode;
}

/** A block of the statistics page: heading, chart or list, optional hint. */
export function Section({ id, title, hint, actions, plain = false, children }: SectionProps) {
  return (
    <section
      aria-labelledby={id}
      className={clsx("flex flex-col gap-3 rounded-2xl border border-line p-4", !plain && "bg-panel")}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={id} className="text-sm text-fg">
          {title}
        </h2>
        {actions}
      </div>
      {children}
      {hint === undefined ? null : <p className="text-[11px] text-fg-subtle">{hint}</p>}
    </section>
  );
}

/** One key figure. */
export interface Tile {
  readonly key: string;
  readonly label: string;
  /** Formatted value; `null` shows a dash. */
  readonly value: string | null;
  /** Small text below, e.g. a comparison. */
  readonly sub?: string;
}

/** Row of key figures (two columns on a phone, four from `sm`). */
export function Tiles({ label, tiles }: { readonly label: string; readonly tiles: readonly Tile[] }) {
  return (
    <ul aria-label={label} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {tiles.map((tile) => (
        <li key={tile.key} className="flex flex-col gap-0.5 rounded-xl border border-line bg-panel p-3">
          <span className="text-[11px] text-fg-muted">{tile.label}</span>
          <span className="text-lg text-fg">{tile.value ?? "–"}</span>
          {tile.sub === undefined ? null : <span className="text-[11px] text-fg-faint">{tile.sub}</span>}
        </li>
      ))}
    </ul>
  );
}
