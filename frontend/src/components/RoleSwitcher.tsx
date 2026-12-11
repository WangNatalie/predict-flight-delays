"use client";

import type { Meta, Role } from "@/lib/types";
import { useApp } from "./AppShell";
import { IconCheck, IconUpDown } from "./Icons";

const PROFILES: Record<Role, { initials: string; name: string; sub: (m: Meta) => string; bg: string; fg: string }> = {
  planner: { initials: "OP", name: "Operations planner", sub: ({ airlines }) => airlines.length === 1 ? airlines[0].name : `All ${airlines.length} airlines`, bg: "#E6E8FF", fg: "#3B44B8" },
  gate: {
    initials: "GA", name: "Gate agent", bg: "#E4F4EA", fg: "#1F6A43",
    sub: ({ gate_scope: g, airlines }) => `${g.origin} · ${airlines.find((a) => a.code === g.airline)?.name ?? g.airline}`,
  },
};

function account({ gate_scope: g, airlines, airports }: Meta, role: Role) {
  const airline = airlines.find((a) => a.code === g.airline)?.name ?? g.airline;
  return role === "gate" ? `${airline} · ${airports.find((a) => a.code === g.origin)?.name ?? g.origin} (${g.origin})` : `${airline} · Network operations`;
}

function Avatar({ role }: { role: Role }) {
  const p = PROFILES[role];
  return <span className="avatar" style={{ background: p.bg, color: p.fg }}>{p.initials}</span>;
}

interface Props {
  role: Role;
  collapsed: boolean;
  open: boolean;
  onToggle: () => void;
  onSwitch: (r: Role) => void;
}

/** Profile button in the bottom-left corner of the sidebar; switches between the two roles. */
export default function RoleSwitcher({ role, collapsed, open, onToggle, onSwitch }: Props) {
  const { meta } = useApp();
  const me = PROFILES[role];
  return (
    <div className="profile">
      {open && (
        <div className="menu" role="menu" aria-label="Switch profile">
          <div className="note" style={{ padding: "8px 10px 6px", fontSize: 12 }}>Switch profile</div>
          {(Object.keys(PROFILES) as Role[]).map((r) => (
            <button key={r} type="button" role="menuitemradio" aria-checked={r === role} className="menu-item" onClick={() => onSwitch(r)}>
              <Avatar role={r} />
              <span style={{ flex: 1 }}><span className="strong">{PROFILES[r].name}</span><span className="sub">{PROFILES[r].sub(meta)}</span></span>
              {r === role && <IconCheck />}
            </button>
          ))}
          <div className="note" style={{ padding: "8px 10px", fontSize: 12, borderTop: "1px solid var(--line-2)", marginTop: 4 }}>
            Signed in as <b style={{ color: "var(--ink)" }}>{account(meta, role)}</b>
          </div>
        </div>
      )}
      <button type="button" className="profile-btn" onClick={onToggle} aria-haspopup="menu" aria-expanded={open}
        aria-label={`Signed in as ${me.name}. Switch profile`} title="Switch profile">
        <Avatar role={role} />
        {!collapsed && (
          <>
            <span style={{ flex: 1, minWidth: 0 }}>
              <span className="strong" style={{ whiteSpace: "nowrap" }}>{me.name}</span>
              <span className="sub" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{me.sub(meta)}</span>
            </span>
            <IconUpDown />
          </>
        )}
      </button>
    </div>
  );
}
