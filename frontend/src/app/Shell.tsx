// App shell: skip link, banner, top bar (mark, name, nav, search, Ask), pipeline rail, page outlet, footer,
// version badge, chat drawer, search palette. Root layout route.
import * as Menu from "@radix-ui/react-dropdown-menu";
import { Menu as MenuIcon, MessageSquareText, Search } from "lucide-react";
import { Link, NavLink, Outlet, ScrollRestoration, useLocation } from "react-router";
import { Button, IconButton } from "../components/Button";
import { Kbd } from "../components/Controls";
import { Mark } from "../components/Mark";
import { t, type TextKey } from "../i18n";
import { ChatDrawerHost, useChat } from "./chat";
import { HealthMonitor, OfflineBanner } from "./health";
import { PipelineRail, useRailState } from "./rail";
import { RouteProgress } from "./RouteProgress";
import { SearchPalette, useSearchShortcut } from "./SearchPalette";
import { VersionBadge } from "./VersionBadge";

/** Main navigation entries; `match` marks extra path prefixes that keep a tab active. */
export const NAV: { to: string; key: TextKey; match: string[] }[] = [
  { to: "/", key: "nav.assess", match: ["/checks/"] },
  { to: "/trends", key: "nav.trends", match: [] },
  { to: "/companies", key: "nav.companies", match: [] },
  { to: "/library/incidents", key: "nav.library", match: ["/library"] },
  { to: "/model", key: "nav.model", match: [] },
];

/** True when `pathname` belongs to nav entry `n`. */
function isActive(n: (typeof NAV)[number], pathname: string): boolean {
  if (n.to === "/") return pathname === "/" || n.match.some((m) => pathname.startsWith(m));
  return pathname.startsWith(n.to) || n.match.some((m) => pathname.startsWith(m));
}

/** Top bar with brand, tabs (burger menu on small screens), search trigger and Ask button. */
function TopBar({ onSearch }: { onSearch: () => void }) {
  const { pathname } = useLocation();
  const chat = useChat();
  return (
    <header className="at-top">
      <Menu.Root>
        <Menu.Trigger asChild>
          <IconButton icon={MenuIcon} label={t("nav.main")} className="rr-burger" tip={false} />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content className="rr-menu" sideOffset={6} align="start">
            {NAV.map((n) => (
              <Menu.Item key={n.to} asChild>
                <Link className="rr-menu-item" to={n.to}>{t(n.key)}</Link>
              </Menu.Item>
            ))}
          </Menu.Content>
        </Menu.Portal>
      </Menu.Root>
      <Link className="at-brand" to="/">
        <span className="at-mark"><Mark size={22} /></span>
        <span translate="no">{t("app.name")}</span>
      </Link>
      <nav className="at-tabs" aria-label={t("nav.main")}>
        {NAV.map((n) => {
          const active = isActive(n, pathname);
          return (
            <NavLink key={n.to} to={n.to} className={`at-tab${active ? " is-active" : ""}`} aria-current={active ? "page" : undefined}>
              {t(n.key)}
            </NavLink>
          );
        })}
      </nav>
      <button type="button" className="btn btn-secondary btn-md rr-search-btn mo-press" onClick={onSearch} aria-label={t("nav.search")} aria-keyshortcuts="Control+K">
        <Search className="ic" aria-hidden="true" />
        <span className="btn-label">{t("common.search")}</span>
        <Kbd>{t("kbd.search")}</Kbd>
      </button>
      <Button icon={MessageSquareText} size="sm" onClick={() => chat.open()}>{t("nav.ask")}</Button>
    </header>
  );
}

/** Scroll-restoration key: history key, or the URL for first loads (all share key "default", so they'd reuse one position). */
export function scrollKey(location: { key: string; pathname: string; search: string }): string {
  return location.key === "default" ? `${location.pathname}${location.search}` : location.key;
}

/** Root layout element. */
export function Shell() {
  const [searchOpen, setSearchOpen] = useSearchShortcut();
  const rail = useRailState();
  const { pathname } = useLocation();
  const errorish = pathname === "/offline";
  return (
    <HealthMonitor>
      <div className="app">
        <a className="sr-only rr-skip" href="#main">{t("nav.skip")}</a>
        <RouteProgress />
        <OfflineBanner />
        <div className="at-head">
          <TopBar onSearch={() => setSearchOpen(true)} />
          <PipelineRail {...rail} neutral={rail.neutral ?? errorish} />
        </div>
        <main id="main" className="rr-main" tabIndex={-1}>
          <Outlet />
        </main>
        <VersionBadge />
        <ChatDrawerHost />
        <SearchPalette open={searchOpen} onOpenChange={setSearchOpen} />
        <ScrollRestoration getKey={scrollKey} />
      </div>
    </HealthMonitor>
  );
}
