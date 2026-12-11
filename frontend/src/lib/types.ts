// Shapes returned by the FastAPI backend (backend/delay_ahead/api/main.py).

export type Tier = 'Low' | 'Medium' | 'High';
export type Role = 'planner' | 'gate';

export interface Meta {
  airlines: { code: string; name: string }[];
  airports: { code: string; name: string }[];
  thresholds: { medium: number; high: number };
  threshold_definition: string;
  replay: { date: string; time: string };
  gate_scope: { airline: string; origin: string; window_hours: number; dep_from: number; dep_to: number };
  flights: { id: string; label: string; airline: string }[];
  /** Dates with scored flights; null means any 2015 date (sample data). */
  dates: string[] | null;
}

export interface FlightRow {
  id: string;
  date: string;
  airline: string;
  airline_name: string;
  flight_number: number;
  tail_number: string;
  origin: string;
  origin_name: string;
  destination: string;
  destination_name: string;
  scheduled_departure: number;
  scheduled_departure_label: string;
  scheduled_arrival: number;
  scheduled_arrival_label: string;
  scheduled_time: number;
  distance: number;
  leg_of_day: number;
  route_delay_rate: number;
  delay_probability: number;
  risk_tier: Tier;
  main_reason: string;
  /** How far a delay would spread: later flights of the same plane today */
  impact: string;
  later_flights_count: number;
  priority: number;
}

export interface Driver {
  feature: string;
  column: string;
  impact: number;
  label: string;
}

export interface PlaneDay {
  later_flights: { flight: string; to: string; departs: string }[];
  next_turn_minutes: number | null;
  inbound: { flight: string; from: string; lands: string } | null;
}

export interface DoneAction { index: number; action: string; at: string; }

export interface Connection {
  passenger: string;
  seat: string;
  next_flight: string;
  next_destination: string;
  next_departure_label: string;
  connection_minutes: number;
  tight: boolean;
}

export interface FlightAlert extends FlightRow {
  base_rate: number;
  done_actions: DoneAction[];
  planner_done_actions: DoneAction[];
  flagged: boolean;
  connections: Connection[];
  plane_today: PlaneDay;
  top_drivers: Driver[];
  contributions: Driver[];
  planner_actions: string[];
  gate_actions: string[];
}

export interface FlightList {
  total: number;
  items: FlightRow[];
}

export interface Summary {
  date: string;
  total_flights: number;
  airlines_count: number;
  high_risk_count: number;
  high_risk_share: number;
  avg_delay_probability: number | null;
  avg_route_delay_rate: number | null;
  tier_counts: Record<Tier, number>;
  peak: { airport: string; airport_name: string; hour: number; delay_probability: number } | null;
  heatmap: { hours: number[]; rows: { airport: string; airport_name: string; values: (number | null)[] }[] };
}

export interface Prediction {
  flight_summary: { id: string; airline: string; airline_name: string; flight_number: number; route: string; scheduled_departure: string; day_of_week: string };
  prediction: { date: string; delay_probability: number; risk_tier: Tier; threshold_definition: string };
  scheduled: { date: string; scheduled_departure: number; leg_of_day: number; delay_probability: number; risk_tier: Tier };
  base_rate: number;
  contributions: { feature: string; column: string; scheduled: number; changed: number }[];
  top_drivers: Driver[];
  recommended_actions: string[];
  model_input: Record<string, string | number>;
  /** minutes: from midnight of the flight's own date, so below 0 or past 1440 on the day before or after */
  hourly_curve: { minutes: number; hour: number; day_offset: number; delay_probability: number; risk_tier: Tier }[];
  best_nearby: { minutes: number; hour: number; day_offset: number; delay_probability: number; risk_tier: Tier; window_hours: number };
  aircraft_conflicts: string[];
}

export interface AssistantReply {
  reply: string;
  refused: boolean;
  draft: string | null;
  source: 'ai' | 'rules';
  /** Set when the AI could not answer and the rule-based assistant did */
  fallback_reason: string | null;
}

export interface FlightFilters {
  date: string;
  airline?: string;
  airport?: string;
  origin?: string;
  hour?: number | null;
  dep_from?: number;
  dep_to?: number;
  risk_tier?: Tier;
  q?: string;
  flagged?: boolean;
  sort?: 'priority' | 'probability' | 'departure' | 'flight';
  order?: 'asc' | 'desc';
  limit?: number;
}
