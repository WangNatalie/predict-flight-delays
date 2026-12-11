import type { Tier } from './types';

export const pct = (p: number | null | undefined) => (p == null ? '—' : `${Math.round(p * 100)}%`);
// Plain words instead of exact percentages: 31% and 32% are both "1 in 3"
const oneInN = (p: number) => Math.max(2, Math.round(1 / Math.max(p, 0.01)));
export const oneIn = (p: number | null | undefined) => (p == null ? '—' : `1 in ${oneInN(p)}`);
export const vsUsual = (p: number, usual: number) =>
  oneInN(p) < oneInN(usual) ? 'More often than usual on this route' : oneInN(p) > oneInN(usual) ? 'Less often than usual on this route' : 'About usual for this route';
export const points = (v: number) => `${v > 0.0049 ? '+' : v < -0.0049 ? '−' : ''}${Math.abs(Math.round(v * 100))}`;
export const ordinal = (n: number) => `${n}${({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n] ?? 'th'}`;
export const duration = (m: number) => `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`;

export const hhmmLabel = (n: number) => `${String(Math.floor(n / 100)).padStart(2, '0')}:${String(n % 100).padStart(2, '0')}`;
export const toMinutes = (hhmm: number) => Math.floor(hhmm / 100) * 60 + (hhmm % 100);
export const toHHMM = (m: number) => Math.floor(m / 60) * 100 + (m % 60);
export const minutesLabel = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

export const h12 = (h: number) => {
  const x = ((h % 24) + 24) % 24;
  return `${x % 12 || 12} ${x < 12 ? 'AM' : 'PM'}`;
};
export const hourRange = (h: number) => {
  const a = h12(h), b = h12(h + 1);
  return a.slice(-2) === b.slice(-2) ? `${a.slice(0, -3)}–${b}` : `${a}–${b}`;
};

export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

export const parseDate = (iso: string) => {
  const d = new Date(`${iso}T12:00:00`);
  return Number.isNaN(d.getTime()) ? new Date('2015-12-17T12:00:00') : d;
};
export const isoDate = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const addDays = (iso: string, n: number) => isoDate(new Date(parseDate(iso).getTime() + n * 86400000));
export const weekdayIndex = (iso: string) => (parseDate(iso).getDay() + 6) % 7; // Monday = 0
export const dateLong = (iso: string) => {
  const d = parseDate(iso);
  return `${DAYS[weekdayIndex(iso)]} ${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
};
export const dateShort = (iso: string) => {
  const d = parseDate(iso);
  return `${DAYS[weekdayIndex(iso)].slice(0, 3)} ${d.getDate()} ${MONTHS[d.getMonth()].slice(0, 3)} ${d.getFullYear()}`;
};
export const in2015 = (iso: string) => parseDate(iso).getFullYear() === 2015;

export const TIER_COLORS: Record<Tier, { bg: string; fg: string; fill: string; line: string }> = {
  High: { bg: '#FDE7E4', fg: '#A3341F', fill: '#EF7A68', line: '#F5C6BE' },
  Medium: { bg: '#FFF1D9', fg: '#7A4D00', fill: '#F2B24C', line: '#F5DDAF' },
  Low: { bg: '#E4F4EA', fg: '#1F6A43', fill: '#6FC496', line: '#C5E7D2' },
};

export const tierOf = (p: number, t: { medium: number; high: number }): Tier =>
  p >= t.high ? 'High' : p >= t.medium ? 'Medium' : 'Low';

export function scrollToId(id: string, where: 'into' | 'top' | 'bottom' = 'into') {
  window.setTimeout(() => {
    const el = document.getElementById(id);
    if (!el) return;
    if (where === 'into') el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    else el.scrollTo({ top: where === 'bottom' ? el.scrollHeight : 0, behavior: 'smooth' });
  }, 30);
}
