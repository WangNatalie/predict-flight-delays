"use client";

import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { dateShort } from "@/lib/format";
import type { DoneAction } from "@/lib/types";
import { useApp } from "../AppShell";
import AlertCard from "./AlertCard";
import Watchlist from "./Watchlist";

/** Gate agent view: watchlist on the left, the selected flight's alert card on the right. */
export default function GateView() {
  const { meta, gateScope: scope, setContextFlight, openAssistant } = useApp();
  const date = meta.replay.date;
  const airline = meta.airlines.find((a) => a.code === scope.airline)?.name ?? scope.airline;
  const airport = meta.airports.find((a) => a.code === scope.origin)?.name ?? scope.origin;
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [saved, setSaved] = useState<Record<string, DoneAction[]>>({});

  const params = { date, airline: scope.airline, origin: scope.origin, dep_from: scope.dep_from, dep_to: scope.dep_to, q, sort: "departure" as const, order: "asc" as const };
  const list = useApi(() => api.flights(params), JSON.stringify(params));
  const all = useApi(() => api.flights({ ...params, q: "" }), `${date}|${scope.origin}|all`);
  const flights = list.data?.items ?? [];
  // A flight picked at another airport no longer counts after the airport changes
  const picked = selected && all.data?.items.some((f) => f.id === selected) ? selected : null;
  const selId = picked ?? (flights.find((f) => f.risk_tier === "High") ?? flights[0])?.id ?? null;
  const alert = useApi(() => api.alert(selId!, date), `${selId}`, !!selId);

  useEffect(() => { setContextFlight(selId, date); }, [selId, date, setContextFlight]);

  // Ticks are saved in the API, so another agent (or a reload) sees what was already done
  const ticks = alert.data ? (saved[alert.data.id] ?? alert.data.done_actions) : [];
  const done = Object.fromEntries(ticks.map((t) => [`${alert.data!.id}:${t.index}`, true]));
  const toggle = (id: string, i: number) => {
    const before = ticks, on = !before.some((t) => t.index === i);
    setSaved((s) => ({ ...s, [id]: on ? [...before, { index: i, action: "", at: "" }] : before.filter((t) => t.index !== i) }));
    api.setAction(id, i, on)
      .then((r) => setSaved((s) => ({ ...s, [id]: r.done_actions })))
      .catch(() => setSaved((s) => ({ ...s, [id]: before })));
  };

  const total = all.data?.total ?? 0;
  const highCount = all.data?.items.filter((f) => f.risk_tier === "High").length ?? 0;

  return (
    <>
      <div className="eyebrow">{dateShort(date)} · {meta.replay.time}</div>
      <h1 className="title">{airline} departures at {airport}</h1>
      <p className="lede">{total} departures in the next {scope.window_hours} hours. {highCount} need attention and are listed first.</p>
      {list.error && <div className="error">Can&apos;t load flight data right now. Try again in a minute.</div>}
      <div className="split">
        <Watchlist flights={list.data?.items ?? null} selectedId={selId} q={q} onQuery={setQ} onSelect={setSelected} />
        {alert.data && alert.data.id === selId && (
          <AlertCard alert={alert.data} done={done} onToggleTask={(i) => toggle(alert.data!.id, i)} onDraftAnnouncement={openAssistant} />
        )}
      </div>
    </>
  );
}
