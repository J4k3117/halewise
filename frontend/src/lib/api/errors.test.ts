// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

import de from "../i18n/de.json";
import { createI18n } from "../i18n";
import { ApiError } from "./client";
import { describeError } from "./errors";

const t = createI18n({ de: { common: de } }).getFixedT("de");
const problem = (status: number, code: string, detail: string) => ({
  type: "about:blank",
  title: "x",
  status,
  code,
  detail,
});

describe("describeError (UX-05)", () => {
  it("maps known problem codes to German texts instead of the technical detail", () => {
    const missing = new ApiError(404, problem(404, "not_found", "No row with id 0193-..."), "Not Found");
    expect(describeError(missing, t)).toBe("Nicht gefunden – vielleicht wurde es gelöscht.");
    const busy = new ApiError(429, problem(429, "rate_limited", "Too many requests"), "Too Many Requests");
    expect(describeError(busy, t)).toBe("Das Modell ist gerade ausgelastet. Versuch es gleich noch einmal.");
  });

  it("shows the German detail of conflicts and validation errors", () => {
    const conflict = new ApiError(409, problem(409, "conflict", "Der Kurs wird gerade aufgebaut."), "Conflict");
    expect(describeError(conflict, t)).toBe("Der Kurs wird gerade aufgebaut.");
  });

  it("never shows server internals, network or unknown errors in English", () => {
    const crash = new ApiError(500, problem(500, "boom", "KeyError: 'x'"), "Internal Server Error");
    expect(describeError(crash, t)).toBe("Etwas ist schiefgelaufen.");
    expect(describeError(new TypeError("Failed to fetch"), t)).toBe("Der Server ist gerade nicht erreichbar.");
    expect(describeError(new Error("undefined is not a function"), t)).toBe("Etwas ist schiefgelaufen.");
  });
});
