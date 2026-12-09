// SPDX-License-Identifier: AGPL-3.0-only

import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import { Link, NavLink } from "react-router";

import { BuildLabel } from "../../lib/build";
import { useAvailability, type FeatureManifest, type NavSection } from "../../lib/feature";
import { Icon } from "../../lib/ui/Icon";
import { Logo } from "../../lib/ui/Logo";

/** Props of {@link Sidebar}. */
export interface SidebarProps {
  /** Features in display order (from the manifests). */
  readonly features: readonly FeatureManifest[];
  /** Hamburger button: hides the sidebar. */
  readonly onClose: () => void;
  /** Called after a link was used (narrow screens close the overlay). */
  readonly onNavigate?: () => void;
}

/** Left navigation (240 px, panel colour): logo, entries generated from the feature manifests. */
export function Sidebar({ features, onClose, onNavigate }: SidebarProps) {
  const { t } = useTranslation("app");
  // entries of switched-off modules are hidden
  const available = useAvailability();
  const inSection = (section: NavSection) =>
    features.filter((feature) => feature.nav?.section === section && available(feature.requires));

  return (
    <nav aria-label={t("sidebar.label")} className="flex h-full w-sidebar shrink-0 flex-col bg-panel text-xs">
      <div className="flex h-12 shrink-0 items-center justify-between pr-4 pl-2">
        <button
          type="button"
          onClick={onClose}
          aria-label={t("sidebar.close")}
          title={t("sidebar.close")}
          className="grid size-8 place-items-center rounded-md text-fg-muted transition-colors hover:bg-accent-hover hover:text-fg"
        >
          <Icon name="menu" size={18} />
        </button>
        <Link
          to="/"
          onClick={onNavigate}
          aria-label={t("sidebar.home")}
          className="flex items-center gap-2 text-sm font-semibold text-accent"
        >
          <Logo className="size-4" />
          {t("common:appName")}
        </Link>
      </div>
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-2 pb-3">
        <NavList features={inSection("top")} onNavigate={onNavigate} />
        <p className="mt-4 mb-1 px-2.5 text-[10px] tracking-wider text-fg-faint uppercase">{t("sections.tracking")}</p>
        <NavList features={inSection("tracking")} onNavigate={onNavigate} />
        <div className="mt-auto pt-6">
          <NavList features={inSection("bottom")} onNavigate={onNavigate} />
          <BuildLabel className="mt-2 block truncate px-2.5 text-[10px] text-fg-faint" />
        </div>
      </div>
    </nav>
  );
}

interface NavListProps {
  readonly features: readonly FeatureManifest[];
  readonly onNavigate: (() => void) | undefined;
}

function NavList({ features, onNavigate }: NavListProps) {
  return (
    <ul className="space-y-px">
      {features.map((feature) => (
        <NavItem key={feature.id} feature={feature} onNavigate={onNavigate} />
      ))}
    </ul>
  );
}

function NavItem({
  feature,
  onNavigate,
}: {
  readonly feature: FeatureManifest;
  readonly onNavigate: (() => void) | undefined;
}) {
  const { t } = useTranslation();
  const nav = feature.nav;
  if (nav === undefined) {
    return null;
  }
  const Badge = feature.badge;
  return (
    <li className="relative">
      <NavLink
        to={feature.path}
        end={feature.path === "/"}
        onClick={onNavigate}
        className={({ isActive }) =>
          clsx(
            "flex h-8 items-center gap-2.5 rounded-md px-2.5 text-fg transition-colors hover:bg-accent-hover",
            isActive && "bg-accent-active",
            nav.action !== undefined && "pr-9",
          )
        }
      >
        <Icon name={nav.icon} size={15} className="shrink-0 text-accent" />
        <span className="truncate">{t(nav.labelKey)}</span>
        {Badge === undefined && !nav.chevron ? null : (
          <span className="ml-auto flex items-center gap-1.5">
            {Badge === undefined ? null : <Badge />}
            {nav.chevron ? <Icon name="chevron-right" size={13} className="text-fg-subtle" /> : null}
          </span>
        )}
      </NavLink>
      {nav.action === undefined ? null : (
        <Link
          to={nav.action.to}
          onClick={onNavigate}
          aria-label={t(nav.action.labelKey)}
          title={t(nav.action.labelKey)}
          className="absolute top-1 right-1.5 grid size-6 place-items-center rounded text-fg-muted transition-colors hover:bg-accent-hover hover:text-fg"
        >
          <Icon name={nav.action.icon} size={14} />
        </Link>
      )}
    </li>
  );
}
