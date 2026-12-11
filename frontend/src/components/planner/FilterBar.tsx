"use client";

import type { Meta, Summary, Tier } from "@/lib/types";
import { IconClose, IconSearch } from "../Icons";

export interface Filters { airline: string; airport: string; origin: string; hour: number | null; tier: Tier | "All"; q: string; flagged: boolean }

interface Props {
  meta: Meta;
  summary: Summary | null;
  total: number;
  filters: Filters;
  chips: { label: string; clear: () => void }[];
  onChange: (patch: Partial<Filters>) => void;
  onClearAll: () => void;
}

/** Search, airline, airport and risk tier filters, plus removable chips for active filters. */
export default function FilterBar({ meta, summary: s, total, filters: f, chips, onChange, onClearAll }: Props) {
  return (
    <>
      <div className="toolbar">
        <h2 className="h2 spacer">Flights <span style={{ fontWeight: 400, color: "var(--faint)" }}>· {total} shown</span></h2>
        <label className="search"><IconSearch />
          <input type="search" aria-label="Search by flight number or airport" placeholder="Search flight or airport" value={f.q}
            onChange={(e) => onChange({ q: e.target.value })} />
        </label>
        {meta.airlines.length > 1 && <label className="select-label">Airline
          <select className="select" value={f.airline} onChange={(e) => onChange({ airline: e.target.value })}>
            <option value="All">All {meta.airlines.length} airlines</option>
            {meta.airlines.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
          </select>
        </label>}
        <label className="select-label">Airport
          <select className="select" value={f.airport} onChange={(e) => onChange({ airport: e.target.value })}>
            <option value="All">All airports</option>
            {meta.airports.map((a) => <option key={a.code} value={a.code}>{a.name} ({a.code})</option>)}
          </select>
        </label>
        <div className="seg" role="group" aria-label="Risk level">
          {(["All", "High", "Medium", "Low"] as const).map((t) => (
            <button key={t} type="button" aria-pressed={f.tier === t} onClick={() => onChange({ tier: t })}>
              {t} {t === "All" ? s?.total_flights ?? "" : s?.tier_counts[t] ?? ""}
            </button>
          ))}
        </div>
      </div>
      {chips.length > 0 && (
        <div className="chips">
          {chips.map((c) => (
            <button key={c.label} type="button" className="chip" onClick={c.clear} aria-label={`Remove filter ${c.label}`}>{c.label}<IconClose size={12} /></button>
          ))}
          <button type="button" className="link-btn" onClick={onClearAll}>Clear all</button>
        </div>
      )}
    </>
  );
}
