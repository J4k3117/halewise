// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Pure i18n building blocks: supported languages, browser language detection, resources, the i18next instance.
 */
import i18next, { type i18n as I18n, type Resource, type ResourceLanguage } from "i18next";
import { initReactI18next } from "react-i18next";

/** Languages with translation files (the default first). */
export const SUPPORTED_LANGUAGES = ["en", "de"] as const;

/** A supported language code. */
export type Language = (typeof SUPPORTED_LANGUAGES)[number];

/** Language used when neither the settings nor the browser name a supported one; also the fallback. */
export const DEFAULT_LANGUAGE: Language = "en";

/** Default namespace for `t()` calls without a namespace prefix. */
export const DEFAULT_NAMESPACE = "common";

/** One translation file: its namespace, language and content. */
export interface TranslationFile {
  readonly namespace: string;
  readonly language: string;
  readonly data: ResourceLanguage[string];
}

/**
 * Checks whether a string is a supported language code.
 *
 * @param value - Candidate language code.
 * @returns `true` if the language is supported.
 */
export function isLanguage(value: string): value is Language {
  return (SUPPORTED_LANGUAGES as readonly string[]).includes(value);
}

/**
 * Picks the first supported language from the browser's preferences (`navigator.languages`).
 *
 * @param candidates - BCP 47 tags in order of preference, e.g. `["de-AT", "en"]`.
 * @returns The first supported primary language, else {@link DEFAULT_LANGUAGE}.
 */
export function detectLanguage(candidates: readonly string[]): Language {
  for (const candidate of candidates) {
    const primary = candidate.trim().toLowerCase().split(/[-_]/)[0] ?? "";
    if (isLanguage(primary)) {
      return primary;
    }
  }
  return DEFAULT_LANGUAGE;
}

/**
 * Builds the i18next resource tree from translation files.
 *
 * @param files - Translation files (order does not matter).
 * @returns Resources keyed by language and namespace.
 * @throws Error if a namespace/language pair occurs twice or a language is unsupported.
 */
export function buildResources(files: Iterable<TranslationFile>): Resource {
  const resources: Resource = {};
  for (const file of files) {
    if (!isLanguage(file.language)) {
      throw new Error(`i18n: unsupported language "${file.language}" in namespace "${file.namespace}".`);
    }
    const language = (resources[file.language] ??= {});
    if (file.namespace in language) {
      throw new Error(`i18n: namespace "${file.namespace}" is defined twice for "${file.language}".`);
    }
    language[file.namespace] = file.data;
  }
  return resources;
}

/**
 * Creates and synchronously initialises an i18next instance.
 *
 * @param resources - Translations from {@link buildResources}.
 * @param language - Active language (default: {@link DEFAULT_LANGUAGE}).
 * @returns The ready-to-use instance (also registered for react-i18next hooks).
 */
export function createI18n(resources: Resource, language: Language = DEFAULT_LANGUAGE): I18n {
  const instance = i18next.createInstance();
  const namespaces = [...new Set(Object.values(resources).flatMap((language) => Object.keys(language)))];
  void instance.use(initReactI18next).init({
    resources,
    lng: language,
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: [...SUPPORTED_LANGUAGES],
    ns: namespaces,
    defaultNS: DEFAULT_NAMESPACE,
    initAsync: false,
    returnNull: false,
    interpolation: { escapeValue: false },
  });
  return instance;
}
