// Small stroke icons. Decorative: always aria-hidden.
type P = { size?: number; color?: string };
const base = (size: number) => ({ width: size, height: size, viewBox: '0 0 24 24', fill: 'none', 'aria-hidden': true as const });

export const IconSidebar = ({ size = 18, color = 'currentColor' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></svg>
);
export const IconBars = ({ size = 18, color = 'currentColor' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={1.8} strokeLinecap="round"><path d="M5 20V10M12 20V4M19 20v-7" /></svg>
);
export const IconClock = ({ size = 18, color = 'currentColor' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={1.8} strokeLinecap="round"><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2" /></svg>
);
export const IconPlane = ({ size = 18, color = 'currentColor' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round"><path d="M3 18h18" /><path d="M5 14l4 1 7-7 3 1-5 7 4 1" /></svg>
);
export const IconSearch = ({ size = 15, color = '#6B7080' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2} strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
);
export const IconClose = ({ size = 14, color = '#3E4350' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2.2} strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
);
export const IconLeft = ({ size = 14, color = '#16181D' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round"><path d="M15 6l-6 6 6 6" /></svg>
);
export const IconRight = ({ size = 14, color = '#16181D' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round"><path d="M9 6l6 6-6 6" /></svg>
);
export const IconUp = ({ size = 16, color = 'currentColor' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M12 19V5" /><path d="M6 11l6-6 6 6" /></svg>
);
export const IconSpark = ({ size = 17, color = '#B7BDFF' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z" /></svg>
);
export const IconCheck = ({ size = 16, color = '#16181D' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5 9-10" /></svg>
);
export const IconUpDown = ({ size = 16, color = '#6B7080' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M8 9l4-4 4 4M8 15l4 4 4-4" /></svg>
);
export const IconReset = ({ size = 14, color = 'currentColor' }: P) => (
  <svg {...base(size)} stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7" /><path d="M3 4v5h5" /></svg>
);
