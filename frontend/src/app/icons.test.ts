// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

/** The favicon and the source of the app icons as text (Vite's `?raw` import). */
const ICONS = import.meta.glob<string>(["../../public/favicon.svg", "../../public/icons/icon.svg"], {
  eager: true,
  query: "?raw",
  import: "default",
});

/** The dumbbell of `lib/ui/Logo.tsx`. */
const DUMBBELL = "M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11";

describe("app icons", () => {
  it("show the Halewise dumbbell, not the old blue bow any more", () => {
    const files = Object.entries(ICONS);
    expect(files).toHaveLength(2);
    for (const [path, svg] of files) {
      expect(svg, path).toContain(DUMBBELL);
      expect(svg, path).not.toContain("#5a95ed");
    }
  });
});
