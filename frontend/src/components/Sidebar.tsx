"use client";

import Link from "next/link";
import type { Role } from "@/lib/types";
import { IconBars, IconClock, IconPlane, IconSidebar } from "./Icons";
import RoleSwitcher from "./RoleSwitcher";

const NAV: Record<Role, { href: string; label: string; icon: React.ReactNode }[]> = {
  planner: [
    { href: "/planner", label: "Overview", icon: <IconBars /> },
    { href: "/planner/what-if", label: "What-if simulator", icon: <IconClock /> },
  ],
  gate: [{ href: "/gate", label: "My departures", icon: <IconPlane /> }],
};

interface Props {
  role: Role;
  pathname: string;
  collapsed: boolean;
  menuOpen: boolean;
  onToggle: () => void;
  onToggleMenu: () => void;
  onNavigate: () => void;
  onSwitchRole: (r: Role) => void;
}

/** Sticky sidebar. The collapse button stays in the same spot whether open or closed. */
export default function Sidebar({ role, pathname, collapsed, menuOpen, onToggle, onToggleMenu, onNavigate, onSwitchRole }: Props) {
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
  return (
    <aside className={`side${collapsed ? " collapsed" : ""}`} aria-label="Navigation">
      <div className="side-top">
        <button type="button" className="icon-btn" onClick={onToggle} aria-label={label} aria-expanded={!collapsed} title={label}>
          <IconSidebar />
        </button>
        {!collapsed && (
          <>
            <span className="logo-mark" aria-hidden="true"><span /></span>
            <span className="logo-word">delay ahead</span>
          </>
        )}
      </div>

      <nav className="nav" aria-label="Pages">
        {NAV[role].map((n) => (
          <Link key={n.href} href={n.href} className="nav-item" aria-current={pathname === n.href ? "page" : undefined}
            aria-label={n.label} title={n.label} onClick={onNavigate}>
            {n.icon}
            {!collapsed && <span>{n.label}</span>}
          </Link>
        ))}
      </nav>

      {!collapsed && (
        <p className="side-note">
          Scores come from 2015 US DOT flight records for all 14 airlines in the data. They show the chance of arriving 15+ minutes late. Weather isn&apos;t included.
        </p>
      )}

      <RoleSwitcher role={role} collapsed={collapsed} open={menuOpen} onToggle={onToggleMenu} onSwitch={onSwitchRole} />
    </aside>
  );
}
