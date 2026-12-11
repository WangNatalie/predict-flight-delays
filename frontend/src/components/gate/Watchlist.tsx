"use client";

import { TIER_COLORS, oneIn } from "@/lib/format";
import type { FlightRow } from "@/lib/types";
import { IconSearch } from "../Icons";

interface Props {
  flights: FlightRow[] | null;
  selectedId: string | null;
  q: string;
  onQuery: (q: string) => void;
  onSelect: (id: string) => void;
}

/** Upcoming departures by time, with High-risk flights pinned on top (PRD view B). */
export default function Watchlist({ flights, selectedId, q, onQuery, onSelect }: Props) {
  const items = flights ?? [];
  const pinned = items.filter((f) => f.risk_tier === "High");
  const others = items.filter((f) => f.risk_tier !== "High");
  const card = (f: FlightRow) => (
    <button key={f.id} type="button" className={`gate-card${f.risk_tier === "High" ? " high" : ""}`} aria-pressed={f.id === selectedId}
      aria-label={`${f.airline} ${f.flight_number} to ${f.destination_name}, departs ${f.scheduled_departure_label}, ${f.risk_tier} risk, about ${oneIn(f.delay_probability)} flights like it late`}
      onClick={() => onSelect(f.id)}>
      <span className="gate-time tabular">{f.scheduled_departure_label}</span>
      <span style={{ flex: 1, minWidth: 0 }}><span className="strong">{f.airline} {f.flight_number} to {f.destination_name}</span><span className="sub">{f.main_reason}</span></span>
      <span className="pill" style={{ background: TIER_COLORS[f.risk_tier].bg, color: TIER_COLORS[f.risk_tier].fg }}>{f.risk_tier}</span>
    </button>
  );
  return (
    <section className="gate-list" aria-label="Departures">
      <label className="search" style={{ width: "100%", minHeight: 44, borderRadius: 12 }}><IconSearch />
        <input type="search" aria-label="Find a flight by number or destination" placeholder="Flight number or destination" value={q} onChange={(e) => onQuery(e.target.value)} />
      </label>
      {pinned.length > 0 && <div className="section-label" style={{ color: "var(--high-fg)" }}>Needs attention</div>}
      {pinned.map(card)}
      <div className="section-label">Other departures, by time</div>
      {others.map(card)}
      {flights && items.length === 0 && <div className="note" style={{ padding: "14px 4px" }}>No departures match.</div>}
    </section>
  );
}
