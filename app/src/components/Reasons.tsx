"use client";

import type { Driver } from '@/lib/types';

export default function Reasons({ drivers }: { drivers: Driver[] }) {
  return (
    <>
      {drivers.map((d, i) => {
        const up = d.impact > 0;
        return (
          <div key={d.feature} className="reason">
            <span className="reason-dot" style={{ background: up ? '#FDE7E4' : '#E4F4EA', color: up ? '#A3341F' : '#1F6A43' }}>{i + 1}</span>
            {d.label}
          </div>
        );
      })}
    </>
  );
}
