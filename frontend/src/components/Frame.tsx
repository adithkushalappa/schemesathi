"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";

export const NAV = [
  { href: "/chat", label: "Chat" },
  { href: "/schemes", label: "Schemes" },
  { href: "/eligibility", label: "Eligibility" },
  { href: "/compare", label: "Compare" },
  { href: "/feedback", label: "Feedback" },
];

export const Mark = () => (
  <svg viewBox="0 0 34 34" className="sc-mark" aria-hidden="true">
    <rect width="34" height="34" rx="9" className="sc-mark-bg" />
    <path d="M26 7H13a4 4 0 0 0-4 4v4a4 4 0 0 0 4 4h7v2H9v6h13a4 4 0 0 0 4-4v-4a4 4 0 0 0-4-4h-7v-2h11Z" className="sc-mark-fg" />
  </svg>
);

const THEME_KEY = "schemesathi-theme";
export type Theme = "dark" | "light";

/** Dark by default (the landing page's look); light is opt-in and remembered.
 *  useSyncExternalStore keeps server HTML (dark) and the client in agreement. */
const themeEvents = new EventTarget();
function readTheme(): Theme {
  try {
    return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}
export function useTheme(): [Theme, () => void] {
  const theme = useSyncExternalStore(
    (cb) => {
      themeEvents.addEventListener("change", cb);
      return () => themeEvents.removeEventListener("change", cb);
    },
    readTheme,
    () => "dark" as Theme,
  );
  const toggle = () => {
    try {
      localStorage.setItem(THEME_KEY, theme === "dark" ? "light" : "dark");
    } catch {}
    themeEvents.dispatchEvent(new Event("change"));
  };
  return [theme, toggle];
}

export function ThemeButton({ theme, toggle }: { theme: Theme; toggle: () => void }) {
  return (
    <button className="sc-icon-btn" onClick={toggle} aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"} title="Theme">
      {theme === "dark" ? "☀" : "☾"}
    </button>
  );
}

export function NavLinks() {
  const path = usePathname();
  return (
    <nav className="sc-nav" aria-label="Main">
      {NAV.map((n) => (
        <Link key={n.href} href={n.href} aria-current={path === n.href ? "page" : undefined}>
          {n.label}
        </Link>
      ))}
    </nav>
  );
}

/** Page frame for the non-chat pages: sky, frosted header with nav, centred column. */
export default function Frame({ title, lede, children }: { title: string; lede?: string; children: React.ReactNode }) {
  const [theme, toggle] = useTheme();
  return (
    <div className="sc-page" data-theme={theme}>
      <div className="sc-sky" aria-hidden="true" />
      <header className="sc-head sc-page-head">
        <Link href="/" className="sc-brand" aria-label="SchemeSathi home">
          <Mark /> <span>SchemeSathi</span>
        </Link>
        <NavLinks />
        <ThemeButton theme={theme} toggle={toggle} />
      </header>
      <main className="sc-page-main">
        <h1 className="sc-page-title">{title}</h1>
        {lede && <p className="sc-lede sc-page-lede">{lede}</p>}
        {children}
      </main>
    </div>
  );
}
