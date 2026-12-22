import { useMemo, useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Upload,
  ArrowRight,
  Download,
  Box,
  ChartNoAxesCombined,
  PackageSearch,
  FlaskConical,
  ShieldCheck,
  X,
  ArrowUpRight,
  CalendarDays,
  RotateCcw,
} from "lucide-react";
import {
  readData,
  Dataset,
  Settings,
  inventory,
  group,
  total,
  download,
  dateBack,
} from "./model";
import { fmt, money, pct, nice, setMoney, currency } from "./format";
import Room, { Stat } from "./Room";
import daily from "../data/daily.csv";
import catalog from "../data/catalog.csv";
import audit from "../reports/evidence.json";
import scenario from "../reports/scenario.json";
const demo = readData(daily, catalog);
const pages = ["Rescue room", "Business pulse", "Inventory", "Model review"];
const icons = [Box, ChartNoAxesCombined, PackageSearch, FlaskConical];
const titles = [
  "Allocate limited stock",
  "Find the growth gaps",
  "Plan replenishment",
  "Test the assumptions",
];
const initial = (d: Dataset, sku: string): Settings =>
  d === demo && sku === "6"
    ? { sku, stock: 500, surge: 1.25, delay: 7, floor: 0.3 }
    : {
        sku,
        stock: d.items.find((r) => r.sku === sku)!.stock,
        surge: 1,
        delay: 0,
        floor: 0.3,
      };
function Pulse({ d }: { d: Dataset }) {
  const periods=[...new Set([7,28,90].map(n=>Math.min(n,Math.max(1,Math.floor(d.days/2)))))]
  const [period, periodSet] = useState(periods[1]??periods[0]);
  const n = Math.min(period, Math.max(1, Math.floor(d.days / 2))),
    start = dateBack(d.end, n - 1);
  const current = d.rows.filter((r) => r.date >= start),
    prior = d.rows.filter(
      (r) => r.date < start && r.date >= dateBack(start, n),
    );
  const t = total(current),
    prev = total(prior);
  const rows = d.channels
    .map((channel) => {
      const a = total(current.filter((r) => r.channel === channel)),
        b = total(prior.filter((r) => r.channel === channel));
      return {
        channel,
        ...a,
        gain: a.profit - b.profit,
        salesGain: a.sales - b.sales,
        adChange: a.ads - b.ads,
      };
    })
    .sort((a, b) => a.gain - b.gain);
  const profit = rows[0];
  const winners = group(current, (r) => r.sku)
    .map(([sku, list]) => {
      const a = total(list),
        b = total(prior.filter((r) => r.sku === sku));
      return {
        item: d.items.find((r) => r.sku === sku)!,
        gain: a.profit - b.profit,
        ...a,
      };
    })
    .sort((a, b) => b.gain - a.gain);
  const uplift = winners[0];
  const diff = (v: number) => (v > 0 ? "+" : "") + money(v);
  const compare = prior.length > 0;
  const high = Math.max(1, ...rows.map((r) => Math.abs(r.gain)));
  return (
    <>
      <section className="card">
        <div className="row">
          <h2>Channel economics</h2>
          <select
            aria-label="Period"
            value={period}
            onChange={(e) => periodSet(+e.target.value)}
          >
            {periods.map((n) => (
              <option key={n} value={n}>
                Last {n} {n===1?"day":"days"}
              </option>
            ))}
          </select>
        </div>
        <p>
          {nice(start)} – {nice(d.end)} ·{" "}
          {compare
            ? "Changes against the preceding " + n + " days"
            : "No earlier activity for comparison"}
        </p>
        <div className="metrics">
          <Stat
            label="Net sales"
            value={money(t.sales)}
            note={compare ? diff(t.sales - prev.sales) : "Current period"}
          />
          <Stat
            label="Contribution"
            value={money(t.profit)}
            note={compare ? diff(t.profit - prev.profit) : "After ad costs"}
          />
          <Stat
            label="Advertising"
            value={money(t.ads)}
            note={compare ? diff(t.ads - prev.ads) : "Current period"}
          />
          <Stat
            label="Margin"
            value={pct(t.sales ? t.profit / t.sales : null)}
            note={fmt(t.units) + " units"}
          />
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Channel",
                  "Net sales",
                  "Sales change",
                  "Ad spend",
                  "Contribution",
                  "CM change",
                ].map((v) => (
                  <th key={v}>{v}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.channel}>
                  <td>{r.channel}</td>
                  <td>{money(r.sales)}</td>
                  <td>{compare ? diff(r.salesGain) : "—"}</td>
                  <td>{money(r.ads)}</td>
                  <td>{money(r.profit)}</td>
                  <td className={r.gain < 0 ? "neg" : "pos"}>
                    {compare ? diff(r.gain) : "—"}
                    {compare && (
                      <i
                        className="stripe"
                        style={{ width: (100 * Math.abs(r.gain)) / high + "%" }}
                      />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {compare && (
        <div className="pair">
          <section className="card">
            <div className="eyebrow">Channel review</div>
            <h2>{profit.channel}</h2>
            <p>
              Contribution changed by {diff(profit.gain)}. Before advertising,
              the change was {diff(profit.gain + profit.adChange)}. Ad spend
              changed by {diff(profit.adChange)}.
            </p>
            <b>
              {profit.gain < 0
                ? "Check unit costs and test bid changes against a control."
                : "Check whether the gain persists before raising spend."}
            </b>
          </section>
          {uplift && (
            <section className="card">
              <div className="eyebrow">Top active product by change</div>
              <h2>{uplift.item.product}</h2>
              <p>
                Contribution changed by {diff(uplift.gain)} across{" "}
                {fmt(uplift.units)} units in the latest period. Stock on hand is{" "}
                {fmt(uplift.item.stock)} units.
              </p>
              <b>
                {uplift.gain > 0 && uplift.profit > 0
                  ? "Check supply before testing a larger campaign."
                  : "Review the unit economics before expanding."}
              </b>
            </section>
          )}
        </div>
      )}
      <section className="card">
        <h2>Product opportunities</h2>
        <p>
          Active products ranked by contribution change. Contribution deducts
          variable cost and advertising from net sales. Fixed overheads are
          excluded.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Product",
                  "Units",
                  "Net sales",
                  "Contribution",
                  "CM change",
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {winners.map((a) => (
                <tr key={a.item.sku}>
                  <td>{a.item.product}</td>
                  <td>{fmt(a.units)}</td>
                  <td>{money(a.sales)}</td>
                  <td>{money(a.profit)}</td>
                  <td>{compare ? diff(a.gain) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
function Stock({ d, open }: { d: Dataset; open: (s: string) => void }) {
  const [filter, set] = useState("All");
  const list = useMemo(() => inventory(d), [d]);
  const filtered = list.filter((v) => filter === "All" || v.risk === filter);
  const cols = [
    "Product",
    "SKU",
    "Stock",
    "Units/day",
    "Cover (d)",
    "Lead (d)",
    "Risk",
    "Order",
  ];
  const values = filtered.map((v) => [
    v.product,
    v.sku,
    v.stock,
    v.rate.toFixed(2),
    Number.isFinite(v.cover) ? v.cover.toFixed(1) : "—",
    v.lead_days,
    v.risk,
    v.reorder,
  ]);
  return (
    <section className="card">
      <div className="row">
        <h2>
          {list.filter((r) => r.risk === "Urgent").length} products could run
          out before delivery
        </h2>
        <button
          className="inline"
          onClick={() => download("atlas-stock.csv", [cols, ...values])}
        >
          <Download />
          Export CSV
        </button>
      </div>
      <p>
        Based on the last {Math.min(28, d.days)} days of dispatches. Choose a
        product to simulate a delay using its recorded stock.
      </p>
      <div className="filters">
        {["All", "Urgent", "Watch", "OK", "Inactive"].map((v) => (
          <button key={v} aria-pressed={v === filter} onClick={() => set(v)}>
            {v} ·{" "}
            {v === "All"
              ? list.length
              : list.filter((r) => r.risk === v).length}
          </button>
        ))}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {cols.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {values.map((row) => (
              <tr key={row[1]}>
                <td>
                  <button
                    className="inline"
                    onClick={() => open(String(row[1]))}
                  >
                    {row[0]}
                    <ArrowUpRight />
                  </button>
                </td>
                {row.slice(1).map((v, i) => (
                  <td key={i}>
                    {i === 5 ? <span className={"tag " + v}>{v}</span> : v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!values.length && <p>No products match this status.</p>}
      <p>
        Urgent means cover is shorter than lead time. Watch means under seven
        extra days. Suggested orders for these items target lead time plus 14
        days, assuming no inbound stock. Check open orders before buying.
        Inactive means zero recent dispatches.
      </p>
    </section>
  );
}
function Review() {
  return (
    <>
      <section className="card">
        <div className="eyebrow">Python study · simulated retailer only</div>
        <h2>Did the optimiser earn its keep?</h2>
        <p>
          In a replay of {nice(audit.test_start)} – {nice(audit.test_end)}, each
          product received stock equal to 75% of its predicted demand, rounded
          down. The optimiser reserved 30% of channel demand where possible.
          Prices and unit costs were frozen before the replay.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Allocation</th>
                <th>Contribution</th>
                <th>Fill rate</th>
                <th>Units served</th>
              </tr>
            </thead>
            <tbody>
              {audit.replay.map((p) => (
                <tr key={p.policy}>
                  <td>{p.policy}</td>
                  <td>{money(p.contribution)}</td>
                  <td>{pct(p.fill_rate)}</td>
                  <td>{fmt(p.served)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="insight">
          The optimiser earned{" "}
          {money(audit.replay[0].contribution - audit.replay[1].contribution)}{" "}
          more than proportional allocation but served{" "}
          {audit.replay[1].served - audit.replay[0].served} fewer units. If a
          contract rewards fill rate, increasing the channel minimum may be
          worthwhile.
        </div>
      </section>
      <section className="card">
        <h2>Which forecast won?</h2>
        <p>
          Models were selected on three earlier rolling windows. Lower weighted
          absolute percentage error (WAPE) is better. The final 14 days were
          held out.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th>Validation WAPE</th>
                <th>Holdout WAPE</th>
              </tr>
            </thead>
            <tbody>
              {audit.models.map((m) => (
                <tr key={m.model}>
                  <td>
                    {m.model}
                    {m.model === audit.model ? " · selected" : ""}
                  </td>
                  <td>{pct(m.validation_wape)}</td>
                  <td>{(m.test_wape * 100).toFixed(3)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          Ridge regression won validation. The 28-day average performed slightly
          better on the final fortnight. One holdout is insufficient to
          establish a lasting advantage.
        </p>
      </section>
      <section className="card">
        <h2>Two ways to run a scenario</h2>
        <p>
          The offline browser uses each channel’s trailing average with 400
          planning and 400 evaluation draws. The Python API uses the selected
          product forecast and historical channel mix with 1,000 draws per
          stage. The numbers can differ.
        </p>
        <p>
          For 500 SPF fluid units, 1.25× demand and a seven-day delay, the
          Python model estimated a {money(scenario.policies[0].mean_delta)} gain
          relative to proportional allocation at a 30% minimum. This is a
          simulation, not measured business savings.
        </p>
        <a href="https://github.com/Ranganpandey05/bloomledger">
          Explore the source and validation reports ↗
        </a>
      </section>
    </>
  );
}
function Import({
  close,
  onLoad,
}: {
  close: () => void;
  onLoad: (d: Dataset, c: string) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [sales, setSales] = useState<File>(),
    [items, setItems] = useState<File>(),
    [cur, setCur] = useState(currency),
    [error, setErr] = useState("");
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  async function load() {
    try {
      if (!sales || !items) throw Error("Choose both files.");
      if (sales.size + items.size > 15000000)
        throw Error("Use files under 15 MB combined.");
      const d = readData(await sales.text(), await items.text());
      onLoad(d, cur);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not read the files.");
    }
  }
  return (
    <dialog ref={ref} onCancel={close} aria-label="Import business data">
      <div className="row">
        <h2>Use your own data</h2>
        <button className="inline" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <p className="flex">
        <ShieldCheck />
        Your CSV files stay in this browser tab. Refresh to clear them.
      </p>
      <p>
        Use UTF-8 CSVs with the exact headers below. Download examples to see
        the format. Use one currency and exclude customer identifiers.
      </p>
      <label>
        Daily sales · one row per date, SKU and channel
        <input
          type="file"
          accept=".csv"
          onChange={(e) => setSales(e.target.files?.[0])}
        />
      </label>
      <code>date,sku,channel,units,revenue,cost,ad_spend</code>
      <p>
        Use YYYY-MM-DD, dispatched units, net sales, variable costs excluding
        ads, and allocated ad spend. Missing dates count as zero. Include 84
        days if possible.
      </p>
      <label>
        Catalog · one row per SKU
        <input
          type="file"
          accept=".csv"
          onChange={(e) => setItems(e.target.files?.[0])}
        />
      </label>
      <code>sku,product,category,stock,lead_days</code>
      <p>
        Use matching SKUs, current stock and supplier lead time from 1 to 90
        days. Limit 250 products, 30 channels and 150,000 rows.
      </p>
      <label>
        Currency display
        <select value={cur} onChange={(e) => setCur(e.target.value)}>
          {[
            "INR",
            "USD",
            "GBP",
            "EUR",
            "CAD",
            "AUD",
            "AED",
            "SGD",
            "JPY",
            "BDT",
            "ZAR",
          ].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <div className="flex downloads">
        {[
          ["daily", daily],
          ["catalog", catalog],
        ].map(([name, data]) => (
          <button
            className="inline"
            key={name}
            onClick={() => {
              const a = document.createElement("a");
              a.href = URL.createObjectURL(
                new Blob([data], { type: "text/csv" }),
              );
              a.download = name + ".csv";
              a.click();
              setTimeout(() => URL.revokeObjectURL(a.href), 1000);
            }}
          >
            <Download />
            {name}.csv
          </button>
        ))}
      </div>
      {error && (
        <p role="alert" className="warning">
          {error}
        </p>
      )}
      <button className="primary" onClick={load}>
        Analyse files <ArrowRight />
      </button>
    </dialog>
  );
}
function App() {
  const [d, setD] = useState(demo),
    [page, go] = useState(0),
    [modal, show] = useState(false);
  const [p, set] = useState(initial(demo, "6"));
  const sample = d === demo;
  function change(data: Dataset, cur: string) {
    setMoney(cur);
    setD(data);
    set(initial(data, data === demo ? "6" : inventory(data)[0].sku));
    go(data === demo ? 0 : 1);
    show(false);
  }
  function switchPage(i: number) {
    go(i);
    window.scrollTo(0, 0);
  }
  return (
    <>
      <header>
        <div className="wrap row">
          <div className="brand">
            <span className="logo">
              <i />
              <i />
              <i />
            </span>
            Stockroom <em>Atlas</em>
          </div>
          <nav>
            {pages.map((name, i) => {
              const Icon = icons[i];
              return i === 3 && !sample ? null : (
                <button
                  key={name}
                  aria-pressed={page === i}
                  onClick={() => switchPage(i)}
                >
                  <Icon />
                  {name}
                </button>
              );
            })}
          </nav>
          <button className="primary" onClick={() => show(true)}>
            <Upload />
            Import data
          </button>
        </div>
      </header>
      <main className="wrap">
        <div className="row title">
          <div>
            <div className="eyebrow">
              {pages[page]} &nbsp; / &nbsp; {currency}
            </div>
            <h1>{titles[page]}</h1>
          </div>
          <div className="context">
            <span className="flex">
              <i />
              {sample ? "Simulated retailer" : "Local files"} · {d.items.length}{" "}
              products
            </span>
            <small className="flex">
              <CalendarDays />
              {nice(d.start)} – {nice(d.end)}
            </small>
            {!sample && (
              <button className="inline" onClick={() => change(demo, "INR")}>
                <RotateCcw />
                Restore demo
              </button>
            )}
          </div>
        </div>
        {d.days < 28 && (
          <p className="warning">
            Only {d.days} days available. Treat these estimates as exploratory.
          </p>
        )}
        {page === 0 ? (
          <Room d={d} p={p} set={set} reset={(sku) => set(initial(d, sku))} />
        ) : page === 1 ? (
          <Pulse d={d} />
        ) : page === 2 ? (
          <Stock
            d={d}
            open={(sku) => {
              set({
                ...initial(d, sku),
                stock: d.items.find((i) => i.sku === sku)!.stock,
              });
              switchPage(0);
            }}
          />
        ) : (
          <Review />
        )}
      </main>
      <footer className="wrap row">
        <span>Stockroom Atlas · Scenario estimates only</span>
        <div className="flex">
          <a href="retail.html" target="_blank" rel="noreferrer">
            BloomLedger case study ↗
          </a>
          <a
            href="https://github.com/Ranganpandey05/bloomledger"
            target="_blank"
            rel="noreferrer"
          >
            GitHub ↗
          </a>
        </div>
      </footer>
      {modal && <Import close={() => show(false)} onLoad={change} />}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
