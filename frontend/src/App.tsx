import { useEffect, useMemo, useState } from "react";
import {
  fetchDuration,
  fetchFacility,
  fetchHeatmap,
  fetchSeries,
  type DurationPoint,
  type Facility,
  type HeatCell,
  type SeriesResponse,
} from "./api";
import { DurationCurve, EnergyBars, HourDayHeatmap, LoadCurve } from "./charts";
import CostView from "./CostView";
import DemandView from "./DemandView";
import CompareView from "./CompareView";
import RecommendView from "./RecommendView";

type Grain = "hour" | "day" | "month";
type View = "load" | "cost" | "demand" | "compare" | "recommend";

function windowFor(grain: Grain, historyEnd: string) {
  const end = new Date(historyEnd);
  const start = new Date(historyEnd);
  if (grain === "hour") start.setUTCDate(start.getUTCDate() - 7);
  if (grain === "day") start.setUTCDate(start.getUTCDate() - 45);
  if (grain === "month") start.setUTCMonth(start.getUTCMonth() - 6);
  return { start: start.toISOString(), end: end.toISOString() };
}

export default function App() {
  const [facility, setFacility] = useState<Facility | null>(null);
  const [meterId, setMeterId] = useState("MTR-MAIN");
  const [grain, setGrain] = useState<Grain>("hour");
  const [view, setView] = useState<View>("load");
  const [series, setSeries] = useState<SeriesResponse | null>(null);
  const [heatmap, setHeatmap] = useState<HeatCell[]>([]);
  const [duration, setDuration] = useState<DurationPoint[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchFacility()
      .then(setFacility)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!facility) return;
    const range = windowFor(grain, facility.history_end_utc);
    const heatStart = new Date(facility.history_end_utc);
    heatStart.setUTCDate(heatStart.getUTCDate() - 14);
    Promise.all([
      fetchSeries(meterId, grain, range.start, range.end),
      fetchHeatmap(meterId, heatStart.toISOString(), facility.history_end_utc),
      fetchDuration(meterId, range.start, range.end),
    ])
      .then(([seriesData, heatData, durationData]) => {
        setSeries(seriesData);
        setHeatmap(heatData.cells);
        setDuration(durationData.points);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [facility, meterId, grain]);

  const incomplete = useMemo(
    () => series?.points.filter((point) => !point.complete).length ?? 0,
    [series],
  );

  if (loading) return <p className="status">Loading the simulated facility register…</p>;
  if (error && !facility) return <p className="status error">Could not load the energy desk. {error}</p>;
  if (!facility) return <p className="status">No facility is seeded.</p>;

  return (
    <div className="desk">
      <header className="masthead">
        <div>
          <p className="eyebrow">Simulated interval data · not a live utility feed</p>
          <h1>East Campus Energy Desk</h1>
          <p className="subhead">
            {facility.name}. Load is shown as demand in kW. Consumption is shown as energy in kWh.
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

      <nav className="views" aria-label="Energy desk views">
        <button className={view === "load" ? "active" : ""} onClick={() => setView("load")}>
          Load
        </button>
        <button className={view === "cost" ? "active" : ""} onClick={() => setView("cost")}>
          Cost
        </button>
        <button className={view === "demand" ? "active" : ""} onClick={() => setView("demand")}>
          Demand and anomalies
        </button>
        <button className={view === "compare" ? "active" : ""} onClick={() => setView("compare")}>
          Compare and what-if
        </button>
        <button className={view === "recommend" ? "active" : ""} onClick={() => setView("recommend")}>
          Recommendations
        </button>
      </nav>

      {view === "cost" ? (
        <CostView />
      ) : view === "compare" ? (
        <CompareView />
      ) : view === "recommend" ? (
        <RecommendView />
      ) : view === "demand" ? (
        <>
          <section className="toolbar">
            <label>
              Meter
              <select value={meterId} onChange={(event) => setMeterId(event.target.value)}>
                {facility.meters.map((meter) => (
                  <option key={meter.id} value={meter.id}>
                    {meter.name}
                  </option>
                ))}
              </select>
            </label>
          </section>
          <DemandView meterId={meterId} />
        </>
      ) : (
        <>
      <section className="toolbar">
        <label>
          Meter
          <select value={meterId} onChange={(event) => setMeterId(event.target.value)}>
            {facility.meters.map((meter) => (
              <option key={meter.id} value={meter.id}>
                {meter.name}
              </option>
            ))}
          </select>
        </label>
        <div className="grain" role="group" aria-label="Aggregation grain">
          {(["hour", "day", "month"] as Grain[]).map((value) => (
            <button key={value} className={grain === value ? "active" : ""} onClick={() => setGrain(value)}>
              {value}
            </button>
          ))}
        </div>
      </section>

      {error ? <p className="status error">{error}</p> : null}

      <section className="ledger">
        <div>
          <span>Window energy</span>
          <strong>{series ? `${series.totals.energy_kwh.toFixed(0)} kWh` : "—"}</strong>
        </div>
        <div>
          <span>Average demand</span>
          <strong>{series?.totals.demand_kw_avg != null ? `${series.totals.demand_kw_avg.toFixed(1)} kW` : "—"}</strong>
        </div>
        <div>
          <span>Peak interval demand</span>
          <strong>{series?.totals.demand_kw_peak != null ? `${series.totals.demand_kw_peak.toFixed(1)} kW` : "—"}</strong>
        </div>
        <div>
          <span>Incomplete buckets</span>
          <strong>{incomplete}</strong>
        </div>
      </section>

      {series ? (
        <p className="recon">
          Reconciliation: interval {series.reconciliation.interval_kwh.toFixed(1)} kWh · hour{" "}
          {series.reconciliation.hour_kwh.toFixed(1)} kWh · day {series.reconciliation.day_kwh.toFixed(1)} kWh · month{" "}
          {series.reconciliation.month_kwh.toFixed(1)} kWh
        </p>
      ) : null}

      <section className="panel">
        <h2>Load curve</h2>
        <p className="hint">Average demand and peak 15-minute demand for each {grain}. Units: kW.</p>
        <LoadCurve points={series?.points ?? []} grain={grain} />
      </section>

      <section className="split">
        <div className="panel">
          <h2>Energy by {grain}</h2>
          <p className="hint">Sum of present interval energy. Units: kWh.</p>
          <EnergyBars points={series?.points ?? []} grain={grain} />
        </div>
        <div className="panel">
          <h2>Load-duration curve</h2>
          <p className="hint">Interval demand sorted from highest to lowest. Units: kW.</p>
          <DurationCurve points={duration} />
        </div>
      </section>

      <section className="panel">
        <h2>Hour-by-day heatmap</h2>
        <p className="hint">Each cell is hourly energy for the last 14 days. Units: kWh.</p>
        <HourDayHeatmap cells={heatmap} />
      </section>
        </>
      )}
    </div>
  );
}
