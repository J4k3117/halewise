// SPDX-License-Identifier: AGPL-3.0-only

import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import type { i18n as I18n } from "i18next";
import { useState, type ReactNode } from "react";
import { I18nextProvider } from "react-i18next";

import { ThemeProvider } from "../lib/theme";
import { i18n as appI18n } from "./i18n";
import { createQueryClient } from "./queryClient";

/** Props of {@link AppProviders}. */
export interface AppProvidersProps {
  readonly children: ReactNode;
  /** Query client to use (tests pass a fresh one); default: a new app client. */
  readonly queryClient?: QueryClient;
  /** i18next instance; default: the app instance. */
  readonly i18n?: I18n;
}

/** All app-wide React providers: translations, theme and server state (TanStack Query). */
export function AppProviders({ children, queryClient, i18n = appI18n }: AppProvidersProps) {
  const [client] = useState(() => queryClient ?? createQueryClient());
  return (
    <I18nextProvider i18n={i18n}>
      <ThemeProvider>
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      </ThemeProvider>
    </I18nextProvider>
  );
}
