// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";

/** One tab of {@link Tabs}. */
export interface TabItem<T extends string> {
  readonly id: T;
  readonly label: string;
}

/** Props of {@link Tabs}. */
export interface TabsProps<T extends string> {
  /** Accessible name of the tab list. */
  readonly label: string;
  readonly items: readonly TabItem<T>[];
  readonly value: T;
  readonly onChange: (id: T) => void;
  readonly className?: string;
}

/** Segmented control (pill buttons) for switching views, e.g. "Tag / Woche" or muscle groups. */
export function Tabs<T extends string>({ label, items, value, onChange, className }: TabsProps<T>) {
  return (
    <div role="tablist" aria-label={label} className={clsx("flex flex-wrap gap-1", className)}>
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          role="tab"
          aria-selected={item.id === value}
          onClick={() => {
            onChange(item.id);
          }}
          className="rounded-md px-2.5 py-1 text-xs text-fg-muted transition-colors hover:bg-accent-hover aria-selected:bg-accent-active aria-selected:text-fg"
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
