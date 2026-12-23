import { useEffect, useState } from "react";

type DemandResponse = {
  peak: { ts_local: string; demand_kw: number; period: string } | null;
  coincident_submeters: { meter_id: string; demand_kw: number; share: number }[];
  load_factor: {
    load_factor: number | null;
    average_demand_kw: number | null;
    peak_demand_kw: number | null;
    formula: string;
  };
  baseload: { baseload_kw: number | null; formula: string; window: string };
  daily_peaks: { local_date: string; demand_kw: number; ts_local: string }[];
  window?: { label: string; start_utc: string; end_utc: string };
};

type AnomalyResponse = {
  interval_flags: {
    ts_local: string;
    start_local?: string;
    end_local?: string;
    interval_count?: number;
    demand_kw: number;
    expected_kw: number;
    residual_kw: number;
    kind: string;
    rule: string;
  }[];
  overnight_flags: { local_date: string; overnight_median_kw: number; baseline_kw: number; rule: string }[];
  missing_gaps: { start_utc: string; end_utc: string; start_local?: string; end_local?: string; missing_count: number }[];
  note: string;
};

function formatStamp(value: string) {
  return value.replace("T", " ").slice(0, 16);
}

export default function DemandView({ meterId }: { meterId: string }) {
  const [demand, setDemand] = useState<DemandResponse | null>(null);
  const [anomalies, setAnomalies] = useState<AnomalyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      fetch(`/api/demand?meter_id=${meterId}`).then((response) => {
        if (!response.ok) throw new Error("Demand request failed");
        return response.json();
      }),
      fetch(`/api/anomalies?meter_id=${meterId}`).then((response) => {
        if (!response.ok) throw new Error("Anomaly request failed");
        return response.json();
      }),
    ])
      .then(([demandData, anomalyData]) => {
        setDemand(demandData);
        setAnomalies(anomalyData);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [meterId]);

  if (error) return <p className="status error">{error}</p>;
  if (!demand || !anomalies) return <p className="status">Computing peak demand, load factor, and anomaly flags…</p>;

  return (
    <>
      <p className="recon">{demand.window?.label ?? "Full stored history"}.</p>
      <section className="ledger">
        <div>
          <span>Peak interval demand</span>
          <strong>{demand.peak ? `${demand.peak.demand_kw.toFixed(1)} kW` : "—"}</strong>
        </div>
        <div>
          <span>Load factor</span>
          <strong>{demand.load_factor.load_factor != null ? demand.load_factor.load_factor.toFixed(3) : "—"}</strong>
        </div>
        <div>
          <span>Overnight baseload</span>
          <strong>{demand.baseload.baseload_kw != null ? `${demand.baseload.baseload_kw.toFixed(1)} kW` : "—"}</strong>
        </div>
        <div>
          <span>Average demand</span>
          <strong>
            {demand.load_factor.average_demand_kw != null ? `${demand.load_factor.average_demand_kw.toFixed(1)} kW` : "—"}
          </strong>
        </div>
      </section>

      <section className="split">
        <div className="panel">
          <h2>Peak and load factor</h2>
          {demand.peak ? (
            <p>
              Peak {demand.peak.demand_kw.toFixed(1)} kW at {formatStamp(demand.peak.ts_local)} ({demand.peak.period.replace("_", " ")}).
            </p>
          ) : (
            <p>No peak in this window.</p>
          )}
          <p className="hint">{demand.load_factor.formula}</p>
          <p className="hint">{demand.baseload.formula}. Window: {demand.baseload.window}.</p>
          {demand.coincident_submeters.length ? (
            <table className="plain">
              <thead>
                <tr>
                  <th>Submeter at facility peak</th>
                  <th>Demand</th>
                  <th>Share</th>
                </tr>
              </thead>
              <tbody>
                {demand.coincident_submeters.map((row) => (
                  <tr key={row.meter_id}>
                    <td>{row.meter_id}</td>
                    <td>{row.demand_kw.toFixed(1)} kW</td>
                    <td>{(row.share * 100).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
        <div className="panel">
          <h2>Recent daily peaks</h2>
          <table className="plain">
            <thead>
              <tr>
                <th>Day</th>
                <th>Peak</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {demand.daily_peaks.slice(-10).map((row) => (
                <tr key={row.local_date}>
                  <td>{row.local_date}</td>
                  <td>{row.demand_kw.toFixed(1)} kW</td>
                  <td>{row.ts_local.slice(11, 16)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h2>Consumption anomalies</h2>
        <p className="hint">{anomalies.note}</p>
        {anomalies.interval_flags.length === 0 && anomalies.overnight_flags.length === 0 ? (
          <p>No interval or overnight flags for this meter in the stored history.</p>
        ) : (
          <table className="plain">
            <thead>
              <tr>
                <th>When</th>
                <th>Kind</th>
                <th>Actual</th>
                <th>Expected</th>
                <th>Rule</th>
              </tr>
            </thead>
            <tbody>
              {anomalies.overnight_flags.map((flag) => (
                <tr key={`night-${flag.local_date}`}>
                  <td>{flag.local_date} overnight</td>
                  <td>overnight baseload</td>
                  <td>{flag.overnight_median_kw.toFixed(1)} kW</td>
                  <td>{flag.baseline_kw.toFixed(1)} kW</td>
                  <td>{flag.rule}</td>
                </tr>
              ))}
              {anomalies.interval_flags.slice(0, 20).map((flag) => (
                <tr key={flag.ts_local}>
                  <td>
                    {(flag.start_local ?? flag.ts_local).replace("T", " ").slice(0, 16)}
                    {flag.interval_count && flag.interval_count > 1
                      ? ` → ${(flag.end_local ?? flag.ts_local).slice(11, 16)} (${flag.interval_count} intervals)`
                      : ""}
                  </td>
                  <td>{flag.kind}</td>
                  <td>{flag.demand_kw.toFixed(1)} kW</td>
                  <td>{flag.expected_kw.toFixed(1)} kW</td>
                  <td>{flag.rule}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {anomalies.missing_gaps.length ? (
          <p className="hint">
            Missing-interval gaps: {anomalies.missing_gaps.map((gap) => `${gap.missing_count} intervals from ${(gap.start_local ?? gap.start_utc).replace("T", " ").slice(0, 16)}`).join("; ")}
          </p>
        ) : null}
      </section>
    </>
  );
}
