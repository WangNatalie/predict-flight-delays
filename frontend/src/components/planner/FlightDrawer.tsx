"use client";

import { useState } from 'react';
import { api } from '@/lib/api';
import { TIER_COLORS, dateShort, duration, oneIn, ordinal, points, vsUsual } from '@/lib/format';
import PlaneToday from '../PlaneToday';
import type { FlightAlert } from '@/lib/types';
import { IconClose, IconLeft, IconRight } from '../Icons';
import Reasons from '../Reasons';

export interface ReviewState {
  position: number; // 1-based
  count: number;
  onPrev: () => void;
  onNext: () => void;
}

interface Props {
  alert: FlightAlert;
  review: ReviewState | null;
  flagged: boolean;
  onToggleFlag: () => void;
  onClose: () => void;
  onTryTime: () => void;
  onAsk: () => void;
}

export default function FlightDrawer({ alert: a, review, flagged, onToggleFlag, onClose, onTryTime, onAsk }: Props) {
  const [done, setDone] = useState(() => new Set(a.planner_done_actions.map((t) => t.index)));
  const tick = (i: number, on: boolean) => {
    const next = new Set(done);
    if (on) next.add(i); else next.delete(i);
    setDone(next);
    api.setAction(a.id, i, on, 'planner').catch(() => setDone(done));
  };
  const [showFacts, setShowFacts] = useState(false);
  const [showCalc, setShowCalc] = useState(false);
  const c = TIER_COLORS[a.risk_tier];
  const name = `${a.airline} ${a.flight_number}`;

  return (
    <>
      <div className="scrim" aria-hidden="true" onClick={onClose} />
      <aside className="panel" role="dialog" aria-label={`${name} details`}>
        {review && (
          <div className="review-bar">
            <span style={{ flex: 1 }}><b>High-risk flights</b> · {review.position} of {review.count}</span>
            <button type="button" onClick={review.onPrev} aria-label="Previous flight"><IconLeft color="#A3341F" /></button>
            <button type="button" onClick={review.onNext} aria-label="Next flight"><IconRight color="#A3341F" /></button>
          </div>
        )}
        <div className="panel-head">
          <div>
            <div className="note">{name} · {a.airline_name}</div>
            <h2 className="panel-title">{a.origin_name} → {a.destination_name}</h2>
            <div style={{ color: 'var(--muted)', marginTop: 2 }}>
              {dateShort(a.date)} · departs {a.scheduled_departure_label} · lands {a.scheduled_arrival_label} local
            </div>
          </div>
          <button type="button" className="icon-btn ghost" onClick={onClose} aria-label="Close flight details"><IconClose /></button>
        </div>

        <div className="banner" style={{ background: c.bg, color: c.fg }}>
          <span className="banner-num" style={{ fontSize: 40 }}>{a.risk_tier}</span>
          <span style={{ flex: 1 }}><b style={{ display: 'block', fontSize: 15 }}>About {oneIn(a.delay_probability)} flights like this arrive 15+ min late</b>{vsUsual(a.delay_probability, a.route_delay_rate)}</span>
          <span className="banner-side">Route usually<b>{oneIn(a.route_delay_rate)}</b></span>
        </div>

        <div className="panel-body">
          <section>
            <h3 className="h3">{a.risk_tier === 'Low' ? "Why it's low" : "Why it's flagged"}</h3>
            <Reasons drivers={a.top_drivers} />
          </section>
          <section>
            <h3 className="h3">This plane today</h3>
            <PlaneToday plane={a.plane_today} />
          </section>
          <section>
            <h3 className="h3">Suggested actions</h3>
            {a.planner_actions.map((t, i) => (
              <label key={t} className="task"><input type="checkbox" checked={done.has(i)} onChange={(e) => tick(i, e.target.checked)} /><span>{t}</span></label>
            ))}
          </section>
          <section style={{ borderTop: '1px solid var(--line-2)', paddingTop: 6 }}>
            <button type="button" className="link-btn" aria-expanded={showFacts} onClick={() => setShowFacts(!showFacts)}>
              {showFacts ? 'Hide flight details' : 'More flight details'}
            </button>
            {showFacts && (
              <div className="facts">
                <div><span className="sub">Plane</span>{a.tail_number} · {ordinal(a.leg_of_day)} trip today</div>
                <div><span className="sub">Flight time · distance</span>{duration(a.scheduled_time)} · {a.distance} mi</div>
                <div><span className="sub">Airports</span>{a.origin} → {a.destination}</div>
                <div><span className="sub">Airline</span>{a.airline_name}</div>
              </div>
            )}
            <div />
            <button type="button" className="link-btn" aria-expanded={showCalc} onClick={() => setShowCalc(!showCalc)}>
              {showCalc ? 'Hide the calculation' : 'How was this calculated?'}
            </button>
            {showCalc && (
              <>
                <p className="note" style={{ fontSize: 12, margin: '4px 0 6px', lineHeight: 1.5 }}>
                  Each fact about this flight raises or lowers its risk.
                </p>
                {a.contributions.map((d) => (
                  <div key={d.feature} className="contrib">
                    <span>{d.label}</span>
                    <span className="right" style={{ fontWeight: 600, color: d.impact > 0 ? '#A3341F' : d.impact < 0 ? '#1F6A43' : '#6B7080' }}>
                      {points(d.impact)} pts
                    </span>
                  </div>
                ))}
              </>
            )}
          </section>
        </div>

        <div className="panel-foot">
          <div className="row">
            <button type="button" className={flagged ? 'btn' : 'btn danger'} aria-pressed={flagged} onClick={onToggleFlag}>
              {flagged ? '⚑ Flagged · remove flag' : '⚑ Flag for review'}
            </button>
            {review && (
              <button type="button" className="btn" onClick={review.onNext}>
                {review.position === review.count ? 'Finish' : 'Next flight →'}
              </button>
            )}
          </div>
          <div className="row">
            <button type="button" className="btn" onClick={onTryTime}>Try a different time</button>
            <button type="button" className="btn" onClick={onAsk}>Ask about this flight</button>
          </div>
        </div>
      </aside>
    </>
  );
}
