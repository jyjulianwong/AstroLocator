import { useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router-dom";

const TABS = [
  { to: "/", label: "Overview", end: true },
  { to: "/map", label: "Map" },
  { to: "/ranking", label: "Rankings" },
  { to: "/compare", label: "Compare" },
  { to: "/method", label: "How it works" },
];

export function PanelNav() {
  const nav = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  // On the narrowest screens the tabs scroll sideways: keep the current one in sight.
  useEffect(() => {
    nav.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [pathname]);
  return (
    <nav
      ref={nav}
      aria-label="Chart sections"
      data-scroll-x
      className="flex shrink-0 justify-between gap-0.5 overflow-x-auto border-b border-rule px-2 [scrollbar-width:none] sm:justify-start sm:px-4"
    >
      {TABS.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end={tab.end}
          className={({ isActive }) =>
            `shrink-0 whitespace-nowrap border-b-2 px-2 py-3 text-xs font-medium transition sm:px-3 sm:text-sm short:py-2 ${
              isActive ? "border-gold text-ink [text-shadow:0_0_14px_rgba(233,201,127,0.7)]" : "border-transparent text-ink-soft hover:text-ink"
            }`
          }
        >
          {tab.label}
        </NavLink>
      ))}
    </nav>
  );
}
