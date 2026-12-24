import { useEffect, useState } from "react";

type Recommendation = {
  id: string;
  title: string;
  driver: string;
  formula: string;
  action: string;
};

export default function RecommendView() {
  const [items, setItems] = useState<Recommendation[]>([]);
  const [note, setNote] = useState("");
  const [month, setMonth] = useState("");
  const [formulas, setFormulas] = useState<{ name: string; formula: string }[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      fetch("/api/recommendations").then((response) => {
        if (!response.ok) throw new Error("Recommendations request failed");
        return response.json();
      }),
      fetch("/api/formulas").then((response) => response.json()),
    ])
      .then(([recs, formulaData]) => {
        setItems(recs.recommendations);
        setNote(recs.note);
        setMonth(recs.month);
        setFormulas(formulaData.items);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  if (error) return <p className="status error">{error}</p>;
  if (!items.length) return <p className="status">Evaluating recommendation rules against the computed drivers…</p>;

  return (
    <>
      <p className="recon">
        Month {month}. {note}
      </p>
      <section className="stack">
        {items.map((item) => (
          <article className="panel" key={item.id}>
            <h2>{item.title}</h2>
            <p>
              <strong>Computed driver. </strong>
              {item.driver}
            </p>
            <p className="hint">Formula: {item.formula}</p>
            <p>{item.action}</p>
          </article>
        ))}
      </section>
      <section className="panel">
        <h2>Formula drawer</h2>
        <table className="plain">
          <tbody>
            {formulas.map((item) => (
              <tr key={item.name}>
                <th>{item.name}</th>
                <td>{item.formula}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
