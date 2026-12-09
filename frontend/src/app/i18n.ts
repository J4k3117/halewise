// SPDX-License-Identifier: AGPL-3.0-only

import { buildResources, createI18n, initialLanguage, type TranslationFile } from "../lib/i18n";

type TranslationModules = Record<string, TranslationFile["data"]>;

/** Glob-imported translation files of the app, the shared strings, all features and the widgets. */
const files: TranslationModules = import.meta.glob<TranslationFile["data"]>(
  ["./i18n/*.json", "../lib/i18n/*.json", "../features/*/i18n/*.json", "../widgets/i18n/*.json"],
  { eager: true, import: "default" },
);

const PATTERNS: readonly [RegExp, (match: RegExpExecArray) => string][] = [
  [/^\.\/i18n\/(\w+)\.json$/, () => "app"],
  [/^\.\.\/lib\/i18n\/(\w+)\.json$/, () => "common"],
  [/^\.\.\/widgets\/i18n\/(\w+)\.json$/, () => "widgets"],
  [/^\.\.\/features\/([\w-]+)\/i18n\/(\w+)\.json$/, (match) => match[1] ?? ""],
];

/**
 * Maps glob paths of translation files to namespace and language.
 *
 * @param modules - Result of `import.meta.glob` over the translation files.
 * @returns Translation files for {@link buildResources}.
 * @throws Error for a path that matches no known location.
 */
export function toTranslationFiles(modules: TranslationModules): TranslationFile[] {
  return Object.entries(modules).map(([path, data]) => {
    for (const [pattern, namespaceOf] of PATTERNS) {
      const match = pattern.exec(path);
      if (match !== null) {
        const language = match[match.length - 1] ?? "";
        return { namespace: namespaceOf(match), language, data };
      }
    }
    throw new Error(`i18n: unexpected translation file ${path}`);
  });
}

/** All translations of the app, keyed by language and namespace. */
export const resources = buildResources(toTranslationFiles(files));

/** The app's i18next instance: last language on this device, else the browser language, else English. */
export const i18n = createI18n(resources, initialLanguage());

document.documentElement.lang = i18n.language;
i18n.on("languageChanged", (language) => {
  document.documentElement.lang = language;
});
