import { FormEvent, useEffect, useState } from "react";

type CompareResponse = {
  periods: {
    left_label: string;
    right_label: string;
    left: Record<string, number | null>;
    right: Record<string, number | null>;
    delta: Record<string, number | null>;
  };
  areas: { meter_id: string; name: string; energy_kwh: number; peak_demand_kw: number | null; share_of_submeter_kwh: number | null }[];
  area_month?: string;
  note: string;
};

type WhatIfResponse = {
  measure: string;
  estimate_label: string;
  shifted_kwh: number;
  estimated_savings_usd: number;
  energy_cost_delta_usd: number;
  demand_cost_delta_usd: number;
  baseline: { total_cost_usd: number; billing_demand_kw: number | null; energy_kwh: number };
  after: { total_cost_usd: number; billing_demand_kw: number | null; energy_kwh: number };
  formulas: Record<string, string>;
};

function money(value: number) {
  return value.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

function formatDelta(value: number | null | undefined, digits: number) {
  if (value == null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}`;
}

export default function CompareView() {
  const [months, setMonths] = useState<string[]>([]);
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [compare, setCompare] = useState<CompareResponse | null>(null);
  const [whatIf, setWhatIf] = useState<WhatIfResponse | null>(null);
  const [shiftKw, setShiftKw] = useState(40);
  const [error, setError] = useState<string | null>(null);
  const [whatIfError, setWhatIfError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/cost")
      .then((response) => response.json())
      .then((data) => {
        const available: string[] = data.available_months;
        setMonths(available);
        setLeft(available[Math.max(0, available.length - 2)] ?? available[0]);
        setRight(available[available.length - 1]);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!left || !right) return;
    fetch(`/api/compare?left_month=${left}&right_month=${right}`)
      .then((response) => {
        if (!response.ok) throw new Error("Comparison request failed");
        return response.json();
      })
      .then(setCompare)
      .catch((err: Error) => setError(err.message));
  }, [left, right]);

  async function runWhatIf(event: FormEvent) {
    event.preventDefault();
    if (!Number.isFinite(shiftKw) || shiftKw < 1 || shiftKw > 200) {
      setWhatIf(null);
      setWhatIfError("Enter a shift between 1 and 200 kW.");
      return;
    }
    const response = await fetch("/api/what-if", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        month: right,
        shift_kw: shiftKw,
        from_start_hour: 14,
        from_end_hour: 16,
        to_start_hour: 5,
        to_end_hour: 7,
        measure: "Shift process-oven and coincident load out of the on-peak window",
      }),
    });
    if (!response.ok) {
      setWhatIfError(await response.text());
      return;
    }
    setWhatIfError(null);
    setWhatIf(await response.json());
  }

  if (error) return <p className="status error">{error}</p>;

  return (
    <>
      <section className="toolbar">
        <label>
          Left month
          <select value={left} onChange={(event) => setLeft(event.target.value)}>
            {months.map((month) => (
              <option key={month}>{month}</option>
            ))}
          </select>
        </label>
        <label>
          Right month
          <select value={right} onChange={(event) => setRight(event.target.value)}>
            {months.map((month) => (
              <option key={month}>{month}</option>
            ))}
          </select>
        </label>
      </section>

      {compare ? (
        <>
          <p className="recon">{compare.note}</p>
          <section className="panel">
            <h2>Period comparison</h2>
            <table className="plain">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>{compare.periods.left_label}</th>
                  <th>{compare.periods.right_label}</th>
                  <th>Delta</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Energy</td>
                  <td>{compare.periods.left.energy_kwh?.toFixed(0)} kWh</td>
                  <td>{compare.periods.right.energy_kwh?.toFixed(0)} kWh</td>
                  <td>{formatDelta(compare.periods.delta.energy_kwh, 0)} kWh</td>
                </tr>
                <tr>
                  <td>Peak demand</td>
                  <td>{compare.periods.left.peak_demand_kw?.toFixed(1)} kW</td>
                  <td>{compare.periods.right.peak_demand_kw?.toFixed(1)} kW</td>
                  <td>{formatDelta(compare.periods.delta.peak_demand_kw, 1)} kW</td>
                </tr>
                <tr>
                  <td>Load factor</td>
                  <td>{compare.periods.left.load_factor?.toFixed(3)}</td>
                  <td>{compare.periods.right.load_factor?.toFixed(3)}</td>
                  <td>{formatDelta(compare.periods.delta.load_factor, 3)}</td>
                </tr>
                <tr>
                  <td>Intensity</td>
                  <td>{compare.periods.left.kwh_per_unit?.toFixed(2)} kWh/unit</td>
                  <td>{compare.periods.right.kwh_per_unit?.toFixed(2)} kWh/unit</td>
                  <td>{formatDelta(compare.periods.delta.kwh_per_unit, 2)} kWh/unit</td>
                </tr>
              </tbody>
            </table>
          </section>
          <section className="panel">
            <h2>Area and asset comparison{compare.area_month ? ` · ${compare.area_month}` : ""}</h2>
            <table className="plain">
              <thead>
                <tr>
                  <th>Area</th>
                  <th>Energy</th>
                  <th>Peak demand</th>
                  <th>Share of submeter kWh</th>
                </tr>
              </thead>
              <tbody>
                {compare.areas.map((area) => (
                  <tr key={area.meter_id}>
                    <td>{area.name}</td>
                    <td>{area.energy_kwh.toFixed(0)} kWh</td>
                    <td>{area.peak_demand_kw != null ? `${area.peak_demand_kw.toFixed(1)} kW` : "—"}</td>
                    <td>{area.share_of_submeter_kwh != null ? `${(area.share_of_submeter_kwh * 100).toFixed(1)}%` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      ) : (
        <p className="status">Comparing periods and areas…</p>
      )}

      <section className="panel">
        <h2>What-if: shift load out of the peak window</h2>
        <p className="hint">
          Default measure: move a stated kW block from weekdays 14:00–16:00 to 05:00–07:00 and recompute NL-TOU-D3 cost.
          The result is an estimate, not a guaranteed bill reduction.
        </p>
        <form className="toolbar" onSubmit={runWhatIf} noValidate>
          <label>
            Shift
            <input
              type="number"
              min={1}
              max={200}
              value={Number.isFinite(shiftKw) ? shiftKw : ""}
              onChange={(event) => setShiftKw(Number(event.target.value))}
            />
            kW
          </label>
          <button type="submit">Recompute cost</button>
        </form>
        {whatIfError ? <p className="status error">{whatIfError}</p> : null}
        {whatIf ? (
          <div>
            <p>
              <strong>{whatIf.estimate_label}</strong>
            </p>
            <p>
              Shifted energy {whatIf.shifted_kwh.toFixed(1)} kWh. Baseline {money(whatIf.baseline.total_cost_usd)} → after{" "}
              {money(whatIf.after.total_cost_usd)}. Estimated savings {money(whatIf.estimated_savings_usd)}.
            </p>
            <p className="hint">
              Energy-cost delta {money(whatIf.energy_cost_delta_usd)}. Demand-cost delta {money(whatIf.demand_cost_delta_usd)}.
              Billing demand {whatIf.baseline.billing_demand_kw?.toFixed(1)} kW → {whatIf.after.billing_demand_kw?.toFixed(1)} kW.
            </p>
            <p className="hint">{whatIf.formulas.savings}. {whatIf.formulas.note}</p>
          </div>
        ) : null}
      </section>
    </>
  );
}
