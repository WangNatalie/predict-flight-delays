"use client";

import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { dateShort } from "@/lib/format";
import { useApp } from "../AppShell";
import AlertCard from "./AlertCard";
import Watchlist from "./Watchlist";

/** Gate agent view: watchlist on the left, the selected flight's alert card on the right. */
export default function GateView() {
  const { meta, setContextFlight, openAssistant } = useApp();
  const scope = meta.gate_scope, date = meta.replay.date;
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [done, setDone] = useState<Record<string, boolean>>({});

  const params = { date, airline: scope.airline, origin: scope.origin, dep_from: scope.dep_from, dep_to: scope.dep_to, q, sort: "departure" as const, order: "asc" as const };
  const list = useApi(() => api.flights(params), JSON.stringify(params));
  const all = useApi(() => api.flights({ ...params, q: "" }), `${date}|all`);
  const flights = list.data?.items ?? [];
  const selId = selected ?? (flights.find((f) => f.risk_tier === "High") ?? flights[0])?.id ?? null;
  const alert = useApi(() => api.alert(selId!, date), `${selId}`, !!selId);

  useEffect(() => { setContextFlight(selId, date); }, [selId, date, setContextFlight]);

  const total = all.data?.total ?? 0;
  const highCount = all.data?.items.filter((f) => f.risk_tier === "High").length ?? 0;

  return (
    <>
      <div className="eyebrow">{dateShort(date)} · {meta.replay.time} · replaying 2015 DOT flight data</div>
      <h1 className="title">American departures at O&apos;Hare</h1>
      <p className="lede">{total} departures in the next 4 hours. {highCount} need attention and are listed first.</p>
      {list.error && <div className="error">Can&apos;t reach the API ({list.error}).</div>}
      <div className="split">
        <Watchlist flights={list.data?.items ?? null} selectedId={selId} q={q} onQuery={setQ} onSelect={setSelected} />
        {alert.data && (
          <AlertCard alert={alert.data} done={done} onToggleTask={(k) => setDone({ ...done, [k]: !done[k] })} onDraftAnnouncement={openAssistant} />
        )}
      </div>
    </>
  );
}
