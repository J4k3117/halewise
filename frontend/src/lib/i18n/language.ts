// SPDX-License-Identifier: AGPL-3.0-only

/**
 * The chosen UI language: stored server-side (`/api/settings`, survives a device change) and cached in
 * `localStorage` so the first paint already uses it.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { createApiClient, unwrap } from "../api/client";
import type { components, paths } from "../api/gen/settings";
import { readStorage, writeStorage } from "../storage";
import { detectLanguage, isLanguage, type Language } from "./core";

/** The user settings as the backend stores them (`language: null` until one was chosen). */
export type UserSettings = components["schemas"]["UserSettings"];

/** `localStorage` key of the last known language (read before the server answers). */
export const LANGUAGE_STORAGE_KEY = "halewise.language";

/** Query key of the user settings. */
export const SETTINGS_KEY = ["settings"] as const;

const settings = createApiClient<paths>();

function browserLanguages(): readonly string[] {
  if (typeof navigator === "undefined") {
    return [];
  }
  return navigator.languages.length > 0 ? navigator.languages : [navigator.language];
}

/**
 * Language for the first paint: the last chosen one on this device, else the browser language, else English.
 *
 * @returns A supported language.
 */
export function initialLanguage(): Language {
  const stored = readStorage(LANGUAGE_STORAGE_KEY);
  return stored !== null && isLanguage(stored) ? stored : detectLanguage(browserLanguages());
}

/** Switches i18next (and with it `<html lang>` and number/date formats) and remembers the language locally. */
function useApplyLanguage() {
  const { i18n } = useTranslation();
  return (language: Language) => {
    writeStorage(LANGUAGE_STORAGE_KEY, language);
    if (i18n.language !== language) {
      void i18n.changeLanguage(language);
    }
  };
}

/**
 * Keeps the UI language in sync with the server: applies the stored language; on the very first start (nothing
 * stored yet) it saves the language detected from the browser, so the backend knows it too.
 */
export function useLanguageSync(): void {
  const { i18n } = useTranslation();
  const apply = useApplyLanguage();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: SETTINGS_KEY,
    queryFn: async () => unwrap(await settings.GET("/api/settings")),
    retry: false,
  });
  const stored = query.data?.language;
  const loaded = query.isSuccess;
  useEffect(() => {
    if (!loaded) {
      return;
    }
    if (stored !== undefined && stored !== null) {
      apply(stored);
      return;
    }
    const current = isLanguage(i18n.language) ? i18n.language : detectLanguage(browserLanguages());
    settings
      .PATCH("/api/settings", { body: { language: current } })
      .then((result) => {
        if (result.data !== undefined) {
          queryClient.setQueryData(SETTINGS_KEY, result.data);
        }
      })
      .catch(() => {
        // Offline: the next start tries again; the UI keeps its language meanwhile.
      });
    // `apply` and `i18n` are stable enough; re-run only when the server's answer changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, stored]);
}

/**
 * Changes the UI language at once and saves it on the server.
 *
 * @returns A mutation; `mutate(language)` switches and saves.
 */
export function useSetLanguage() {
  const apply = useApplyLanguage();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (language: Language) => unwrap(await settings.PATCH("/api/settings", { body: { language } })),
    onMutate: (language) => {
      apply(language);
    },
    onSuccess: (data) => {
      queryClient.setQueryData(SETTINGS_KEY, data);
    },
  });
}
