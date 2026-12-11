"use client";

import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { dateLong, dateShort, hourRange, scrollToId } from "@/lib/format";
import type { Tier } from "@/lib/types";
import { useApp } from "../AppShell";
import DayPicker from "./DayPicker";
import FilterBar, { type Filters } from "./FilterBar";
import FlightDrawer from "./FlightDrawer";
import FlightTable, { type Sort } from "./FlightTable";
import KpiStrip from "./KpiStrip";
import RiskHeatmap from "./RiskHeatmap";

const NO_FILTERS: Filters = { airline: "All", airport: "All", origin: "All", hour: null, tier: "All", q: "", flagged: false };

/** Operations planner overview: day picker, KPIs, heatmap, flight list, flight drawer and review mode. */
export default function PlannerOverview() {
  const { meta, setPanelOpen, setContextFlight, openAssistant, openWhatIf } = useApp();
  const [date, setDate] = useState(meta.replay.date);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [sort, setSort] = useState<Sort>("priority");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [flightId, setFlightId] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  // Flag changes not yet confirmed by the API, shown at once
  const [pendingFlags, setPendingFlags] = useState<Record<string, boolean>>({});
  const [flagVersion, setFlagVersion] = useState(0);

  const { airline, airport, origin, hour, tier, q, flagged } = filters;
  const base = { date, airline, airport, origin, hour };
  const summary = useApi(() => api.summary(base), JSON.stringify(base));
  const listParams = { ...base, risk_tier: tier === "All" ? undefined : tier, q, flagged: flagged || undefined, sort, order };
  const list = useApi(() => api.flights(listParams), JSON.stringify(listParams) + (flagged ? flagVersion : ""));
  const flaggedList = useApi(() => api.flights({ date, flagged: true, limit: 1000 }), `${date}|${flagVersion}`);
  const highParams = { ...base, risk_tier: "High" as Tier, sort: "priority" as Sort, order: "desc" as const, limit: 1000 };
  const highs = useApi(() => api.flights(highParams), JSON.stringify(highParams));
  const alert = useApi(() => api.alert(flightId!, date), `${flightId}|${date}`, !!flightId);

  useEffect(() => { setPanelOpen(!!flightId); setContextFlight(flightId, date); }, [flightId, date, setPanelOpen, setContextFlight]);
  useEffect(() => () => setPanelOpen(false), [setPanelOpen]);

  const s = summary.data;
  const loading = summary.loading || list.loading;
  const queue = highs.data?.items ?? [];
  const nHigh = s?.high_risk_count ?? 0;
  const flaggedIds = new Set(flaggedList.data?.items.map((f) => f.id));
  Object.entries(pendingFlags).forEach(([id, on]) => { if (on) flaggedIds.add(id); else flaggedIds.delete(id); });
  const isFlagged = (id: string) => flaggedIds.has(id);
  const toggleFlag = (id: string) => {
    const on = !isFlagged(id);
    setPendingFlags((p) => ({ ...p, [id]: on }));
    api.setFlag(id, on).then(() => setFlagVersion((v) => v + 1))
      .catch(() => setPendingFlags((p) => { const rest = { ...p }; delete rest[id]; return rest; }));
  };
  const qi = queue.findIndex((f) => f.id === flightId);
  const patch = (p: Partial<Filters>) => setFilters((f) => ({ ...f, ...p }));
  const clearAll = () => setFilters(NO_FILTERS);
  const closeDrawer = () => { setFlightId(null); setReviewing(false); };
  const goQueue = (i: number) => { if (queue.length) setFlightId(queue[(i + queue.length) % queue.length].id); };

  const chips: { label: string; clear: () => void }[] = [];
  if (airline !== "All") chips.push({ label: `Airline: ${meta.airlines.find((a) => a.code === airline)?.name}`, clear: () => patch({ airline: "All" }) });
  if (airport !== "All") chips.push({ label: `Airport: ${meta.airports.find((a) => a.code === airport)?.name}`, clear: () => patch({ airport: "All" }) });
  if (origin !== "All") chips.push({ label: `Departs from: ${meta.airports.find((a) => a.code === origin)?.name}`, clear: () => patch({ origin: "All" }) });
  if (hour !== null) chips.push({ label: `Departs ${hourRange(hour)}`, clear: () => patch({ hour: null }) });
  if (tier !== "All") chips.push({ label: `${tier} risk only`, clear: () => patch({ tier: "All" }) });
  if (q) chips.push({ label: `Search: ${q}`, clear: () => patch({ q: "" }) });
  if (flagged) chips.push({ label: "Flagged for review", clear: () => patch({ flagged: false }) });

  const headline = !s ? "Loading…" : s.total_flights === 0 ? "No flights match these filters"
    : nHigh === 0 ? "No flights look likely to run late" : `${nHigh} ${nHigh === 1 ? "flight is" : "flights are"} likely to run late`;

  return (
    <>
      <div className="row wrap" style={{ justifyContent: "space-between", gap: "10px 16px" }}>
        <div className="eyebrow">{dateLong(date)} · {meta.airlines.length === 1 ? meta.airlines[0].name : `all ${meta.airlines.length} airlines`}</div>
        <DayPicker date={date} dates={meta.dates} onChange={(d) => { setDate(d); closeDrawer(); }} />
      </div>
      <h1 className="title">{headline}</h1>
      {s && s.date !== date ? <p className="lede">Loading flights for {dateShort(date).slice(0, -5)}…</p>
        : s?.peak && <p className="lede">Out of {s.total_flights} flights on {dateShort(date).slice(0, -5)}. Delays are most likely around {hourRange(s.peak.hour)} at {s.peak.airport_name}.</p>}
      {(summary.error || list.error) && <div className="error">Can&apos;t load flight data right now. Try again in a minute.</div>}

      <div className={loading ? "is-loading" : undefined} aria-busy={loading}>
      <KpiStrip summary={s} flaggedCount={flaggedIds.size} canReview={queue.length > 0}
        onShowFlagged={() => { setFilters({ ...NO_FILTERS, flagged: true }); scrollToId("flights"); }}
        onSeeAll={() => { clearAll(); scrollToId("flights"); }}
        onReview={() => { const first = queue[0]; patch({ tier: "High" }); setReviewing(true); setFlightId(first.id); }}
        onRiskiestFirst={() => { setSort("probability"); setOrder("desc"); scrollToId("flights"); scrollToId("flight-list", "top"); }}
        onPeak={() => { if (s?.peak) { patch({ airport: "All", origin: s.peak.airport, hour: s.peak.hour, tier: "All" }); scrollToId("flights"); } }} />

      {s && (
        <RiskHeatmap summary={s} thresholds={meta.thresholds} airport={origin} hour={hour}
          onPick={(ap, h) => { patch({ airport: "All", origin: ap, hour: h, tier: "All" }); scrollToId("flights"); }}
          onClear={() => patch({ origin: "All", hour: null })} />
      )}

      <section id="flights" className="card" style={{ marginTop: 12, overflow: "hidden", scrollMarginTop: 16 }}>
        <FilterBar meta={meta} summary={s} total={list.data?.total ?? 0} filters={filters} chips={chips} onChange={patch} onClearAll={clearAll} />
        <FlightTable rows={list.data?.items ?? null} activeId={flightId} isFlagged={isFlagged} sort={sort} order={order}
          onSort={(k, first) => { if (sort === k) setOrder(order === "asc" ? "desc" : "asc"); else { setSort(k); setOrder(first); } }}
          onOpen={(id) => { setReviewing(false); setFlightId(id); }} onClearFilters={clearAll} />
      </section>
      </div>

      {flightId && alert.data && alert.data.id === flightId && (
        <FlightDrawer
          key={flightId}
          alert={alert.data}
          flagged={isFlagged(flightId)}
          onToggleFlag={() => toggleFlag(flightId)}
          review={reviewing && qi >= 0 ? {
            position: qi + 1, count: queue.length,
            onPrev: () => goQueue(qi - 1),
            onNext: () => { if (qi >= queue.length - 1) closeDrawer(); else setFlightId(queue[qi + 1].id); },
          } : null}
          onClose={closeDrawer}
          onAsk={openAssistant}
          onTryTime={() => openWhatIf({ flightId, date, departure: alert.data!.scheduled_departure, leg: alert.data!.leg_of_day })}
        />
      )}
    </>
  );
}
