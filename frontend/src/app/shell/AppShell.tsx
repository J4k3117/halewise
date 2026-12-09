// SPDX-License-Identifier: AGPL-3.0-only

import { Suspense, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Outlet } from "react-router";

import { useAvailability, type FeatureManifest } from "../../lib/feature";
import { useFocusTrap, useMediaQuery, useStoredState } from "../../lib/hooks";
import { Icon } from "../../lib/ui/Icon";
import { Spinner } from "../../lib/ui/Spinner";
import { Sidebar } from "./Sidebar";

/** Props of {@link AppShell}. */
export interface AppShellProps {
  /** Features in sidebar order (from the manifests). */
  readonly features: readonly FeatureManifest[];
}

/** Breakpoint from which the sidebar sits next to the content instead of overlaying it. */
const WIDE_QUERY = "(min-width: 768px)";

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

/**
 * Layout of every page: sidebar (240 px, panel colour) and the main area with the routed page.
 *
 * Wide screens: the sidebar can be hidden with the hamburger button; the choice is remembered.
 * Narrow screens: the sidebar is an overlay that closes after navigating, on Escape or a click
 * on the backdrop.
 */
export function AppShell({ features }: AppShellProps) {
  const { t } = useTranslation("app");
  const wide = useMediaQuery(WIDE_QUERY, true);
  const [pinnedOpen, setPinnedOpen] = useStoredState("halewise.sidebar.open", true, isBoolean);
  const [overlayOpen, setOverlayOpen] = useState(false);
  const open = wide ? pinnedOpen : overlayOpen;
  const setOpen = wide ? setPinnedOpen : setOverlayOpen;

  // the overlay is modal: focus moves into it, Tab stays inside, Escape closes and returns to the button (UX-07)
  const overlay = useRef<HTMLDivElement>(null);
  useFocusTrap(overlay, {
    active: !wide && overlayOpen,
    onEscape: () => {
      setOverlayOpen(false);
    },
  });

  const sidebar = (
    <Sidebar
      features={features}
      onClose={() => {
        setOpen(false);
      }}
      onNavigate={
        wide
          ? undefined
          : () => {
              setOverlayOpen(false);
            }
      }
    />
  );

  return (
    <div className="flex h-full overflow-hidden bg-main font-ui text-fg">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-accent px-3 py-1.5 text-xs text-on-accent focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        {t("skipToContent")}
      </a>
      {open && wide ? sidebar : null}
      {open && !wide ? (
        <div
          ref={overlay}
          role="dialog"
          aria-modal="true"
          aria-label={t("sidebar.dialog")}
          className="fixed inset-0 z-40 flex"
        >
          <div className="h-full shadow-2xl">{sidebar}</div>
          <button
            type="button"
            aria-label={t("sidebar.close")}
            onClick={() => {
              setOverlayOpen(false);
            }}
            className="flex-1 bg-black/50"
          />
        </div>
      ) : null}
      <main
        id="main"
        tabIndex={-1}
        inert={open && !wide ? true : undefined}
        className="relative flex min-w-0 flex-1 flex-col focus:outline-none"
      >
        {open && wide ? null : (
          <button
            type="button"
            aria-label={t("sidebar.open")}
            title={t("sidebar.open")}
            aria-expanded={false}
            onClick={() => {
              setOpen(true);
            }}
            className="absolute top-1 left-2 z-10 grid size-8 place-items-center rounded-md text-fg-muted transition-colors hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="menu" size={18} />
          </button>
        )}
        <Suspense fallback={<PageFallback />}>
          <Outlet />
        </Suspense>
        <FeatureOverlays features={features} />
      </main>
    </div>
  );
}

/** Overlays of the features (e.g. the coach's chat), on every page; hidden for switched-off modules. */
function FeatureOverlays({ features }: AppShellProps) {
  const available = useAvailability();
  return (
    <>
      {features
        .filter((feature) => feature.overlay !== undefined && available(feature.requires))
        .map((feature) => {
          const Overlay = feature.overlay;
          return Overlay === undefined ? null : <Overlay key={feature.id} />;
        })}
    </>
  );
}

/** Shown while the code of a page is being loaded. */
function PageFallback() {
  const { t } = useTranslation("common");
  return (
    <div className="grid flex-1 place-items-center">
      <Spinner label={t("loading")} size={20} />
    </div>
  );
}
