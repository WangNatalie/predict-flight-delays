"use client";

import { TIER_COLORS } from '@/lib/format';
import type { Tier } from '@/lib/types';

export default function RiskBadge({ tier, children }: { tier: Tier; children?: React.ReactNode }) {
  const c = TIER_COLORS[tier];
  return <span className="pill" style={{ background: c.bg, color: c.fg }}>{children ?? tier}</span>;
}
