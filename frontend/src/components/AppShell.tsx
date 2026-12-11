"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useState } from "react";
import { api, useApi } from "@/lib/api";
import type { Meta, Role } from "@/lib/types";
import Assistant from "./Assistant";
import Sidebar from "./Sidebar";

export interface WhatIfSeed { flightId: string; date: string; departure: number; leg: number }

interface AppState {
  meta: Meta;
  role: Role;
  openAssistant: () => void;
  setPanelOpen: (open: boolean) => void;
  setContextFlight: (id: string | null, date: string) => void;
  seed: WhatIfSeed | null;
  openWhatIf: (seed: WhatIfSeed) => void;
  /** The gate agent's scope, with the airport picked in the profile menu */
  gateScope: Meta["gate_scope"];
  setGateOrigin: (code: string) => void;
}

const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside <AppShell>");
  return ctx;
}

/** Sidebar, assistant pop-up and shared state for every page. */
export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const role: Role = pathname.startsWith("/gate") ? "gate" : "planner";
  const meta = useApi(api.meta, "meta");
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [context, setContext] = useState<{ id: string | null; date: string }>({ id: null, date: "" });
  const [seed, setSeed] = useState<WhatIfSeed | null>(null);
  const [gateOrigin, setGateOrigin] = useState<string | null>(null);

  const setContextFlight = useCallback((id: string | null, date: string) => setContext({ id, date }), []);
  const switchRole = (r: Role) => {
    setMenuOpen(false);
    setAskOpen(false);
    setPanelOpen(false);
    setSeed(null);
    if (r !== role) router.push(r === "gate" ? "/gate" : "/planner");
    window.scrollTo(0, 0);
  };

  if (meta.error) {
    return (
      <main className="main">
        <div className="error">
          Can&apos;t load flight data right now. Try again in a minute.
        </div>
      </main>
    );
  }
  if (!meta.data) return <main className="main note">Loading…</main>;

  const gateScope = { ...meta.data.gate_scope, origin: gateOrigin ?? meta.data.gate_scope.origin };
  const state: AppState = {
    meta: meta.data,
    gateScope,
    setGateOrigin,
    role,
    openAssistant: () => setAskOpen(true),
    setPanelOpen,
    setContextFlight,
    seed,
    openWhatIf: (s) => { setSeed(s); setPanelOpen(false); router.push("/planner/what-if"); window.scrollTo(0, 0); },
  };

  return (
    <AppContext.Provider value={state}>
      <div className="app">
        <Sidebar role={role} pathname={pathname} collapsed={collapsed} menuOpen={menuOpen}
          onToggle={() => { setCollapsed(!collapsed); setMenuOpen(false); }}
          onToggleMenu={() => setMenuOpen(!menuOpen)}
          onNavigate={() => { setMenuOpen(false); setPanelOpen(false); window.scrollTo(0, 0); }}
          onSwitchRole={switchRole} />
        <main className="main">{children}</main>
        <Assistant role={role} open={askOpen}
          flightId={context.id}
          date={context.date || meta.data.replay.date}
          gateOrigin={gateScope.origin}
          rightOffset={panelOpen && pathname === "/planner" ? 494 : 28}
          onToggle={() => { setAskOpen(!askOpen); setMenuOpen(false); }} />
      </div>
    </AppContext.Provider>
  );
}
