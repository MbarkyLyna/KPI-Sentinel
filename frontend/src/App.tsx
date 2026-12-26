import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import * as echarts from "echarts";
import "./style.css";

type Point = { day: string; y: number };
type Anomaly = { ds: string; y: number; mid: number; lo: number; hi: number; severity: number; holiday: string };
type Part = { name: string; delta: number };
type Dash = {
  history: Point[];
  forecast: { ds: string; lo: number; mid: number; hi: number; model: string }[];
  anomalies: Anomaly[];
  scores: { model: string; mase: number; wape: number; coverage90: number; selected: number; calibrated: number | null }[];
  reviews: { day: string; verdict: string; note: string }[];
};
type Why = {
  summary: { text: string; source: string };
  products: Part[]; countries: Part[]; baseline: string[];
  model: { predicted: number; actual: number; factors: { name: string; value: number; effect: number }[] };
};
const fmt = (n: number) => n.toLocaleString("en-GB", { maximumFractionDigits: 0 });

async function get<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  if (!r.ok) throw new Error(`Request failed (${r.status}). Check that the API is running and the pipeline has finished.`);
  return r.json();
}

function Chart({ option, onPick, height }: { option: echarts.EChartsCoreOption; onPick?: (d: string) => void; height: number }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const c = echarts.init(el.current!);
    c.setOption(option);
    c.on("click", (p: any) => p.seriesName === "Anomaly" && onPick?.(p.value[0]));
    const resize = () => c.resize();
    window.addEventListener("resize", resize);
    return () => { window.removeEventListener("resize", resize); c.dispose(); };
  }, [JSON.stringify(option)]); // keeps zoom when unrelated state changes
  return <div ref={el} style={{ height }} />;
}

const bars = (rows: { name: string; v: number }[]) => ({
  grid: { left: 190, right: 30, top: 5, bottom: 25 }, tooltip: {},
  xAxis: { type: "value" },
  yAxis: { type: "category", inverse: true, data: rows.map(r => r.name), axisLabel: { width: 175, overflow: "truncate" } },
  series: [{ type: "bar", data: rows.map(r => ({ value: Math.round(r.v), itemStyle: { color: r.v < 0 ? "#c2362b" : "#17766e" } })) }],
});

function App() {
  const [kpi, setKpi] = useState("revenue");
  const [dash, setDash] = useState<Dash>();
  const [day, setDay] = useState("");
  const [why, setWhy] = useState<Why>();
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const load = () => get<Dash>(`/api/dashboard/${kpi}`).then(setDash).catch(e => setError(e.message));
  useEffect(() => { setDash(undefined); setDay(""); setError(""); load(); }, [kpi]);
  useEffect(() => {
    setWhy(undefined);
    setNote(dash?.reviews.find(r => r.day === day)?.note ?? "");
    let live = true;
    if (day) get<Why>(`/api/explain/${kpi}/${day}`).then(w => live && setWhy(w)).catch(e => setError(e.message));
    return () => { live = false; };
  }, [day]);

  const save = (verdict: string) =>
    get("/api/review", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kpi, day, verdict, note }) })
      .then(load).catch(e => setError(e.message));
  const verdictOf = (d: string) => dash?.reviews.find(r => r.day === d)?.verdict;

  const main = dash && {
    tooltip: { trigger: "axis" }, legend: { data: ["Actual", "Forecast", "Anomaly"] },
    grid: { left: 70, right: 20, bottom: 70 }, xAxis: { type: "time" }, yAxis: { type: "value" },
    dataZoom: [{ type: "slider" }, { type: "inside" }],
    series: [
      { name: "Actual", type: "line", showSymbol: false, color: "#1d2b4f", lineStyle: { width: 1 }, data: dash.history.map(p => [p.day, p.y]) },
      { name: "low", type: "line", stack: "band", showSymbol: false, lineStyle: { opacity: 0 }, data: dash.forecast.map(f => [f.ds, f.lo]) },
      { name: "90% range", type: "line", stack: "band", showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { color: "#17766e", opacity: 0.2 }, data: dash.forecast.map(f => [f.ds, f.hi - f.lo]) },
      { name: "Forecast", type: "line", showSymbol: false, color: "#17766e", data: dash.forecast.map(f => [f.ds, f.mid]) },
      { name: "Anomaly", type: "scatter", color: "#c2362b", symbolSize: 9, data: dash.anomalies.map(a => [a.ds, a.y]) },
    ],
  };

  return (
    <main>
      <header>
        <h1>KPI Sentinel</h1>
        <nav>{["revenue", "orders", "customers"].map(k => <button key={k} aria-pressed={k === kpi} onClick={() => setKpi(k)}>{k}</button>)}</nav>
      </header>
      <details open>
        <summary>How to use</summary>
        <ol>
          <li>Pick a KPI. Red dots are days that fell outside the range forecast before they happened.</li>
          <li>Click a red dot, or a row in the list, to see which products, countries and behaviours moved.</li>
          <li>Record your verdict: confirmed, expected (for example a holiday) or dismissed.</li>
          <li>Drag the slider under the chart to zoom. The green band is the next 14 days.</li>
        </ol>
      </details>
      {error && <p role="alert">{error}</p>}
      {!dash && !error && <p>Loading data…</p>}
      {dash && main && <>
        <Chart option={main} onPick={setDay} height={400} />
        <div className="split">
          <section>
            <h2>Anomalies, strongest first</h2>
            <ul>{dash.anomalies.map(a => <li key={a.ds}>
              <button aria-pressed={a.ds === day} onClick={() => setDay(a.ds)}>
                <span>{a.ds}{a.holiday && ` (${a.holiday})`}</span><span>{a.y > a.mid ? "Above" : "Below"}: {fmt(a.y)} vs {fmt(a.mid)}</span><em>{verdictOf(a.ds) ?? "to review"}</em>
              </button></li>)}</ul>
          </section>
          <section>
            {!day && <p>Select an anomaly to see what changed.</p>}
            {day && !why && <p>Analysing {day}…</p>}
            {why && <>
              <h2>{day}</h2>
              <p>{why.summary.text} <small>({why.summary.source})</small></p>
              <h3>Net revenue change by product (GBP)</h3>
              <Chart height={220} option={bars(why.products.map(p => ({ name: p.name, v: p.delta })))} />
              <h3>Net revenue change by country (GBP)</h3>
              <Chart height={220} option={bars(why.countries.map(p => ({ name: p.name, v: p.delta })))} />
              <p><small>Compared with the average of {why.baseline.join(", ")}.</small></p>
              <h3>Behaviour factors (SHAP)</h3>
              <Chart height={220} option={bars(why.model.factors.map(f => ({ name: f.name.replaceAll("_", " "), v: f.effect })))} />
              <p><small>The explanatory model estimates {fmt(why.model.predicted)}; actual was {fmt(why.model.actual)}. These are associations, not proof of cause.</small></p>
              <textarea aria-label="Review note" placeholder="Note" value={note} onChange={e => setNote(e.target.value)} />
              {["confirmed", "expected", "dismissed"].map(v => <button key={v} aria-pressed={verdictOf(day) === v} onClick={() => save(v)}>{v}</button>)}
            </>}
          </section>
        </div>
        <h2>Forecast accuracy on unseen weeks</h2>
        <table><thead><tr><th>Model</th><th>MASE</th><th>WAPE</th><th>90% raw coverage, last 8 weeks</th><th>Calibrated, all weeks</th></tr></thead>
          <tbody>{dash.scores.map(s => <tr key={s.model}><td>{s.model}{s.selected ? " (in use)" : ""}</td><td>{s.mase.toFixed(2)}</td><td>{(s.wape * 100).toFixed(1)}%</td><td>{(s.coverage90 * 100).toFixed(0)}%</td><td>{s.calibrated == null ? "" : `${(s.calibrated * 100).toFixed(0)}%`}</td></tr>)}</tbody></table>
      </>}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
