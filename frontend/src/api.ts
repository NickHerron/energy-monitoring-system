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
