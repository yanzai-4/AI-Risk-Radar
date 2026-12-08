// App shell: skip link, banner, top bar (mark, name, nav, search, Ask), pipeline rail, page outlet, footer,
// version badge, chat drawer, search palette. Root layout route.
import * as Menu from "@radix-ui/react-dropdown-menu";
import { Menu as MenuIcon, MessageSquareText, Search } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState, type RefObject } from "react";
import { Link, NavLink, Outlet, ScrollRestoration, useLocation, useMatches } from "react-router";
import { Button, IconButton } from "../components/Button";
import { Kbd } from "../components/Controls";
import { Mark } from "../components/Mark";
import { EASE, MOTION } from "../design/tokens";
import { useEffectFx } from "../fx";
import { useLastCheckPath } from "../lib/storage";
import { t, type TextKey } from "../i18n";
import { ChatDrawerHost, useChat } from "./chat";
import { HealthMonitor, OfflineBanner } from "./health";
import { PipelineRail, useRailState } from "./rail";
import { RouteProgress } from "./RouteProgress";
import { SearchPalette, useSearchShortcut } from "./SearchPalette";
import { canViewTransition } from "./transition";
import { VersionBadge } from "./VersionBadge";
import { onIdle } from "../lib/idle";

/** Main navigation entries; `match` marks extra path prefixes that keep a tab active. */
export const NAV: { to: string; key: TextKey; match: string[] }[] = [
  { to: "/", key: "nav.assess", match: ["/checks/"] }, // links to the last check (see navTo)
  { to: "/trends", key: "nav.trends", match: [] },
  { to: "/companies", key: "nav.companies", match: [] },
  { to: "/labs/usage", key: "nav.labs", match: ["/labs"] },
  { to: "/library/incidents", key: "nav.library", match: ["/library"] },
  { to: "/model", key: "nav.model", match: [] },
];

/** True when `pathname` belongs to nav entry `n`. */
function isActive(n: (typeof NAV)[number], pathname: string): boolean {
  if (n.to === "/") return pathname === "/" || n.match.some((m) => pathname.startsWith(m));
  return pathname.startsWith(n.to) || n.match.some((m) => pathname.startsWith(m));
}

/** Header state from scroll: `scrolled` past the top (visual shrink only; the header's layout height never changes), `dark` while a full-width dark stage sits under or right below it. */
function useHeaderState(head: RefObject<HTMLElement | null>): { scrolled: boolean; dark: boolean } {
  const { pathname } = useLocation();
  const [state, setState] = useState({ scrolled: false, dark: false });
  useEffect(() => {
    let raf = 0;
    const measure = () => {
      raf = 0;
      const bottom = head.current?.getBoundingClientRect().bottom ?? 0;
      const wide = window.innerWidth * 0.8;
      let dark = false;
      for (const el of document.querySelectorAll<HTMLElement>("#main .fx-stage")) {
        const r = el.getBoundingClientRect();
        // The stage starts at the rail's bottom edge, a few px below the top bar box, so allow a small gap.
        if (r.width >= wide && r.top <= bottom + 16 && r.bottom > bottom + 24) {
          dark = true;
          break;
        }
      }
      // Hysteresis (on past 24 px, off under 4 px); short pages never shrink, so the threshold can't flicker.
      const room = document.documentElement.scrollHeight - window.innerHeight >= 120;
      setState((s) => {
        const scrolled = room && (s.scrolled ? window.scrollY > 4 : window.scrollY > 24);
        return s.dark === dark && s.scrolled === scrolled ? s : { scrolled, dark };
      });
    };
    const queue = () => {
      if (!raf) raf = requestAnimationFrame(measure);
    };
    const main = document.getElementById("main");
    const ro = new ResizeObserver(queue);
    // Stages can mount after a view transition without changing #main's size, so also watch for added nodes.
    const mo = new MutationObserver(queue);
    if (main) {
      ro.observe(main);
      mo.observe(main, { childList: true, subtree: true });
    }
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue);
    queue();
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      mo.disconnect();
      window.removeEventListener("scroll", queue);
      window.removeEventListener("resize", queue);
    };
  }, [head, pathname]);
  return state;
}

const BACKDROP = {};
/** App-wide data-flow backdrop, mounted once the browser is idle after first paint. */
function Backdrop() {
  const host = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => onIdle(() => setReady(true), 1500), []);
  useEffectFx("backdrop", host, ready ? BACKDROP : null);
  return <div ref={host} className="rr-backdrop" aria-hidden="true" />;
}

/** Top bar with brand, tabs (burger menu on small screens), search trigger and Ask button. */
function TopBar({ onSearch }: { onSearch: () => void }) {
  const { pathname } = useLocation();
  const chat = useChat();
  const still = useReducedMotion();
  const assessTo = useLastCheckPath(); // Assess returns to the last check; "New check" opens the empty question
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
                <Link className="rr-menu-item" to={n.to === "/" ? assessTo : n.to}>{t(n.key)}</Link>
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
            <NavLink key={n.to} to={n.to === "/" ? assessTo : n.to} end className={`at-tab${active ? " is-active" : ""}`} aria-current={active ? "page" : undefined}>
              {active && (
                <motion.span
                  layoutId="nav-pill"
                  className="at-tab-pill"
                  aria-hidden="true"
                  transition={still ? { duration: 0 } : { duration: MOTION.panel / 1000, ease: EASE.out }}
                />
              )}
              <span className="at-tab-label">{t(n.key)}</span>
            </NavLink>
          );
        })}
      </nav>
      <button type="button" className="btn btn-secondary btn-md rr-search-btn mo-press" onClick={onSearch} aria-label={t("nav.search")} aria-keyshortcuts="Control+K">
        <Search className="ic" aria-hidden="true" />
        <span className="btn-label">{t("common.search")}</span>
        <Kbd>{t("kbd.search")}</Kbd>
      </button>
      <Button icon={MessageSquareText} size="sm" variant="primary" className="rr-ask" onClick={() => chat.open()}>{t("nav.ask")}</Button>
    </header>
  );
}

/** Scroll-restoration key: history key, or the URL for first loads (all share key "default", so they'd reuse one position). */
export function scrollKey(location: { key: string; pathname: string; search: string }): string {
  return location.key === "default" ? `${location.pathname}${location.search}` : location.key;
}

/** Routed page. Without the View Transitions API it fades up once per route (same-route param changes stay mounted). */
function RoutedPage() {
  const matches = useMatches();
  if (canViewTransition()) return <Outlet />;
  return (
    <div key={matches[matches.length - 1]?.id} className="mo-page-in">
      <Outlet />
    </div>
  );
}

/** Site footer: data credit and the link to every source and how to cite it. */
function Footer() {
  return (
    <footer className="rr-footer">
      <div className="rr-footer-in">
        <span>{t("footer.data")}</span>
        <Link to="/sources">{t("footer.sources")}</Link>
        <span>{t("labs.modified")}</span>
      </div>
    </footer>
  );
}

/** Root layout element. */
export function Shell() {
  const [searchOpen, setSearchOpen] = useSearchShortcut();
  const rail = useRailState();
  const { pathname } = useLocation();
  const errorish = pathname === "/offline";
  // The pipeline rail belongs to the check flow only (Assess and Results); elsewhere the header is just the top bar.
  const showRail = pathname === "/" || pathname.startsWith("/checks/");
  useEffect(() => {
    document.documentElement.classList.toggle("no-rail", !showRail);
  }, [showRail]);
  const head = useRef<HTMLDivElement>(null);
  const { scrolled, dark } = useHeaderState(head);
  return (
    <HealthMonitor>
      <div className={`app${scrolled ? " is-scrolled" : ""}`}>
        <a className="sr-only rr-skip" href="#main">{t("nav.skip")}</a>
        <Backdrop />
        <RouteProgress />
        <OfflineBanner />
        <div ref={head} className={`at-head rr-glass${dark ? " is-dark" : ""}`}>
          <TopBar onSearch={() => setSearchOpen(true)} />
          {showRail && <PipelineRail {...rail} neutral={rail.neutral ?? errorish} />}
        </div>
        <main id="main" className="rr-main" tabIndex={-1}>
          <RoutedPage />
        </main>
        <Footer />
        <VersionBadge />
        <ChatDrawerHost />
        <SearchPalette open={searchOpen} onOpenChange={setSearchOpen} />
        <ScrollRestoration getKey={scrollKey} />
      </div>
    </HealthMonitor>
  );
}
