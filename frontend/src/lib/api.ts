"use client";

import { useEffect, useState } from "react";
import type { AssistantReply, DoneAction, FlightAlert, FlightFilters, FlightList, Meta, Prediction, Role, Summary } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function query(params: Record<string, unknown>): string {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "" && v !== "All") q.set(k, String(v));
  });
  const s = q.toString();
  return s ? `?${s}` : "";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(API_URL + path, { headers: { "Content-Type": "application/json" }, ...init });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}

export const api = {
  meta: () => request<Meta>("/api/v1/meta"),
  health: () => request<{ assistant: { mode: "ai" | "rules" } }>("/api/v1/health"),
  summary: (p: { date: string; airline?: string; airport?: string; origin?: string; hour?: number | null }) =>
    request<Summary>("/api/v1/dashboard/summary" + query(p)),
  flights: (p: FlightFilters) => request<FlightList>("/api/v1/flights" + query({ ...p })),
  alert: (id: string, date: string) =>
    request<FlightAlert>(`/api/v1/flights/${encodeURIComponent(id)}/alert` + query({ date })),
  setAction: (id: string, index: number, done: boolean, role: Role = "gate") =>
    request<{ done_actions: DoneAction[] }>(`/api/v1/flights/${encodeURIComponent(id)}/actions/${index}` + query({ role }), { method: "PUT", body: JSON.stringify({ done }) }),
  setFlag: (id: string, flagged: boolean) =>
    request<{ flagged: boolean }>(`/api/v1/flights/${encodeURIComponent(id)}/flag`, { method: "PUT", body: JSON.stringify({ flagged }) }),
  predict: (body: { flight_id: string; date: string; shift_minutes: number; leg_of_day?: number }) =>
    request<Prediction>("/api/v1/predict", { method: "POST", body: JSON.stringify(body) }),
  assistant: (body: { role: Role; message: string; flight_id?: string | null; date: string; gate_origin?: string; session_id: string }) =>
    request<AssistantReply>("/api/v1/assistant", { method: "POST", body: JSON.stringify(body) }),
};

/** Fetch in the browser whenever `key` changes. Keeps the last data while a new request runs. */
export function useApi<T>(fn: () => Promise<T>, key: string, enabled = true) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    fn()
      .then((d) => { if (live) { setData(d); setError(null); setLoadedKey(key); } })
      .catch((e: Error) => { if (live) { setError(e.message); setLoadedKey(key); } });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled]);
  // True while a new key loads; `data` still holds the previous result
  return { data, error, loading: enabled && loadedKey !== key };
}
