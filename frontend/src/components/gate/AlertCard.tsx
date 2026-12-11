"use client";

import { TIER_COLORS, dateShort, oneIn, ordinal, vsUsual } from "@/lib/format";
import type { FlightAlert } from "@/lib/types";
import PlaneToday from "../PlaneToday";
import Reasons from "../Reasons";

interface Props {
  alert: FlightAlert;
  done: Record<string, boolean>;
  onToggleTask: (index: number) => void;
  onDraftAnnouncement: () => void;
}

/** Gate agent flight card: risk banner, top 3 reasons, and the tier's action checklist. */
export default function AlertCard({ alert: a, done, onToggleTask, onDraftAnnouncement }: Props) {
  const c = TIER_COLORS[a.risk_tier];
  const doneCount = a.gate_actions.filter((_, i) => done[`${a.id}:${i}`]).length;
  const tight = a.connections.filter((p) => p.tight).length;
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
        <span className="banner-num" style={{ fontSize: 44 }}>{a.risk_tier}</span>
        <span style={{ flex: 1 }}><b style={{ display: "block", fontSize: 16 }}>About {oneIn(a.delay_probability)} flights like this arrive 15+ min late</b>{vsUsual(a.delay_probability, a.route_delay_rate)}</span>
        <span className="banner-side">Route usually<b>{oneIn(a.route_delay_rate)}</b></span>
      </div>
      <div className="row wrap" style={{ alignItems: "flex-start", gap: 24, padding: "4px 24px 24px" }}>
        <div style={{ flex: "1 1 240px", minWidth: 0 }}>
          <h3 className="h3">{a.risk_tier === "Low" ? "Why it's low" : "Why it's flagged"}</h3>
          <Reasons drivers={a.top_drivers} />
          <h3 className="h3" style={{ marginTop: 16 }}>This plane today</h3>
          <PlaneToday plane={a.plane_today} />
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
                <input type="checkbox" checked={!!done[k]} onChange={() => onToggleTask(i)} />
                <span>{t}</span>
              </label>
            );
          })}
          <button type="button" className="btn dark" style={{ width: "100%", marginTop: 16 }} onClick={onDraftAnnouncement}>Draft a passenger announcement</button>
        </div>
      </div>
      <div style={{ padding: "0 24px 20px" }}>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h3 className="h3">Connecting passengers</h3>
          <span className="note" style={{ fontSize: 12 }}>{tight} with under 45 min to connect</span>
        </div>
        {a.connections.length === 0 ? <p className="note">No connecting passengers on this flight.</p> : (
          <div role="table" aria-label="Connecting passengers" style={{ fontSize: 14 }}>
            {a.connections.map((p) => (
              <div role="row" key={p.passenger} className="row" style={{ gap: 12, padding: "7px 10px", borderRadius: 8, marginTop: 4,
                background: p.tight ? "var(--high-bg)" : "transparent", color: p.tight ? "var(--high-fg)" : undefined }}>
                <span role="cell" style={{ flex: "1 1 130px" }}><b>{p.passenger}</b> · seat {p.seat}</span>
                <span role="cell" style={{ flex: "1 1 200px" }}>{p.next_flight} to {p.next_destination}, departs {p.next_departure_label}</span>
                <span role="cell" className="tabular" style={{ fontWeight: p.tight ? 700 : 400 }}>{p.connection_minutes} min</span>
              </div>
            ))}
          </div>
        )}
      </div>
      <p className="note" style={{ margin: 0, padding: "12px 24px", background: "#FAFAFB", borderTop: "1px solid var(--line-2)", fontSize: 12 }}>
        A risk estimate, not a confirmed delay. Passengers are made-up sample data; their connecting flights are real {a.airline_name} flights from the schedule. Gate numbers are not available, so this lists every {a.airline_name} departure from {a.origin_name}.
      </p>
    </section>
  );
}
