"use client";

import { pct, scrollToId } from "@/lib/format";
import type { FlightRow } from "@/lib/types";
import RiskBadge from "../RiskBadge";

export type Sort = "probability" | "departure" | "flight";

interface Props {
  rows: FlightRow[] | null;
  activeId: string | null;
  reviewed: Record<string, boolean>;
  sort: Sort;
  order: "asc" | "desc";
  onSort: (key: Sort, firstOrder: "asc" | "desc") => void;
  onOpen: (id: string) => void;
  onClearFilters: () => void;
}

/** Sortable flight list in its own scroll box (sticky header, top/bottom jump buttons). */
export default function FlightTable({ rows, activeId, reviewed, sort, order, onSort, onOpen, onClearFilters }: Props) {
  const ariaSort = (k: Sort) => (sort === k ? (order === "asc" ? "ascending" : "descending") : "none") as "ascending" | "descending" | "none";
  const arrow = (k: Sort) => (sort === k ? (order === "desc" ? " ↓" : " ↑") : "");
  return (
    <>
      <div id="flight-list" className="list-box">
        <div className="list-inner">
          <div className="cols thead" role="row">
            <span />
            <span role="columnheader" aria-sort={ariaSort("flight")}><button type="button" onClick={() => onSort("flight", "asc")}>Flight{arrow("flight")}</button></span>
            <span>Route</span>
            <span role="columnheader" aria-sort={ariaSort("departure")}><button type="button" onClick={() => onSort("departure", "asc")}>Departs{arrow("departure")}</button></span>
            <span role="columnheader" aria-sort={ariaSort("probability")}><button type="button" onClick={() => onSort("probability", "desc")}>Chance of delay{arrow("probability")}</button></span>
            <span>Main reason</span>
            <span>Suggested action</span>
          </div>
          {rows?.map((f) => (
            <button key={f.id} type="button" className={`cols trow${activeId === f.id ? " active" : ""}`}
              aria-label={`${f.airline} ${f.flight_number}, ${f.origin_name} to ${f.destination_name}, departs ${f.scheduled_departure_label}, ${pct(f.delay_probability)} chance of delay, ${f.risk_tier} risk${reviewed[f.id] ? ", reviewed" : ""}. Open details.`}
              onClick={() => onOpen(f.id)}>
              <span className="check" aria-hidden="true">{reviewed[f.id] ? "✓" : ""}</span>
              <span><span className="strong">{f.airline} {f.flight_number}</span><span className="sub">{f.airline_short}</span></span>
              <span><span style={{ display: "block" }}>{f.origin} → {f.destination}</span><span className="sub">{f.origin_name} to {f.destination_name}</span></span>
              <span className="tabular">{f.scheduled_departure_label}</span>
              <span className="row"><b className="tabular" style={{ width: 38, textAlign: "right" }}>{pct(f.delay_probability)}</b><RiskBadge tier={f.risk_tier} /></span>
              <span style={{ color: "var(--ink-2)" }}>{f.main_reason}</span>
              <span style={{ color: "var(--ink-2)" }}>{f.suggested_action}</span>
            </button>
          ))}
          {rows && rows.length === 0 && (
            <div className="empty">No flights match. <button type="button" className="link-btn" onClick={onClearFilters}>Clear filters</button></div>
          )}
        </div>
      </div>
      <div className="list-foot">
        <span className="spacer">Click a flight to see why it&apos;s flagged and what to do. ✓ = reviewed.</span>
        <button type="button" className="ghost-btn" onClick={() => scrollToId("flight-list", "top")}>↑ Top of list</button>
        <button type="button" className="ghost-btn" onClick={() => scrollToId("flight-list", "bottom")}>↓ Bottom of list</button>
      </div>
    </>
  );
}
