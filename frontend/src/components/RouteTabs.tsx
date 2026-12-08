// Tab bar whose tabs are route links (Library: Incidents | Fixes; AI labs: Usage | Disclosures).
import type { LucideIcon } from "lucide-react";
import { NavLink } from "react-router";

/** One tab: target path, visible label, optional icon; `end` matches the path exactly. */
export interface RouteTab {
  to: string;
  label: string;
  icon?: LucideIcon;
  end?: boolean;
}

/** Navigation tabs rendered as links; the active one gets aria-current="page". */
export function RouteTabs({ label, items }: { label: string; items: RouteTab[] }) {
  return (
    <nav className="tabs" aria-label={label}>
      {items.map(({ to, label: text, icon: Icon, end }) => (
        <NavLink key={to} to={to} className="tab" end={end}>
          {Icon && <Icon className="ic" aria-hidden="true" />}
          <span>{text}</span>
        </NavLink>
      ))}
    </nav>
  );
}
