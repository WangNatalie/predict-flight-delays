"use client";

import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { DAYS, MONTHS, TIER_COLORS, addDays, dateShort, duration, in2015, minutesLabel, ordinal, parseDate, pct, points, toHHMM, toMinutes, weekdayIndex } from '@/lib/format';
import { IconReset } from '../Icons';
import RiskBadge from '../RiskBadge';
import type { FlightRow, Prediction } from '@/lib/types';
import { useApp } from '../AppShell';

const LABELS: Record<string, string> = {
  DEP_HOUR: 'Departure hour', DAY_OF_WEEK: 'Day of the week', MONTH: 'Month', LEG_OF_DAY: "Plane's trip number",
  ORIGIN_VOLUME: 'Busyness at origin', DEST_VOLUME: 'Busyness at destination', ROUTE_RATE: 'Route record', AIRLINE: 'Airline', DISTANCE: 'Distance',
};
const ORDER = ['DEP_HOUR', 'DAY_OF_WEEK', 'MONTH', 'LEG_OF_DAY', 'ORIGIN_VOLUME', 'DEST_VOLUME', 'ROUTE_RATE', 'AIRLINE', 'DISTANCE'];
const CHANGED_KEYS: Record<string, (p: Prediction, ref: { date: string }) => boolean> = {
  MONTH: (p) => p.model_input.MONTH !== parseDate(p.scheduled.date).getMonth() + 1,
  DAY: (p) => `${p.model_input.MONTH}-${p.model_input.DAY}` !== `${parseDate(p.scheduled.date).getMonth() + 1}-${parseDate(p.scheduled.date).getDate()}`,
  DAY_OF_WEEK: (p) => p.model_input.DAY_OF_WEEK !== weekdayIndex(p.scheduled.date) + 1,
  SCHEDULED_DEPARTURE: (p) => p.model_input.SCHEDULED_DEPARTURE !== p.scheduled.scheduled_departure,
  SCHEDULED_ARRIVAL: (p) => p.model_input.SCHEDULED_DEPARTURE !== p.scheduled.scheduled_departure,
  LEG_OF_DAY: (p) => p.model_input.LEG_OF_DAY !== p.scheduled.leg_of_day,
};

export default function WhatIfSimulator() {
  const { meta, seed, setContextFlight } = useApp();
  const [flightId, setFlightId] = useState(seed?.flightId ?? meta.flights[0].id);
  const [date, setDate] = useState(seed?.date ?? meta.replay.date);
  const [mins, setMins] = useState(seed ? toMinutes(seed.departure) : 480);
  const [leg, setLeg] = useState(seed?.leg ?? 4);
  const [flight, setFlight] = useState<FlightRow | null>(null);
  const [pred, setPred] = useState<Prediction | null>(null);
  const [error, setError] = useState<string | null>(null);

  const keepSeedInputs = useRef(!!seed);

  // Load the flight's schedule and reset the inputs to it; the first seeded load keeps the seed's inputs.
  useEffect(() => {
    let stale = false;
    api.alert(flightId, meta.replay.date).then((f) => {
      if (stale) return;
      setFlight(f);
      if (keepSeedInputs.current) keepSeedInputs.current = false;
      else { setMins(toMinutes(f.scheduled_departure)); setLeg(f.leg_of_day); setDate(meta.replay.date); }
    }).catch((e: Error) => { if (!stale) setError(e.message); });
    return () => { stale = true; };
  }, [flightId, meta.replay.date]);

  useEffect(() => { setContextFlight(flightId, date); }, [flightId, date, setContextFlight]);

  const ready = flight?.id === flightId;

  // Re-score after a short pause so dragging the slider stays smooth.
  useEffect(() => {
    if (!ready) return;
    let stale = false;
    const t = window.setTimeout(() => {
      api.predict({ flight_id: flightId, date, scheduled_departure: toHHMM(mins), leg_of_day: leg })
        .then((p) => { if (!stale) { setPred(p); setError(null); } })
        .catch((e: Error) => { if (!stale) setError(e.message); });
    }, 120);
    return () => { stale = true; window.clearTimeout(t); };
  }, [ready, flightId, date, mins, leg]);

  const pickFlight = (id: string) => { setFlight(null); setPred(null); setFlightId(id); };
  const reset = () => { if (flight) { setMins(toMinutes(flight.scheduled_departure)); setLeg(flight.leg_of_day); setDate(meta.replay.date); } };

  const wi = weekdayIndex(date);
  const week = useMemo(() => DAYS.map((name, i) => {
    const d = addDays(date, i - wi);
    return { iso: d, label: name.slice(0, 3), sub: `${parseDate(d).getDate()} ${MONTHS[parseDate(d).getMonth()].slice(0, 3)}`, on: i === wi, ok: meta.dates ? meta.dates.includes(d) : in2015(d) };
  }), [date, wi, meta.dates]);

  const p0 = pred?.scheduled.delay_probability ?? 0, p1 = pred?.prediction.delay_probability ?? 0;
  const delta = Math.round(p1 * 100) - Math.round(p0 * 100);
  const same = !!flight && mins === toMinutes(flight.scheduled_departure) && leg === flight.leg_of_day && date === meta.replay.date;
  const sentence = !pred ? '' : same ? 'This is the real schedule. Change an input to compare.'
    : delta === 0 ? 'Your change leaves the chance of delay the same.'
    : `Your change ${delta < 0 ? 'lowers' : 'raises'} the chance of delay by ${Math.abs(delta)} points.${pred.scheduled.risk_tier !== pred.prediction.risk_tier ? ` It moves from ${pred.scheduled.risk_tier} to ${pred.prediction.risk_tier} risk.` : ''}`;
  // Scale bars to the curve so thresholds stay readable on the calibrated (low) probability range.
  const chartMax = pred ? Math.max(0.4, ...pred.hourly_curve.map((c) => c.delay_probability)) * 1.15 : 1;
  const lineAt = (v: number) => `${Math.round((v / chartMax) * 1000) / 10}%`;
  const arrival = pred ? Number(pred.model_input.SCHEDULED_ARRIVAL) : 0;
  const tone = delta < 0 ? TIER_COLORS.Low : delta > 0 ? TIER_COLORS.High : null;

  return (
    <>
      <div className="eyebrow">Planner tool</div>
      <h1 className="title">What-if simulator</h1>
      <p className="lede">Change a flight&apos;s schedule inputs and the model re-scores it. Only schedule fields can change; route, airline and distance stay fixed because they define the flight.</p>
      {error && <div className="error">Can&apos;t reach the API ({error}).</div>}

      <div className="split">
        <section className="card inputs" aria-label="Inputs">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h2 className="h2">Inputs</h2>
            <button type="button" className="pill-btn" style={{ marginTop: 0, display: 'inline-flex', alignItems: 'center', gap: 6, minHeight: 36 }} onClick={reset}>
              <IconReset />Reset to real schedule
            </button>
          </div>
          <label className="field">Flight
            <select value={flightId} onChange={(e) => pickFlight(e.target.value)}>
              {meta.airlines.map((a) => (
                <optgroup key={a.code} label={a.short}>
                  {meta.flights.filter((f) => f.airline === a.code).map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
                </optgroup>
              ))}
            </select>
          </label>
          {flight && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <div className="info-tile"><span className="sub">Route</span><b style={{ fontWeight: 500 }}>{flight.origin} → {flight.destination}</b></div>
              <div className="info-tile"><span className="sub">Distance · flight time</span><b style={{ fontWeight: 500 }}>{flight.distance} mi · {duration(flight.scheduled_time)}</b></div>
            </div>
          )}
          <label className="field">Date <span className="sub">Any day in the schedule. Sets MONTH, DAY and DAY_OF_WEEK.</span>
            <input type="date" min={meta.dates?.[0] ?? "2015-01-01"} max={meta.dates?.at(-1) ?? "2015-12-31"} value={date}
              onChange={(e) => e.target.value && (meta.dates ? meta.dates.includes(e.target.value) : in2015(e.target.value)) && setDate(e.target.value)} />
          </label>
          <div>
            <div className="field" style={{ marginBottom: 6 }}>Same week, another day</div>
            <div className="week" role="group" aria-label="Day of week" style={{ display: 'grid', gridTemplateColumns: 'repeat(7, minmax(0, 1fr))', background: 'var(--chip)' }}>
              {week.map((d) => (
                <button key={d.iso} type="button" className="day" aria-pressed={d.on} disabled={!d.ok} onClick={() => setDate(d.iso)} style={{ minHeight: 44 }}>
                  {d.label}<small style={{ fontWeight: 400 }}>{d.sub}</small>
                </button>
              ))}
            </div>
          </div>
          <div>
            <label htmlFor="dep" className="range-head">Scheduled departure <b>{minutesLabel(mins)}</b></label>
            <input id="dep" type="range" min={0} max={1425} step={15} value={mins} onChange={(e) => setMins(+e.target.value)} />
            <div className="row note" style={{ justifyContent: 'space-between', fontSize: 12 }}><span>00:00</span><span>12:00</span><span>23:45</span></div>
            {pred && flight && <div className="note" style={{ fontSize: 12, marginTop: 4 }}>Arrival moves with it: {String(Math.floor(arrival / 100)).padStart(2, '0')}:{String(arrival % 100).padStart(2, '0')} local at {flight.destination}.</div>}
          </div>
          <div>
            <label htmlFor="leg" className="range-head">Plane&apos;s trip number that day <b>{ordinal(leg)}</b></label>
            <input id="leg" type="range" min={1} max={6} step={1} value={leg} onChange={(e) => setLeg(+e.target.value)} />
            <div className="note" style={{ fontSize: 12 }}>Counted from TAIL_NUMBER. Later trips inherit earlier delays.</div>
          </div>
        </section>

        {pred && (
          <div className="results">
            <section className="card compare" aria-live="polite">
              <div>
                <div className="note">As scheduled · {dateShort(pred.scheduled.date).slice(0, -5)}, {flight?.scheduled_departure_label}</div>
                <div className="row" style={{ marginTop: 4 }}><span className="big" style={{ color: 'var(--muted)' }}>{pct(p0)}</span><RiskBadge tier={pred.scheduled.risk_tier} /></div>
              </div>
              <div>
                <div className="note">With your change · {dateShort(date).slice(0, -5)}, {minutesLabel(mins)}</div>
                <div className="row" style={{ marginTop: 4 }}><span className="big">{pct(p1)}</span><RiskBadge tier={pred.prediction.risk_tier} /></div>
              </div>
              <div style={{ flex: '1 1 160px', background: tone?.bg ?? '#fff', color: tone?.fg ?? 'var(--ink)', boxShadow: 'none' }}>
                <div className="note">Difference</div>
                <div className="big" style={{ marginTop: 4 }}>{delta === 0 ? '0' : delta > 0 ? `+${delta}` : `−${-delta}`}</div>
                <div className="note" style={{ fontSize: 12 }}>percentage points</div>
              </div>
              <p style={{ flex: '1 1 100%', padding: '12px 22px', borderTop: '1px solid var(--line-2)', color: 'var(--ink-2)' }}>
                {sentence} <b>Lowest risk within 4 hours of the real time: {String(pred.best_nearby.hour).padStart(2, '0')}:00 ({pct(pred.best_nearby.delay_probability)}).</b>
              </p>
              {pred.aircraft_conflicts.map((c) => (
                <p key={c} role="alert" className="error" style={{ flex: '1 1 100%', margin: '0 22px 14px' }}><b>Schedule conflict:</b> {c}</p>
              ))}
            </section>

            <section className="card card-pad">
              <div className="row wrap" style={{ justifyContent: 'space-between' }}>
                <h2 className="h2">Chance of delay at every departure hour · {dateShort(date)}</h2>
                <div className="legend">
                  <span><i className="swatch" style={{ background: 'var(--ink)' }} />Your pick</span>
                  {(['High', 'Medium', 'Low'] as const).map((t) => <span key={t}><i className="swatch" style={{ background: TIER_COLORS[t].fill }} />{t}</span>)}
                </div>
              </div>
              <div className="chart" role="img" aria-label={`Bar chart of the chance of delay at each departure hour on ${dateShort(date)}`}>
                {pred.hourly_curve.map((c) => {
                  const on = c.hour === Math.floor(mins / 60);
                  return (
                    <span key={c.hour} className="bar-slot" title={`${String(c.hour).padStart(2, '0')}:${String(mins % 60).padStart(2, '0')} → ${pct(c.delay_probability)}`}>
                      <span className="bar" style={{ height: `${Math.round((c.delay_probability / chartMax) * 100)}%`, background: on ? 'var(--ink)' : TIER_COLORS[c.risk_tier].fill, opacity: c.hour < 5 && !on ? 0.45 : 1 }} />
                    </span>
                  );
                })}
                <span className="threshold" style={{ bottom: lineAt(meta.thresholds.high), borderColor: '#A3341F' }} />
                <span className="threshold-tag" style={{ bottom: `calc(${lineAt(meta.thresholds.high)} + 3px)`, color: '#A3341F' }}>High ≥ {pct(meta.thresholds.high)}</span>
                <span className="threshold" style={{ bottom: lineAt(meta.thresholds.medium), borderColor: '#7A4D00' }} />
                <span className="threshold-tag" style={{ bottom: `calc(${lineAt(meta.thresholds.medium)} + 3px)`, color: '#7A4D00' }}>Medium ≥ {pct(meta.thresholds.medium)}</span>
              </div>
              <div className="axis">
                {pred.hourly_curve.map((c) => <span key={c.hour} style={{ color: c.hour === Math.floor(mins / 60) ? 'var(--ink)' : undefined, fontWeight: c.hour === Math.floor(mins / 60) ? 600 : 400 }}>{String(c.hour).padStart(2, '0')}</span>)}
              </div>
              <p className="note" style={{ fontSize: 12, marginTop: 10 }}>Faded bars before 05:00: few flights leave then in the 2015 data, so those scores are less certain.</p>
            </section>

            <section className="card card-pad">
              <h2 className="h2">How each input moves the score</h2>
              <p className="note" style={{ marginTop: 4 }}>Every flight starts from the model baseline of {pct(pred.base_rate)}. Each input adds or removes percentage points (SHAP values).</p>
              <div className="breakdown">
                <span className="head">Input</span><span className="head right">As scheduled</span><span className="head right">Your change</span><span className="head right">Shift</span>
                {ORDER.map((k) => {
                  const c = pred.contributions.find((x) => x.feature === k)!;
                  const d = c.changed - c.scheduled;
                  return [
                    <span key={`${k}l`}><span style={{ display: 'block' }}>{LABELS[k]}</span><span className="sub" style={{ fontSize: 11 }}>{c.column}</span></span>,
                    <span key={`${k}a`} className="right tabular">{points(c.scheduled)} pts</span>,
                    <span key={`${k}b`} className="right tabular" style={{ fontWeight: 600 }}>{points(c.changed)} pts</span>,
                    <span key={`${k}d`} className="right" style={{ fontWeight: 600, color: Math.abs(d) < 0.005 ? '#6B7080' : d < 0 ? '#1F6A43' : '#A3341F' }}>{Math.abs(d) < 0.005 ? '—' : points(d)}</span>,
                  ];
                })}
                <span style={{ fontWeight: 600, borderBottom: 0 }}>Chance of arriving 15+ min late</span>
                <span className="right" style={{ fontWeight: 600, borderBottom: 0 }}>{pct(p0)}</span>
                <span className="right" style={{ fontWeight: 600, borderBottom: 0 }}>{pct(p1)}</span>
                <span className="right" style={{ fontWeight: 600, borderBottom: 0 }}>{delta === 0 ? '0' : delta > 0 ? `+${delta}` : `−${-delta}`}</span>
              </div>
            </section>

            <section className="card card-pad">
              <h2 className="h2">Row sent to the model</h2>
              <p className="note" style={{ marginTop: 4 }}>Same columns as flights.csv. Changed values are highlighted.</p>
              <div className="inputs-grid">
                {Object.entries(pred.model_input).map(([k, v]) => (
                  <div key={k} className={`input-tile${CHANGED_KEYS[k]?.(pred, { date }) ? ' changed' : ''}`}>
                    <span className="sub" style={{ fontSize: 11 }}>{k}</span>
                    <b className="tabular" style={{ fontWeight: 600 }}>{['SCHEDULED_DEPARTURE', 'SCHEDULED_ARRIVAL'].includes(k) ? String(v).padStart(4, '0') : String(v)}</b>
                  </div>
                ))}
              </div>
              {parseDate(date).getMonth() === 9 && (
                <p className="note" style={{ fontSize: 12, marginTop: 10, background: '#FFF6E6', color: '#7A4D00', borderRadius: 8, padding: '8px 10px' }}>
                  October rows in the raw file use 5-digit airport IDs. The pipeline maps them to IATA codes with the DOT crosswalk before scoring.
                </p>
              )}
            </section>
          </div>
        )}
      </div>
    </>
  );
}
