// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

import { detectLanguage } from "../lib/i18n";

/** Every translation file of the app (features, widgets, shell, shared libraries). */
const GERMAN = import.meta.glob<Record<string, unknown>>("../**/i18n/de.json", { eager: true, import: "default" });
const ENGLISH = import.meta.glob<Record<string, unknown>>("../**/i18n/en.json", { eager: true, import: "default" });

/** Flattened keys of a nested translation object (`a.b.c`); plural forms count as their base key. */
function keys(value: unknown, prefix = ""): string[] {
  if (typeof value !== "object" || value === null) {
    return [prefix.replace(/_(zero|one|two|few|many|other)$/, "")];
  }
  return Object.entries(value).flatMap(([key, child]) => keys(child, prefix === "" ? key : `${prefix}.${key}`));
}

/** Flattened leaf values (`a.b.c` -> text), plural forms under their own key. */
function texts(value: unknown, prefix = ""): [string, unknown][] {
  if (typeof value !== "object" || value === null) {
    return [[prefix, value]];
  }
  return Object.entries(value).flatMap(([key, child]) => texts(child, prefix === "" ? key : `${prefix}.${key}`));
}

describe("N-BED-01 German and English are complete", () => {
  it("has a German and an English file in every i18n folder", () => {
    expect(Object.keys(GERMAN).length).toBeGreaterThan(5);
    const folders = (files: Record<string, unknown>) =>
      Object.keys(files).map((path) => path.replace(/\w+\.json$/, ""));
    expect(folders(ENGLISH).sort()).toEqual(folders(GERMAN).sort());
  });

  it("has the same keys in de.json and en.json of every namespace", () => {
    for (const [path, english] of Object.entries(ENGLISH)) {
      const germanPath = path.replace(/en\.json$/, "de.json");
      const german = GERMAN[germanPath];
      const germanKeys = new Set(keys(german));
      const englishKeys = new Set(keys(english));
      expect(
        [...englishKeys].filter((key) => !germanKeys.has(key)),
        `missing in ${germanPath}`,
      ).toEqual([]);
      expect(
        [...germanKeys].filter((key) => !englishKeys.has(key)),
        `missing in ${path}`,
      ).toEqual([]);
    }
  });

  it("has no empty texts", () => {
    for (const [path, file] of [...Object.entries(GERMAN), ...Object.entries(ENGLISH)]) {
      const empty = texts(file)
        .filter(([, value]) => typeof value !== "string" || value.trim() === "")
        .map(([key]) => key);
      expect(empty, path).toEqual([]);
    }
  });
});

/** Source code of the app without tests, test support and generated API types. */
const SOURCES = Object.entries(
  import.meta.glob<string>(["../**/*.{ts,tsx}", "!../**/*.test.{ts,tsx}", "!../test/**", "!../lib/api/gen/**"], {
    eager: true,
    query: "?raw",
    import: "default",
  }),
);

describe("no hard-coded German texts", () => {
  it("keeps umlauts (a sure sign of German UI text) out of the code; texts belong in i18n/*.json", () => {
    expect(SOURCES.length).toBeGreaterThan(50);
    const offenders = SOURCES.flatMap(([path, source]) =>
      source
        .replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, ""))
        .split("\n")
        .map((line, index) => [index + 1, line.replace(/(^|\s)\/\/.*$/, "")] as const)
        .filter(([, line]) => /[äöüÄÖÜß]/.test(line))
        .map(([number, line]) => `${path}:${String(number)}: ${line.trim()}`),
    );
    expect(offenders).toEqual([]);
  });
});

describe("browser language", () => {
  it("takes the first supported language, else English", () => {
    expect(detectLanguage(["de-AT", "en-US"])).toBe("de");
    expect(detectLanguage(["fr-FR", "DE"])).toBe("de");
    expect(detectLanguage(["en-GB", "de"])).toBe("en");
    expect(detectLanguage(["fr", "it"])).toBe("en");
    expect(detectLanguage([])).toBe("en");
  });
});
