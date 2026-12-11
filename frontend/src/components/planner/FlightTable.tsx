"use client";

import { oneIn, scrollToId } from "@/lib/format";
import type { FlightRow } from "@/lib/types";
import RiskBadge from "../RiskBadge";

export type Sort = "priority" | "probability" | "departure" | "flight";

interface Props {
  rows: FlightRow[] | null;
  activeId: string | null;
  isFlagged: (id: string) => boolean;
  sort: Sort;
  order: "asc" | "desc";
  onSort: (key: Sort, firstOrder: "asc" | "desc") => void;
  onOpen: (id: string) => void;
  onClearFilters: () => void;
}

/** Sortable flight list in its own scroll box (sticky header, top/bottom jump buttons). */
export default function FlightTable({ rows, activeId, isFlagged, sort, order, onSort, onOpen, onClearFilters }: Props) {
  const ariaSort = (k: Sort) => (sort === k ? (order === "asc" ? "ascending" : "descending") : "none") as "ascending" | "descending" | "none";
  const arrow = (k: Sort) => (sort === k ? (order === "desc" ? " ↓" : " ↑") : "");
  return (
    <>
      <div id="flight-list" className="list-box">
        <div className="list-inner">
          <div className="cols thead" role="row">
            <span role="columnheader">Flagged</span>
            <span role="columnheader" aria-sort={ariaSort("flight")}><button type="button" onClick={() => onSort("flight", "asc")}>Flight{arrow("flight")}</button></span>
            <span>Route</span>
            <span role="columnheader" aria-sort={ariaSort("departure")}><button type="button" onClick={() => onSort("departure", "asc")}>Departs{arrow("departure")}</button></span>
            <span role="columnheader" aria-sort={ariaSort("probability")}><button type="button" onClick={() => onSort("probability", "desc")}>Risk{arrow("probability")}</button></span>
            <span>Main reason</span>
            <span role="columnheader" aria-sort={ariaSort("priority")}><button type="button" title="Later flights on the same plane that a delay would spread to. Sorted by risk and number of later flights." onClick={() => onSort("priority", "desc")}>Later flights{arrow("priority")}</button></span>
          </div>
          {rows?.map((f) => (
            <button key={f.id} type="button" className={`cols trow${activeId === f.id ? " active" : ""}`}
              aria-label={`${f.airline} ${f.flight_number}, ${f.origin_name} to ${f.destination_name}, departs ${f.scheduled_departure_label}, ${f.risk_tier} risk, about ${oneIn(f.delay_probability)} flights like it late${isFlagged(f.id) ? ", flagged for review" : ""}. Open details.`}
              onClick={() => onOpen(f.id)}>
              <span className="flag" aria-hidden="true" style={{ textAlign: "center" }}>{isFlagged(f.id) ? "⚑" : ""}</span>
              <span><span className="strong">{f.airline} {f.flight_number}</span><span className="sub">{f.airline_name}</span></span>
              <span><span style={{ display: "block" }}>{f.origin} → {f.destination}</span><span className="sub">{f.origin_name} to {f.destination_name}</span></span>
              <span className="tabular">{f.scheduled_departure_label}</span>
              <span className="row"><RiskBadge tier={f.risk_tier} /></span>
              <span style={{ color: "var(--ink-2)" }}>{f.main_reason}</span>
              <span style={{ color: "var(--ink-2)" }}>{f.impact}</span>
            </button>
          ))}
          {rows && rows.length === 0 && (
            <div className="empty">No flights match. <button type="button" className="link-btn" onClick={onClearFilters}>Clear filters</button></div>
          )}
        </div>
      </div>
      <div className="list-foot">
        <span className="spacer">Click a flight to see why it&apos;s flagged and what to do.</span>
        <button type="button" className="ghost-btn" onClick={() => scrollToId("flight-list", "top")}>↑ Top of list</button>
        <button type="button" className="ghost-btn" onClick={() => scrollToId("flight-list", "bottom")}>↓ Bottom of list</button>
      </div>
    </>
  );
}
