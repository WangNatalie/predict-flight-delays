"use client";

import { TIER_COLORS, h12, hourRange, pct, tierOf } from "@/lib/format";
import type { Meta, Summary } from "@/lib/types";

interface Props {
  summary: Summary;
  thresholds: Meta["thresholds"];
  airport: string;
  hour: number | null;
  onPick: (airport: string, hour: number) => void;
  onClear: () => void;
}

/** Airport x departure-hour risk matrix. Click a cell to filter the list; click it again to clear. */
export default function RiskHeatmap({ summary: s, thresholds, airport, hour, onPick, onClear }: Props) {
  return (
    <section className="card card-pad" style={{ marginTop: 12 }}>
      <div className="row wrap" style={{ justifyContent: "space-between", alignItems: "flex-end" }}>
        <div>
          <h2 className="h2">Delay risk by hour at the busiest airports</h2>
          <p className="note" style={{ marginTop: 4 }}>
            Average chance of arriving 15+ min late for flights leaving that airport in that hour. Click a cell to see those flights; click it again to clear.
          </p>
        </div>
        <div className="legend">
          <span><i className="swatch" style={{ background: TIER_COLORS.Low.bg, border: `1px solid ${TIER_COLORS.Low.line}` }} />Low &lt; {pct(thresholds.medium)}</span>
          <span><i className="swatch" style={{ background: TIER_COLORS.Medium.bg, border: `1px solid ${TIER_COLORS.Medium.line}` }} />Medium</span>
          <span><i className="swatch" style={{ background: TIER_COLORS.High.bg, border: `1px solid ${TIER_COLORS.High.line}` }} />High ≥ {pct(thresholds.high)}</span>
        </div>
      </div>
      <div className="heat">
        <div className="heat-grid">
          <span className="heat-hour" style={{ textAlign: "left", alignSelf: "end" }}>Departs at →</span>
          {s.heatmap.hours.map((h) => (
            <span key={h} className="heat-hour">{h % 3 === 0 || h === 5 ? h12(h).replace(" ", "").toLowerCase() : ""}</span>
          ))}
          {s.heatmap.rows.map((r) => {
            const dim = airport !== "All" && airport !== r.airport;
            return [
              <span key={r.airport} className={`heat-label${dim ? " dim" : ""}`}>{r.airport_name} · {r.airport}</span>,
              ...r.values.map((v, i) => {
                const h = s.heatmap.hours[i];
                if (v === null) return <span key={`${r.airport}${h}`} className={`heat-cell${dim ? " dim" : ""}`} title={`${r.airport_name}, ${hourRange(h)}: no departures`} />;
                const t = tierOf(v, thresholds), c = TIER_COLORS[t];
                const on = airport === r.airport && hour === h;
                const tip = `${r.airport_name}, ${hourRange(h)}: ${pct(v)} average chance of delay, ${t} risk. ${on ? "Click again to show all flights." : "Show these flights."}`;
                return (
                  <button key={`${r.airport}${h}`} type="button" title={tip} aria-label={tip} aria-pressed={on}
                    className={`heat-cell tabular${on ? " selected" : ""}${dim ? " dim" : ""}`}
                    style={{ background: c.bg, color: c.fg, borderColor: on ? undefined : c.line }}
                    onClick={() => (on ? onClear() : onPick(r.airport, h))}>
                    {Math.round(v * 100)}
                  </button>
                );
              }),
            ];
          })}
        </div>
      </div>
    </section>
  );
}
