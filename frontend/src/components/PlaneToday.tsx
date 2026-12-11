import type { PlaneDay } from "@/lib/types";

/** The same plane's incoming flight and later flights today (from the schedule). */
export default function PlaneToday({ plane }: { plane: PlaneDay }) {
  const next = plane.later_flights[0];
  const more = plane.later_flights.length - 1;
  return (
    <ul className="note" style={{ margin: "4px 0 0", paddingLeft: 18, lineHeight: 1.6 }}>
      <li>{plane.inbound ? `Arrives from ${plane.inbound.from} on ${plane.inbound.flight}, landing ${plane.inbound.lands}` : "First flight of the day for this plane"}</li>
      <li>{next ? `Next: ${next.flight} to ${next.to} at ${next.departs}${plane.next_turn_minutes !== null ? ` (${plane.next_turn_minutes} min to turn around)` : ""}` : "No later flights today, so a delay will not spread"}</li>
      {more > 0 && <li>Then {more} more flight{more > 1 ? "s" : ""}: {plane.later_flights.slice(1).map((f) => `${f.flight} to ${f.to}`).join(", ")}</li>}
    </ul>
  );
}
