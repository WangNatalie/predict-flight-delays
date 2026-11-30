"use client";

import { useMemo } from "react";
import { DAYS, addDays, dateLong, in2015, parseDate, weekdayIndex } from "@/lib/format";
import { IconLeft, IconRight } from "../Icons";

/** Previous/next day, the week strip, and a date input (any day in 2015). */
export default function DayPicker({ date, onChange }: { date: string; onChange: (d: string) => void }) {
  const week = useMemo(() => {
    const wi = weekdayIndex(date);
    return DAYS.map((name, i) => {
      const d = addDays(date, i - wi);
      return { iso: d, dow: name.slice(0, 3), num: parseDate(d).getDate(), on: i === wi, ok: in2015(d), aria: dateLong(d) };
    });
  }, [date]);
  const go = (d: string) => { if (in2015(d)) onChange(d); };

  return (
    <div className="daypick" role="group" aria-label="Choose a day">
      <button type="button" className="small-btn" onClick={() => go(addDays(date, -1))} aria-label="Previous day"><IconLeft /></button>
      <div className="week">
        {week.map((d) => (
          <button key={d.iso} type="button" className="day" aria-pressed={d.on} aria-label={d.aria} disabled={!d.ok} onClick={() => go(d.iso)}>
            <small>{d.dow}</small>{d.num}
          </button>
        ))}
      </div>
      <button type="button" className="small-btn" onClick={() => go(addDays(date, 1))} aria-label="Next day"><IconRight /></button>
      <input type="date" className="date-input" aria-label="Pick any date in 2015" min="2015-01-01" max="2015-12-31" value={date}
        onChange={(e) => e.target.value && go(e.target.value)} />
    </div>
  );
}
