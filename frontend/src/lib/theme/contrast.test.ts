// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

import css from "./themes.css?raw";
import { THEME_PRESETS } from "./presets";

type Rgb = readonly [number, number, number];

/** sRGB (0–1) of `#rrggbb` or `oklch(L C H)`. */
function parseColor(value: string): Rgb {
  const hex = /^#([0-9a-f]{6})$/i.exec(value.trim());
  if (hex !== null) {
    const digits = hex[1] ?? "000000";
    return [0, 2, 4].map((offset) => Number.parseInt(digits.slice(offset, offset + 2), 16) / 255) as unknown as Rgb;
  }
  const oklch = /^oklch\(([\d.]+)\s+([\d.]+)\s+([\d.]+)\)$/.exec(value.trim());
  if (oklch === null) {
    throw new Error(`unsupported colour ${value}`);
  }
  const [lightness, chroma, hue] = oklch.slice(1).map(Number) as [number, number, number];
  const a = chroma * Math.cos((hue * Math.PI) / 180);
  const b = chroma * Math.sin((hue * Math.PI) / 180);
  const l = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (lightness - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const linear = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
  return linear.map((x) => {
    const v = Math.min(1, Math.max(0, x));
    return v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055;
  }) as unknown as Rgb;
}

function luminance([r, g, b]: Rgb): number {
  const lin = (x: number) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

function contrast(a: Rgb, b: Rgb): number {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

/** `color-mix(… X p%, transparent)` painted on `background`. */
function blend(color: Rgb, background: Rgb, share: number): Rgb {
  return color.map((value, index) => share * value + (1 - share) * (background[index] ?? 0)) as unknown as Rgb;
}

/** Tokens of one preset block in themes.css. */
function tokens(preset: string): Record<string, string> {
  const block = new RegExp(`\\[data-theme="${preset}"\\][^{]*\\{([^}]*)\\}`).exec(css)?.[1] ?? "";
  const result: Record<string, string> = {};
  for (const match of block.matchAll(/--halewise-([a-z-]+):\s*([^;]+);/g)) {
    result[match[1] ?? ""] = match[2] ?? "";
  }
  return result;
}

describe("N-BED-03 text contrast of every theme preset", () => {
  for (const preset of THEME_PRESETS) {
    it(`${preset.id}: all text tokens reach 4.5:1 on the main area and the panels`, () => {
      const values = tokens(preset.id);
      const text = parseColor(values.text ?? "");
      for (const surface of ["bg", "panel"]) {
        const background = parseColor(values[surface] ?? "");
        const failures: string[] = [];
        const check = (name: string, color: Rgb) => {
          const ratio = contrast(color, background);
          if (ratio < 4.5) {
            failures.push(`${name} on ${surface}: ${ratio.toFixed(2)}`);
          }
        };
        check("text", text);
        for (const level of ["muted", "subtle", "faint"]) {
          check(level, blend(text, background, Number.parseFloat(values[`mix-${level}`] ?? "0") / 100));
        }
        for (const role of ["accent", "danger", "warning", "success"]) {
          check(role, parseColor(values[role] ?? ""));
        }
        expect(failures).toEqual([]);
      }
      expect(contrast(parseColor(values["on-accent"] ?? ""), parseColor(values.accent ?? ""))).toBeGreaterThanOrEqual(
        4.5,
      );
    });
  }

  it("keeps the accent contrast of Nachtblau (6.3:1 sidebar, 4.6:1 main area)", () => {
    const values = tokens("nachtblau");
    const accent = parseColor(values.accent ?? "");
    expect(contrast(accent, parseColor(values.panel ?? ""))).toBeGreaterThanOrEqual(6.2);
    expect(contrast(accent, parseColor(values.bg ?? ""))).toBeGreaterThanOrEqual(4.6);
  });
});
