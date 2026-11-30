"use client";

import { TIER_COLORS, dateShort, ordinal, pct } from "@/lib/format";
import type { FlightAlert } from "@/lib/types";
import Reasons from "../Reasons";

interface Props {
  alert: FlightAlert;
  done: Record<string, boolean>;
  onToggleTask: (key: string) => void;
  onDraftAnnouncement: () => void;
}

/** Gate agent flight card: risk banner, top 3 reasons, and the tier's action checklist. */
export default function AlertCard({ alert: a, done, onToggleTask, onDraftAnnouncement }: Props) {
  const c = TIER_COLORS[a.risk_tier];
  const doneCount = a.gate_actions.filter((_, i) => done[`${a.id}:${i}`]).length;
  return (
    <section className="card gate-detail" aria-label="Selected flight">
      <div style={{ padding: "22px 24px 0" }}>
        <div className="note">{a.airline_name} · {a.airline} {a.flight_number}</div>
        <h2 className="panel-title" style={{ fontSize: 28 }}>{a.origin_name} → {a.destination_name}</h2>
        <div style={{ color: "var(--muted)", marginTop: 2 }}>
          {dateShort(a.date)} · departs {a.scheduled_departure_label} · lands {a.scheduled_arrival_label} local · plane {a.tail_number}, {ordinal(a.leg_of_day)} trip today
        </div>
      </div>
      <div className="banner" style={{ background: c.bg, color: c.fg }}>
        <span className="banner-num" style={{ fontSize: 64 }}>{pct(a.delay_probability)}</span>
        <span style={{ flex: 1 }}><b style={{ display: "block", fontSize: 16 }}>{a.risk_tier} risk</b>chance of arriving 15+ min late</span>
        <span className="banner-side">Route usually<b>{pct(a.route_delay_rate)}</b></span>
      </div>
      <div className="row wrap" style={{ alignItems: "flex-start", gap: 24, padding: "4px 24px 24px" }}>
        <div style={{ flex: "1 1 240px", minWidth: 0 }}>
          <h3 className="h3">{a.risk_tier === "Low" ? "Why it's low" : "Why it's flagged"}</h3>
          <Reasons drivers={a.top_drivers} />
        </div>
        <div style={{ flex: "1 1 240px", minWidth: 0 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h3 className="h3">{a.risk_tier === "Low" ? "Boarding" : "Before boarding"}</h3>
            <span className="note" style={{ fontSize: 12 }}>{doneCount} of {a.gate_actions.length} done</span>
          </div>
          {a.gate_actions.map((t, i) => {
            const k = `${a.id}:${i}`;
            return (
              <label key={k} className={`task${done[k] ? " done" : ""}`} style={{ minHeight: 46 }}>
                <input type="checkbox" checked={!!done[k]} onChange={() => onToggleTask(k)} />
                <span>{t}</span>
              </label>
            );
          })}
          <button type="button" className="btn dark" style={{ width: "100%", marginTop: 16 }} onClick={onDraftAnnouncement}>Draft a passenger announcement</button>
        </div>
      </div>
      <p className="note" style={{ margin: 0, padding: "12px 24px", background: "#FAFAFB", borderTop: "1px solid var(--line-2)", fontSize: 12 }}>
        A risk estimate, not a confirmed delay. Passenger connections come from the airline&apos;s booking system, not the DOT data. The DOT data has no gate numbers, so this lists every American departure from O&apos;Hare.
      </p>
    </section>
  );
}
