"use client";

import { hourRange, oneIn, pct } from "@/lib/format";
import type { Summary } from "@/lib/types";

interface Props {
  summary: Summary | null;
  flaggedCount: number;
  canReview: boolean;
  onSeeAll: () => void;
  onReview: () => void;
  onShowFlagged: () => void;
  onRiskiestFirst: () => void;
  onPeak: () => void;
}

/** Four KPIs, each with an action (total, high-risk count & share, average probability, riskiest hub/hour). */
export default function KpiStrip({ summary: s, flaggedCount, canReview, onSeeAll, onReview, onShowFlagged, onRiskiestFirst, onPeak }: Props) {
  const nHigh = s?.high_risk_count ?? 0;
  return (
    <section className="card kpis" aria-label="Summary">
      <div className="kpi">
        <div style={{ color: "var(--muted)" }}>Scheduled flights</div>
        <div className="kpi-value">{s?.total_flights ?? "—"}</div>
        <button type="button" className="pill-btn" onClick={onSeeAll}>See all flights →</button>
      </div>
      <div className="kpi">
        <div style={{ color: "var(--muted)" }}>High risk</div>
        <div className="kpi-value">{nHigh}</div>
        <span className="badge high">{pct(s?.high_risk_share)} of flights</span>
        <div className="row wrap" style={{ gap: 6 }}>
          <button type="button" className="pill-btn high" disabled={!canReview} onClick={onReview}>Go through high-risk flights →</button>
          {flaggedCount > 0 && <button type="button" className="pill-btn" onClick={onShowFlagged}>⚑ {flaggedCount} flagged</button>}
        </div>
      </div>
      <div className="kpi">
        <div style={{ color: "var(--muted)" }}>Flights expected late</div>
        <div className="kpi-value">{oneIn(s?.avg_delay_probability)}</div>
        <span className="badge blue">Routes usually {oneIn(s?.avg_route_delay_rate)}</span>
        <button type="button" className="pill-btn" onClick={onRiskiestFirst}>Riskiest first →</button>
      </div>
      <div className="kpi" style={{ boxShadow: "none" }}>
        <div style={{ color: "var(--muted)" }}>Riskiest hour</div>
        <div className="kpi-value">{s?.peak ? hourRange(s.peak.hour) : "—"}</div>
        <span className="badge high">{s?.peak ? `${s.peak.airport_name} · about ${oneIn(s.peak.delay_probability)} late` : "No flights"}</span>
        <button type="button" className="pill-btn" disabled={!s?.peak} onClick={onPeak}>Show those flights →</button>
      </div>
    </section>
  );
}
