"use client";

import { DAYS, addDays, dateLong, in2015, parseDate, weekdayIndex } from "@/lib/format";
import { IconLeft, IconRight } from "../Icons";

/** Previous/next day, the week strip, and a date input. Only dates with scored flights can be picked. */
export default function DayPicker({ date, dates, onChange }: { date: string; dates: string[] | null; onChange: (d: string) => void }) {
  const ok = (d: string) => (dates ? dates.includes(d) : in2015(d));
  // Previous/next skip to the nearest date that has flights
  const step = (dir: 1 | -1) => {
    if (!dates) return addDays(date, dir);
    const i = dates.indexOf(date);
    return dates[i < 0 ? (dir > 0 ? dates.findIndex((d) => d > date) : dates.findLastIndex((d) => d < date)) : i + dir] ?? date;
  };
  const wi = weekdayIndex(date);
  const week = DAYS.map((name, i) => {
    const d = addDays(date, i - wi);
    return { iso: d, dow: name.slice(0, 3), num: parseDate(d).getDate(), on: i === wi, ok: ok(d), aria: dateLong(d) };
  });
  const go = (d: string) => { if (ok(d)) onChange(d); };

  return (
    <div className="daypick" role="group" aria-label="Choose a day">
      <button type="button" className="small-btn" onClick={() => go(step(-1))} aria-label="Previous day"><IconLeft /></button>
      <div className="week">
        {week.map((d) => (
          <button key={d.iso} type="button" className="day" aria-pressed={d.on} aria-label={d.aria} disabled={!d.ok} onClick={() => go(d.iso)}>
            <small>{d.dow}</small>{d.num}
          </button>
        ))}
      </div>
      <button type="button" className="small-btn" onClick={() => go(step(1))} aria-label="Next day"><IconRight /></button>
      <input type="date" className="date-input" aria-label="Pick a date" min={dates?.[0] ?? "2015-01-01"} max={dates?.at(-1) ?? "2015-12-31"} value={date}
        onChange={(e) => e.target.value && go(e.target.value)} />
    </div>
  );
}
