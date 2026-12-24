import { useEffect, useState } from "react";
import { fetchCost, fetchTariff, type CostResponse, type Tariff } from "./api";

function money(value: number) {
  return value.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export default function CostView() {
  const [tariff, setTariff] = useState<Tariff | null>(null);
  const [cost, setCost] = useState<CostResponse | null>(null);
  const [month, setMonth] = useState<string | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchTariff().then(setTariff).catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    fetchCost(month)
      .then((data) => {
        setCost(data);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }, [month]);

  if (error) return <p className="status error">{error}</p>;
  if (!tariff || !cost) return <p className="status">Calculating cost from the documented tariff…</p>;

  return (
    <>
      <section className="toolbar">
        <label>
          Billing month
          <select value={cost.month} onChange={(event) => setMonth(event.target.value)}>
            {cost.available_months.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
      </section>

      <p className="recon">{cost.note}</p>

      <section className="ledger">
        <div>
          <span>Month energy</span>
          <strong>{cost.energy_kwh.toFixed(0)} kWh</strong>
        </div>
        <div>
          <span>Energy charge</span>
          <strong>{money(cost.energy_cost_usd)}</strong>
        </div>
        <div>
          <span>Billing demand</span>
          <strong>{cost.billing_demand_kw != null ? `${cost.billing_demand_kw.toFixed(1)} kW` : "undefined"}</strong>
        </div>
        <div>
          <span>Estimated month cost</span>
          <strong>{money(cost.total_cost_usd)}</strong>
        </div>
      </section>

      <section className="split">
        <div className="panel">
          <h2>Tariff {tariff.schedule}</h2>
          <table className="plain">
            <tbody>
              <tr>
                <th>Customer charge</th>
                <td>{money(tariff.customer_charge_usd)} / month</td>
              </tr>
              <tr>
                <th>Off-peak energy</th>
                <td>${tariff.energy_rates_usd_per_kwh.off_peak.toFixed(3)} / kWh</td>
              </tr>
              <tr>
                <th>Shoulder energy</th>
                <td>${tariff.energy_rates_usd_per_kwh.shoulder.toFixed(3)} / kWh</td>
              </tr>
              <tr>
                <th>On-peak energy</th>
                <td>${tariff.energy_rates_usd_per_kwh.on_peak.toFixed(3)} / kWh</td>
              </tr>
              <tr>
                <th>Demand charge</th>
                <td>${tariff.demand_rate_usd_per_kw.toFixed(2)} / kW-month</td>
              </tr>
            </tbody>
          </table>
          <p className="hint">{tariff.billing_demand}</p>
          <p className="hint">{tariff.on_peak_weekdays}. {tariff.shoulder_weekdays}. {tariff.off_peak}.</p>
        </div>
        <div className="panel">
          <h2>Cost identity</h2>
          <ul className="formula-list">
            <li>{cost.formulas.interval_kwh}</li>
            <li>{cost.formulas.energy_cost}</li>
            <li>{cost.formulas.demand_cost}</li>
            <li>{cost.formulas.total}</li>
          </ul>
          <p>
            Customer {money(cost.customer_charge_usd)} + energy {money(cost.energy_cost_usd)} + demand{" "}
            {money(cost.demand_cost_usd)} = {money(cost.total_cost_usd)}
          </p>
          {cost.billing_demand_interval ? (
            <p className="hint">
              Billing demand interval: {cost.billing_demand_interval.ts_local.replace("T", " ").slice(0, 16)} at{" "}
              {cost.billing_demand_interval.demand_kw.toFixed(1)} kW.
            </p>
          ) : (
            <p className="hint">No on-peak interval in this month, so billing demand is undefined.</p>
          )}
        </div>
      </section>

      <section className="panel">
        <h2>Energy by time-of-use period</h2>
        <table className="plain">
          <thead>
            <tr>
              <th>Period</th>
              <th>Energy</th>
              <th>Rate</th>
              <th>Energy cost</th>
            </tr>
          </thead>
          <tbody>
            {cost.periods.map((period) => (
              <tr key={period.period}>
                <td>{period.period.replace("_", " ")}</td>
                <td>{period.energy_kwh.toFixed(1)} kWh</td>
                <td>${period.rate_usd_per_kwh.toFixed(3)} / kWh</td>
                <td>{money(period.energy_cost_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
