import { useMemo, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ArrowDownRight,
  Boxes,
  ChartNoAxesCombined,
  ShieldCheck,
  Clock3,
  TriangleAlert,
  RotateCcw,
  Download,
  Layers,
  Info,
} from "lucide-react";
import { simulate, download, Dataset, Settings } from "./model";
import { fmt, money, pct } from "./format";

export function Stat({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note: string;
}) {
  return (
    <div className="stat">
      <span>{label}</span>
      <b>{value}</b>
      <small>{note}</small>
    </div>
  );
}
function Slider({
  label,
  value,
  min,
  max,
  step,
  show,
  change,
  icon: Icon,
  hint,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  show: string;
  change: (n: number) => void;
  icon: typeof Boxes;
  hint: string;
}) {
  return (
    <div className="control">
      <div className="row">
        <span className="flex">
          <Icon size={16} />
          {label}
        </span>
        <b>{show}</b>
      </div>
      <input
        type="range"
        aria-label={label}
        value={value}
        min={min}
        max={max}
        step={step}
        style={{
          background:
            "linear-gradient(to right,var(--teal) " +
            ((value - min) * 100) / (max - min) +
            "%,#dde5e3 0%)",
        }}
        onChange={(e) => change(+e.target.value)}
      />
      <small>{hint}</small>
    </div>
  );
}
export default function Room({
  d,
  p,
  set,
  reset,
}: {
  d: Dataset;
  p: Settings;
  set: (s: Settings) => void;
  reset: (s: string) => void;
}) {
  const result = useMemo(() => simulate(d, p), [d, p]);
  const { h, need, policies, stats, feasible, requested } = result;
  const [best, prop] = policies;
  const [edited, edit] = useState<{
    scenario: Settings;
    amounts: number[];
  } | null>(null);
  const [penalty, penalize] = useState(0);
  const amounts = edited?.scenario === p ? edited.amounts : prop.a;
  const custom = result.score("Your plan", amounts);
  const valid = custom.remaining >= 0;
  const comparison = valid ? [...policies, custom] : policies;
  const adjusted = (entry: typeof best) =>
    entry.value - penalty * (result.avgDemand - entry.sold);
  const delta = best.value - prop.value;
  const item = d.items.find((i) => i.sku === p.sku)!;
  const scale = Math.max(1, ...best.a, ...prop.a);
  const ranking = stats
    .map((r, i) => ({ ...r, n: best.a[i], b: prop.a[i] }))
    .sort((a, b) => b.n - a.n || b.b - a.b);
  const largest = [...ranking].sort((a, b) => b.n - b.b - (a.n - a.b))[0];
  const save = () =>
    download("atlas-allocation.csv", [
      [
        "SKU",
        "Product",
        "Horizon days",
        "Stock",
        "Demand factor",
        "Minimum share",
        "Channel",
        "Expected units",
        "Margin per unit",
        "Optimised",
        "Proportional",
        "Equal",
        "Minimum",
        "Your plan",
      ],
      ...stats.map((s, i) => [
        p.sku,
        item.product,
        h,
        p.stock,
        p.surge,
        p.floor,
        s.name,
        s.demand.toFixed(2),
        s.margin.toFixed(2),
        best.a[i],
        prop.a[i],
        policies[2].a[i],
        s.minimum,
        valid ? amounts[i] : "Over budget",
      ]),
    ]);
  return (
    <>
      <div className="board">
        <aside className="card controls">
          <div className="row">
            <h2>Scenario</h2>
            <button
              className="inline"
              onClick={() => {
                penalize(0);
                edit(null);
                reset(p.sku);
              }}
            >
              <RotateCcw />
              Reset
            </button>
          </div>
          <label>
            Product
            <select value={p.sku} onChange={(e) => reset(e.target.value)}>
              {[...d.items]
                .sort((a, b) => a.product.localeCompare(b.product))
                .map((r) => (
                  <option key={r.sku} value={r.sku}>
                    {r.product} · {r.sku}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Available stock
            <div className="entry">
              <Boxes size={18} />
              <input
                aria-label="Available stock"
                type="number"
                min="0"
                max="1000000"
                step="1"
                value={p.stock}
                onFocus={(e) => e.target.select()}
                onChange={(e) =>
                  set({
                    ...p,
                    stock: Math.round(
                      Math.max(0, Math.min(1e6, +e.target.value)),
                    ),
                  })
                }
              />
              <span>units</span>
            </div>
          </label>
          <button
            className="inline hint"
            onClick={() => set({ ...p, stock: item.stock })}
          >
            Use recorded stock · {fmt(item.stock)} <ArrowRight />
          </button>
          <Slider
            icon={ChartNoAxesCombined}
            label="Demand"
            value={p.surge}
            min={1}
            max={4}
            step={0.05}
            change={(surge) => set({ ...p, surge })}
            show={p.surge.toFixed(2) + "×"}
            hint="Multiplier on the last 28 days"
          />
          <Slider
            icon={Clock3}
            label="Supplier delay"
            value={p.delay}
            min={0}
            max={30}
            step={1}
            change={(delay) => set({ ...p, delay })}
            show={"+" + p.delay + " d"}
            hint={item.lead_days + " days standard lead time"}
          />
          <Slider
            icon={ShieldCheck}
            label="Channel minimum"
            value={p.floor}
            min={0}
            max={1}
            step={0.05}
            change={(floor) => set({ ...p, floor })}
            show={Math.round(p.floor * 100) + "%"}
            hint="Share of each channel’s expected demand"
          />
        </aside>
        <div className="stack">
          <section className="hero">
            <div className="row">
              <div className="eyebrow heroLabel">
                <Layers />
                Allocation impact
              </div>
              <div className="pill">{h} days to resupply</div>
            </div>
            <div className="lead">
              {delta > 0 ? "+" : ""}
              {money(delta)}{" "}
              {delta >= 0 ? <ArrowUpRight /> : <ArrowDownRight />}
            </div>
            <div className="heroNote">
              Expected contribution change vs proportional allocation
            </div>
            <div className="heroStats">
              <Stat label="Demand" value={fmt(need)} note="Expected units" />
              <Stat
                label="Fill rate"
                value={pct(best.fill)}
                note={
                  prop.fill === null
                    ? "No demand"
                    : pct(prop.fill) + " proportional"
                }
              />
              <Stat
                label="Unmet demand"
                value={fmt(Math.max(0, result.avgDemand - best.sold))}
                note="Approx. units"
              />
              <Stat
                label="Shortage risk"
                value={pct(result.prob)}
                note="Demand exceeds stock"
              />
            </div>
          </section>
          {!feasible && (
            <div className="warning flex">
              <TriangleAlert />
              Minimums require {fmt(requested)} units. With {fmt(p.stock)}{" "}
              available, quotas are scaled down. Reduce the minimum or add
              stock.
            </div>
          )}
          <section className="card plan">
            <div className="row">
              <h2>Where to send stock</h2>
              <button className="inline" onClick={save}>
                <Download />
                Export CSV
              </button>
            </div>
            <div className="legend">
              <i />
              Optimised units <i className="gray" />
              Proportional units
            </div>
            {ranking.length ? (
              ranking.map((r) => (
                <div className="barrow" key={r.name}>
                  <b>{r.name}</b>
                  <div className="tracks">
                    <i style={{ width: (r.n * 100) / scale + "%" }} />
                    <i
                      className="gray"
                      style={{ width: (r.b * 100) / scale + "%" }}
                    />
                  </div>
                  <strong>{fmt(r.n)}</strong>
                  <span>{fmt(r.b)}</span>
                </div>
              ))
            ) : (
              <p>No dispatches in the last 84 days.</p>
            )}
            <div className="insight flex">
              <Info />
              {!need
                ? "No recent demand. Check for stockouts and missing records before making a plan."
                : !feasible
                  ? "Stock cannot meet the requested channel protection. Review contracts before dispatch."
                  : delta < 0
                    ? "This plan earns less in the evaluation scenarios. Check the trade-off before changing allocation."
                    : largest && largest.n > largest.b
                      ? "Send " +
                        fmt(largest.n - largest.b) +
                        " more units to " +
                        largest.name +
                        " than a proportional split. Its historical pre-ad contribution is " +
                        money(largest.margin) +
                        " per unit."
                      : "The optimiser found no channel to increase above its proportional share."}{" "}
              {best.remaining > 0
                ? fmt(best.remaining) + " units held back."
                : ""}
            </div>
          </section>
        </div>
      </div>
      <section className="card">
        <details className="challenge">
          <summary>
            Try your own split and price the cost of missed orders
          </summary>
          <p>
            Start from the proportional plan. Edit units by channel and compare
            below. Changing a scenario resets your split. The penalty only
            changes the comparison, leaving the original plans fixed.
          </p>
          <div className="custom">
            {stats.map((s, i) => (
              <label key={s.name}>
                {s.name}
                <input
                  type="number"
                  min={0}
                  max={p.stock}
                  value={amounts[i]}
                  onFocus={(e) => e.target.select()}
                  onChange={(e) =>
                    edit({
                      scenario: p,
                      amounts: amounts.map((n, j) =>
                        i === j
                          ? Math.min(
                              1e6,
                              Math.max(0, Math.round(+e.target.value)),
                            )
                          : n,
                      ),
                    })
                  }
                />
              </label>
            ))}
          </div>
          <div className="row custom">
            <label>
              Penalty per unserved unit
              <input
                type="number"
                min={0}
                max={1000000}
                value={penalty}
                onFocus={(e) => e.target.select()}
                onChange={(e) =>
                  penalize(Math.min(1e6, Math.max(0, +e.target.value)))
                }
              />
            </label>
            <button
              className="inline"
              onClick={() => {
                edit(null);
                penalize(0);
              }}
            >
              Clear edits
            </button>
          </div>
          <p className={valid ? "insight" : "warning"}>
            {valid
              ? fmt(custom.remaining) +
                " units unassigned. Difference from optimised after penalties is " +
                money(adjusted(custom) - adjusted(best))
              : fmt(-custom.remaining) +
                " units over budget. Reduce allocations to see your score."}
          </p>
        </details>
        <h2>Compare strategies</h2>
        <p>
          Each plan faces the same 400 simulated demand paths. P10 is the tenth
          percentile of contribution across those paths.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Strategy",
                  "Contribution",
                  "P10",
                  "Fill rate",
                  "Units served",
                  "Minimums met",
                  "After penalty",
                ].map((n) => (
                  <th key={n}>{n}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {comparison.map((b) => (
                <tr key={b.name}>
                  <td>{b.name}</td>
                  <td>{money(b.value)}</td>
                  <td>{money(b.p10)}</td>
                  <td>{pct(b.fill)}</td>
                  <td>{fmt(b.sold)}</td>
                  <td>{b.met ? "Yes" : "No"}</td>
                  <td>{money(adjusted(b))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details>
          <summary>How the allocation works</summary>
          <p>
            Stock is assigned once until the next receipt. The browser estimates
            each channel’s daily units from up to 28 days and its contribution
            per unit from up to 84 days. Ad spend stays fixed. Missing day and
            SKU combinations count as zero. A shortage occurs when total
            simulated demand exceeds stock.
          </p>
          <p>
            We resample seven-day blocks together across channels, scale them to
            the demand target and use 400 draws to plan. The optimiser reserves
            channel minimums, then ranks extra units by contribution times their
            chance of selling. It can hold stock if expected value is zero or
            negative. Equal and proportional benchmarks ignore minimums.
            Independent draws score all three. Dispatches can understate demand
            during past stockouts.
          </p>
        </details>
      </section>
    </>
  );
}
