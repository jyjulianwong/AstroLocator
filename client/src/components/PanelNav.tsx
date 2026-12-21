import { NavLink } from "react-router-dom";

const TABS = [
  { to: "/", label: "Overview", end: true },
  { to: "/map", label: "Map" },
  { to: "/ranking", label: "Rankings" },
  { to: "/compare", label: "Compare" },
  { to: "/method", label: "How it works" },
];

export function PanelNav() {
  return (
    <nav aria-label="Chart sections" className="flex gap-1 border-b border-rule px-4">
      {TABS.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end={tab.end}
          className={({ isActive }) =>
            `border-b-2 px-3 py-3 font-medium ${
              isActive ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"
            }`
          }
        >
          {tab.label}
        </NavLink>
      ))}
    </nav>
  );
}
