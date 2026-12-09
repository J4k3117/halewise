// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";

import { SUPPORTED_LANGUAGES, useSetLanguage } from "../../lib/i18n";
import { THEME_PRESETS, useTheme } from "../../lib/theme";
import { useAvailability } from "../../lib/feature";
import { PageLayout } from "../../lib/ui";
import { AiModelsSection } from "./AiModelsSection";
import { WithingsSection } from "./WithingsSection";

/**
 * Settings: language, colour scheme, AI models (endpoints and roles) and connections (Withings); units and budgets
 * follow with their modules.
 */
export default function SettingsPage() {
  const { t, i18n } = useTranslation("settings");
  const { preset: active, setPreset } = useTheme();
  const available = useAvailability();
  const setLanguage = useSetLanguage();
  return (
    <PageLayout title={t("title")}>
      <div className="mx-auto flex max-w-content flex-col gap-6 px-4 py-6">
        <fieldset>
          <legend className="mb-2 text-xs text-fg-muted">{t("language.legend")}</legend>
          <div className="grid grid-cols-2 gap-2">
            {SUPPORTED_LANGUAGES.map((language) => (
              <label
                key={language}
                lang={language}
                className="flex cursor-pointer items-center gap-2 rounded-xl border border-line bg-main p-3 text-sm text-fg has-checked:outline-2 has-checked:outline-accent"
              >
                <input
                  type="radio"
                  name="language"
                  value={language}
                  checked={i18n.language === language}
                  onChange={() => {
                    setLanguage.mutate(language);
                  }}
                  className="accent-(--halewise-accent)"
                />
                {t(`language.options.${language}`)}
              </label>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-fg-muted">
            {setLanguage.isError ? t("language.error") : t("language.hint")}
          </p>
        </fieldset>
        <fieldset>
          <legend className="mb-2 text-xs text-fg-muted">{t("theme.legend")}</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {THEME_PRESETS.map((preset) => (
              <label
                key={preset.id}
                data-theme={preset.id}
                className="flex cursor-pointer flex-col gap-1 rounded-xl border border-line bg-main p-3 text-fg has-checked:outline-2 has-checked:outline-accent"
              >
                <span className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="theme"
                    value={preset.id}
                    checked={active === preset.id}
                    onChange={() => {
                      setPreset(preset.id);
                    }}
                    className="accent-(--halewise-accent)"
                  />
                  {t(preset.labelKey)}
                </span>
                <span className="text-[11px] text-fg-muted">{t(preset.descriptionKey)}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {available(["llm"]) ? <AiModelsSection /> : null}
        {available(["integrations"]) ? <WithingsSection /> : null}
      </div>
    </PageLayout>
  );
}
