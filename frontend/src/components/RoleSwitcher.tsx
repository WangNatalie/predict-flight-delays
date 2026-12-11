"use client";

import type { Meta, Role } from "@/lib/types";
import { useApp } from "./AppShell";
import { IconCheck, IconUpDown } from "./Icons";

const PROFILES: Record<Role, { initials: string; name: string; sub: (m: Meta, gate: Meta["gate_scope"]) => string; bg: string; fg: string }> = {
  planner: { initials: "OP", name: "Operations planner", sub: ({ airlines }) => airlines.length === 1 ? airlines[0].name : `All ${airlines.length} airlines`, bg: "#E6E8FF", fg: "#3B44B8" },
  gate: {
    initials: "GA", name: "Gate agent", bg: "#E4F4EA", fg: "#1F6A43",
    sub: ({ airlines }, g) => `${g.origin} · ${airlines.find((a) => a.code === g.airline)?.name ?? g.airline}`,
  },
};

function account({ airlines, airports }: Meta, g: Meta["gate_scope"], role: Role) {
  const airline = airlines.find((a) => a.code === g.airline)?.name ?? g.airline;
  return role === "gate" ? `${airline} · ${airports.find((a) => a.code === g.origin)?.name ?? g.origin} (${g.origin})` : `${airline} Network Operations`;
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
  const { meta, gateScope, setGateOrigin } = useApp();
  const me = PROFILES[role];
  return (
    <div className="profile">
      {open && (
        <div className="menu" role="menu" aria-label="Switch profile">
          <div className="note" style={{ padding: "8px 10px 6px", fontSize: 12 }}>Switch profile</div>
          {(Object.keys(PROFILES) as Role[]).map((r) => (
            <button key={r} type="button" role="menuitemradio" aria-checked={r === role} className="menu-item" onClick={() => onSwitch(r)}>
              <Avatar role={r} />
              <span style={{ flex: 1 }}><span className="strong">{PROFILES[r].name}</span><span className="sub">{PROFILES[r].sub(meta, gateScope)}</span></span>
              {r === role && <IconCheck />}
            </button>
          ))}
          <label className="select-label" style={{ padding: "6px 10px 4px", whiteSpace: "nowrap" }}>Airport
            <select className="select" value={gateScope.origin} style={{ minHeight: 30, fontSize: 13, padding: "0 4px", maxWidth: 150 }}
              onChange={(e) => { setGateOrigin(e.target.value); onSwitch("gate"); }}>
              {meta.airports.map((a) => <option key={a.code} value={a.code}>{a.name} ({a.code})</option>)}
            </select>
          </label>
          <div className="note" style={{ padding: "8px 10px", fontSize: 12, borderTop: "1px solid var(--line-2)", marginTop: 4 }}>
            Signed in as <b style={{ color: "var(--ink)" }}>{account(meta, gateScope, role)}</b>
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
              <span className="sub" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{me.sub(meta, gateScope)}</span>
            </span>
            <IconUpDown />
          </>
        )}
      </button>
    </div>
  );
}
