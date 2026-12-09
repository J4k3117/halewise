// SPDX-License-Identifier: AGPL-3.0-only

/**
 * i18n setup (i18next + react-i18next). English and German are complete; the user picks one in the settings
 * (stored server-side, see {@link useLanguageSync}); the first start follows the browser language, else English.
 *
 * Every owner folder brings its own namespace files `i18n/de.json` and `i18n/en.json` with identical keys
 * (tested): features (`src/features/<id>/i18n/`, namespace = feature id), widgets (`widgets`), the shell
 * (`app`) and shared strings (`common`, this folder). The app collects them with `import.meta.glob` and calls
 * {@link createI18n}. Format numbers and dates with `i18n.language` as locale, never a fixed one.
 *
 * @packageDocumentation
 */
export {
  DEFAULT_LANGUAGE,
  DEFAULT_NAMESPACE,
  SUPPORTED_LANGUAGES,
  buildResources,
  createI18n,
  detectLanguage,
  isLanguage,
  type Language,
  type TranslationFile,
} from "./core";
export {
  LANGUAGE_STORAGE_KEY,
  SETTINGS_KEY,
  initialLanguage,
  useLanguageSync,
  useSetLanguage,
  type UserSettings,
} from "./language";
