import { useEffect, useMemo, useState } from "react";
import { fetchFacility, fetchReadings, type Facility, type Reading } from "./api";

function formatLocal(tsUtc: string, timeZone: string) {
  return new Intl.DateTimeFormat("en-US", {
    timeZone,
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(tsUtc));
}

export default function App() {
  const [facility, setFacility] = useState<Facility | null>(null);
  const [meterId, setMeterId] = useState("MTR-MAIN");
  const [readings, setReadings] = useState<Reading[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchFacility()
      .then((data) => {
        setFacility(data);
        setError(null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!facility) return;
    const end = facility.history_end_utc;
    const startDate = new Date(end);
    startDate.setUTCDate(startDate.getUTCDate() - 2);
    fetchReadings(meterId, startDate.toISOString(), end)
      .then((data) => setReadings(data.readings))
      .catch((err: Error) => setError(err.message));
  }, [facility, meterId]);

  const latest = readings.at(-1);
  const dayEnergy = useMemo(
    () => readings.slice(-96).reduce((sum, row) => sum + row.energy_kwh, 0),
    [readings],
  );

  if (loading) {
    return <p className="status">Loading the simulated facility register…</p>;
  }
  if (error) {
    return <p className="status error">Could not load the energy desk. {error}</p>;
  }
  if (!facility) {
    return <p className="status">No facility is seeded.</p>;
  }

  return (
    <div className="desk">
      <header className="masthead">
        <div>
          <p className="eyebrow">Simulated interval data · not a live utility feed</p>
          <h1>East Campus Energy Desk</h1>
          <p className="subhead">
            {facility.name}. Demand is reported in kW. Energy is reported in kWh.
          </p>
        </div>
        <dl className="mast-meta">
          <div>
            <dt>Timezone</dt>
            <dd>{facility.timezone}</dd>
          </div>
          <div>
            <dt>Interval</dt>
            <dd>{facility.interval_minutes} min</dd>
          </div>
          <div>
            <dt>Seed</dt>
            <dd>{facility.seed}</dd>
          </div>
        </dl>
      </header>

      <section className="toolbar">
        <label>
          Meter
          <select value={meterId} onChange={(event) => setMeterId(event.target.value)}>
            {facility.meters.map((meter) => (
              <option key={meter.id} value={meter.id}>
                {meter.name} ({meter.id})
              </option>
            ))}
          </select>
        </label>
      </section>

      <section className="ledger">
        <div>
          <span>Latest demand</span>
          <strong>{latest ? `${latest.demand_kw.toFixed(1)} kW` : "—"}</strong>
        </div>
        <div>
          <span>Latest interval energy</span>
          <strong>{latest ? `${latest.energy_kwh.toFixed(2)} kWh` : "—"}</strong>
        </div>
        <div>
          <span>Last 24 h energy</span>
          <strong>{`${dayEnergy.toFixed(1)} kWh`}</strong>
        </div>
      </section>

      <section className="panel">
        <h2>Recent 15-minute demand</h2>
        {readings.length === 0 ? (
          <p className="status">No readings in this window. Missing intervals are omitted, not zero-filled.</p>
        ) : (
          <ol className="spark-list">
            {readings.slice(-24).map((row) => (
              <li key={row.ts_utc}>
                <span>{formatLocal(row.ts_utc, facility.timezone)}</span>
                <span>{row.demand_kw.toFixed(1)} kW</span>
                <span>{row.energy_kwh.toFixed(2)} kWh</span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
