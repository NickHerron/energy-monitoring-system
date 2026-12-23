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

export type Reading = {
  meter_id: string;
  ts_utc: string;
  demand_kw: number;
  energy_kwh: number;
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

export function fetchReadings(meterId: string, start?: string, end?: string) {
  const params = new URLSearchParams({ meter_id: meterId, limit: "4000" });
  if (start) params.set("start", start);
  if (end) params.set("end", end);
  return getJson<{ readings: Reading[]; demand_unit: string; energy_unit: string }>(
    `/api/readings?${params.toString()}`,
  );
}
