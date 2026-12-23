export type Meter = {
  id: string;
  name: string;
  area: string;
  kind: string;
  parent_id: string | null;
  description: string;
};

export type Facility = {
  code: string;
  name: string;
  campus: string;
  timezone: string;
  interval_minutes: number;
  utility_schedule: string;
  seed: number;
  simulated: boolean;
  history_start_utc: string;
  history_end_utc: string;
  meters: Meter[];
  units: { demand: string; energy: string; interval_minutes: number };
};

export type SeriesPoint = {
  bucket_start_local: string;
  bucket_start_utc: string;
  energy_kwh: number;
  demand_kw_avg: number;
  demand_kw_peak: number;
  interval_count: number;
  expected_intervals: number;
  coverage: number;
  complete: boolean;
};

export type SeriesResponse = {
  meter_id: string;
  grain: string;
  timezone: string;
  demand_unit: string;
  energy_unit: string;
  totals: {
    energy_kwh: number;
    demand_kw_avg: number | null;
    demand_kw_peak: number | null;
    interval_count: number;
  };
  reconciliation: {
    interval_kwh: number;
    hour_kwh: number;
    day_kwh: number;
    month_kwh: number;
  };
  points: SeriesPoint[];
};

export type HeatCell = {
  local_date: string;
  hour: number;
  energy_kwh: number;
  demand_kw_peak: number;
  complete: boolean;
};

export type DurationPoint = {
  exceedance_pct: number;
  demand_kw: number;
};

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function fetchFacility() {
  return getJson<Facility>("/api/facility");
}

export function fetchSeries(meterId: string, grain: string, start?: string, end?: string) {
  const params = new URLSearchParams({ meter_id: meterId, grain });
  if (start) params.set("start", start);
  if (end) params.set("end", end);
  return getJson<SeriesResponse>(`/api/series?${params.toString()}`);
}

export function fetchHeatmap(meterId: string, start?: string, end?: string) {
  const params = new URLSearchParams({ meter_id: meterId });
  if (start) params.set("start", start);
  if (end) params.set("end", end);
  return getJson<{ cells: HeatCell[]; value_unit: string }>(`/api/heatmap?${params.toString()}`);
}

export function fetchDuration(meterId: string, start?: string, end?: string) {
  const params = new URLSearchParams({ meter_id: meterId });
  if (start) params.set("start", start);
  if (end) params.set("end", end);
  return getJson<{ points: DurationPoint[]; note: string }>(`/api/duration-curve?${params.toString()}`);
}

export type Tariff = {
  schedule: string;
  customer_charge_usd: number;
  demand_rate_usd_per_kw: number;
  energy_rates_usd_per_kwh: Record<string, number>;
  on_peak_weekdays: string;
  shoulder_weekdays: string;
  off_peak: string;
  billing_demand: string;
};

export type CostResponse = {
  month: string;
  available_months: string[];
  energy_kwh: number;
  energy_cost_usd: number;
  billing_demand_kw: number | null;
  demand_cost_usd: number;
  customer_charge_usd: number;
  total_cost_usd: number;
  periods: { period: string; energy_kwh: number; rate_usd_per_kwh: number; energy_cost_usd: number }[];
  billing_demand_interval: { ts_local: string; demand_kw: number } | null;
  daily: { local_date: string; energy_kwh: number; energy_cost_usd: number; on_peak_demand_kw: number | null }[];
  formulas: Record<string, string>;
  note: string;
};

export function fetchTariff() {
  return getJson<Tariff>("/api/tariff");
}

export function fetchCost(month?: string) {
  const params = new URLSearchParams();
  if (month) params.set("month", month);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  return getJson<CostResponse>(`/api/cost${suffix}`);
}
