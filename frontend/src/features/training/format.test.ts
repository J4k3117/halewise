// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

import { formatRange, formatSets, setNumbers } from "./format";

describe("formatSets", () => {
  it.each([
    [
      [
        { weightKg: 60, reps: 8 },
        { weightKg: 60, reps: 8 },
        { weightKg: 60, reps: 8 },
      ],
      "de",
      "3×8 @ 60 kg",
    ],
    [
      [
        { weightKg: 62.5, reps: 8 },
        { weightKg: 62.5, reps: 6 },
      ],
      "de",
      "8/6 @ 62,5 kg",
    ],
    [
      [
        { weightKg: 62.5, reps: 8 },
        { weightKg: 62.5, reps: 6 },
      ],
      "en",
      "8/6 @ 62.5 kg",
    ],
    [
      [
        { weightKg: 60, reps: 8 },
        { weightKg: 65, reps: 5 },
      ],
      "de",
      "8 @ 60 kg, 5 @ 65 kg",
    ],
    [
      [
        { weightKg: 0, reps: 12 },
        { weightKg: 0, reps: 12 },
      ],
      "de",
      "2×12",
    ],
    [
      [
        { weightKg: 20, reps: 10, warmup: true },
        { weightKg: 60, reps: 8 },
      ],
      "de",
      "1×8 @ 60 kg",
    ],
    [[{ weightKg: 20, reps: 10, warmup: true }], "de", "1×10 @ 20 kg"],
    [[], "de", ""],
  ])("formats %j (%s)", (sets, locale, expected) => {
    expect(formatSets(sets, locale)).toBe(expected);
  });
});

describe("small helpers", () => {
  it("formats ranges", () => {
    expect(formatRange(8, 12)).toBe("8–12");
    expect(formatRange(5, 5)).toBe("5");
  });

  it("numbers working sets and skips warm-ups", () => {
    expect(setNumbers([{ warmup: true }, { warmup: false }, { warmup: false }])).toEqual([null, 1, 2]);
  });
});
