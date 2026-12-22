import Papa from "papaparse";
export type Row = {
  date: string;
  sku: string;
  channel: string;
  units: number;
  revenue: number;
  cost: number;
  ad_spend: number;
};
export type Item = {
  sku: string;
  product: string;
  category: string;
  stock: number;
  lead_days: number;
};
export type Dataset = {
  rows: Row[];
  items: Item[];
  start: string;
  end: string;
  days: number;
  channels: string[];
};
export const DAY = 86400000;
export const sum = <T>(a: T[], fn: (v: T) => number) =>
  a.reduce((s, v) => s + fn(v), 0);
export const cm = (r: Row) => r.revenue - r.cost - r.ad_spend;
export const dateBack = (end: string, n: number) =>
  new Date(Date.parse(end) - n * DAY).toISOString().slice(0, 10);
export const total = (rows: Row[]) => ({
  units: sum(rows, (r) => r.units),
  sales: sum(rows, (r) => r.revenue),
  profit: sum(rows, cm),
  ads: sum(rows, (r) => r.ad_spend),
});
export function group<T>(rows: T[], key: (v: T) => string) {
  const g = new Map<string, T[]>();
  for (const r of rows) {
    const k = key(r);
    if (!g.has(k)) g.set(k, []);
    g.get(k)!.push(r);
  }
  return [...g];
}
const schemas = {
  daily: "date,sku,channel,units,revenue,cost,ad_spend",
  catalog: "sku,product,category,stock,lead_days",
};
function parse(csv: string, type: keyof typeof schemas) {
  const p = Papa.parse<string[]>(csv.replace(/^\uFEFF/, ""), {
    skipEmptyLines: "greedy",
    delimiter: ",",
  });
  if (
    p.errors.length ||
    p.data.length < 2 ||
    p.data[0].join(",") !== schemas[type]
  )
    throw Error(type + " must use these columns in order — " + schemas[type]);
  if (p.data.length > 150001) throw Error("Use at most 150,000 sales rows.");
  return p.data.slice(1).map((a, i) => {
    if (
      a.length !== p.data[0].length ||
      a.some(
        (c) => !c.trim() || c.trim().length > 100 || /[\u0000-\u001f]/.test(c),
      )
    )
      throw Error(
        type + " row " + (i + 2) + " has empty, extra or invalid fields.",
      );
    return a.map((c) => c.trim());
  });
}
function number(s: string, i: number, k: string, limit = 1e10, whole = false) {
  const n = Number(s);
  if (
    !/^\d+(\.\d{1,2})?$/.test(s) ||
    n > limit ||
    (whole && !Number.isInteger(n)) ||
    (k === "lead_days" && n < 1)
  )
    throw Error(
      "Check " +
        k +
        " at row " +
        (i + 2) +
        ". Use " +
        (whole ? "whole numbers" : "nonnegative amounts") +
        " up to " +
        limit +
        ".",
    );
  return n;
}
export function readData(daily: string, catalog: string): Dataset {
  const seen = new Set<string>(),
    keys = new Set<string>(),
    used = new Set<string>(),
    chs = new Set<string>();
  const items = parse(catalog, "catalog").map(
    ([sku, product, category, s, l], i) => {
      if (seen.has(sku)) throw Error("Duplicate SKU in catalog row " + (i + 2));
      seen.add(sku);
      return {
        sku,
        product,
        category,
        stock: number(s, i, "stock", 1e6, true),
        lead_days: number(l, i, "lead_days", 90, true),
      };
    },
  );
  const rows = parse(daily, "daily")
    .map(([date, sku, channel, u, r, c, a], i) => {
      if (
        !/^20\d\d-\d\d-\d\d$/.test(date) ||
        !Number.isFinite(Date.parse(date)) ||
        dateBack(date, 0) !== date
      )
        throw Error("Use a valid YYYY-MM-DD date in sales row " + (i + 2));
      if (!seen.has(sku)) throw Error("Unknown SKU on sales row " + (i + 2));
      const key = JSON.stringify([date, sku, channel]);
      if (keys.has(key))
        throw Error("Duplicate date, SKU and channel on sales row " + (i + 2));
      used.add(sku);
      keys.add(key);
      chs.add(channel);
      return {
        date,
        sku,
        channel,
        units: number(u, i, "units", 1e6, true),
        revenue: number(r, i, "revenue"),
        cost: number(c, i, "cost"),
        ad_spend: number(a, i, "ad_spend"),
      };
    })
    .sort((a, b) => a.date.localeCompare(b.date));
  const start = rows[0].date,
    end = rows.at(-1)!.date,
    days = 1 + (Date.parse(end) - Date.parse(start)) / DAY;
  if (seen.size > 250 || chs.size > 30 || days > 1826)
    throw Error("Use at most 250 products, 30 channels and 1,826 days.");
  if (used.size !== seen.size)
    throw Error(
      "Every catalog SKU needs a sales row, even if it has zero units.",
    );
  return { rows, items, channels: [...chs].sort(), start, end, days };
}
export function inventory(d: Dataset) {
  const from = dateBack(d.end, 27),
    recent = d.rows.filter((r) => r.date >= from);
  const by = new Map(group(recent, (r) => r.sku));
  return d.items
    .map((item) => {
      const t = total(by.get(item.sku) || []),
        rate = t.units / Math.min(28, d.days);
      const cover = rate ? item.stock / rate : Infinity;
      const risk = !rate
        ? "Inactive"
        : cover < item.lead_days
          ? "Urgent"
          : cover < item.lead_days + 7
            ? "Watch"
            : "OK";
      const reorder =
        cover < item.lead_days + 7
          ? Math.max(
              0,
              Math.ceil((item.lead_days + 14) * rate - item.stock - 1e-9),
            )
          : 0;
      return {
        ...item,
        ...t,
        rate,
        cover,
        risk,
        reorder,
        gap: cover - item.lead_days,
      };
    })
    .sort((a, b) => a.gap - b.gap);
}
export type Settings = {
  sku: string;
  stock: number;
  surge: number;
  delay: number;
  floor: number;
};
function split(n: number, w: number[]) {
  const weight = sum(w, (x) => x);
  if (!weight) return w.map(() => 0);
  const exact = w.map((x) => (n * x) / weight),
    a = exact.map(Math.floor);
  const ids = a
    .map((_, i) => i)
    .sort((i, j) => exact[j] - a[j] - (exact[i] - a[i]));
  const left = n - sum(a, (x) => x);
  for (const i of ids.slice(0, left)) a[i]++;
  return a;
}
export function simulate(d: Dataset, p: Settings) {
  const item = d.items.find((i) => i.sku === p.sku)!;
  const h = item.lead_days + p.delay;
  const days = Math.min(84, d.days),
    first = dateBack(d.end, days - 1);
  const selected = d.rows.filter((r) => r.sku === p.sku && r.date >= first);
  const channels = group(selected, (r) => r.channel).sort(([a], [b]) =>
    a.localeCompare(b),
  );
  const stats = channels.map(([name, rows]) => {
    const a = Array(days).fill(0) as number[];
    for (const r of rows)
      a[(Date.parse(r.date) - Date.parse(first)) / DAY] = r.units;
    const units = sum(a, (x) => x),
      margin = units ? sum(rows, (r) => r.revenue - r.cost) / units : 0;
    const demand =
      (sum(a.slice(-28), (x) => x) / Math.min(days, 28)) * p.surge * h;
    return {
      name,
      a,
      margin,
      demand,
      minimum: Math.ceil(demand * p.floor - 1e-9),
    };
  });
  const need = stats.map((s) => s.demand),
    mins = stats.map((s) => s.minimum),
    requested = sum(mins, (x) => x);
  const feasible = requested <= p.stock;
  const opt = feasible ? [...mins] : split(p.stock, mins);
  let seed = 104729;
  const rand = () => {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const draws = 400;
  // Sample matching seven-day blocks across all channels and re-centre on recent rates.
  function sample() {
    const sims = Array.from({ length: draws }, () => {
      const v = stats.map(() => 0);
      for (let day = 0; day < h; day += 7) {
        const s = Math.floor(rand() * days);
        for (let k = 0; k < Math.min(h - day, 7); k++)
          stats.forEach((c, i) => {
            v[i] += c.a[(s + k) % days];
          });
      }
      return v;
    });
    stats.forEach((s, i) => {
      const avg = sum(sims, (v) => v[i]) / draws;
      for (const v of sims)
        v[i] = Math.round(avg ? (v[i] * s.demand) / avg : s.demand);
    });
    return sims;
  }
  const planning = sample(),
    evaluation = sample();
  // A block's value is unit margin times the probability the next unit sells.
  const blocks: { i: number; qty: number; value: number }[] = [];
  stats.forEach((s, i) => {
    const demand = planning.map((v) => v[i]).sort((a, b) => a - b);
    let last = opt[i];
    demand.forEach((qty, j) => {
      if (qty > last && s.margin > 0) {
        blocks.push({
          i,
          qty: qty - last,
          value: (s.margin * (draws - j)) / draws,
        });
        last = qty;
      }
    });
  });
  let left = p.stock - sum(opt, (x) => x);
  for (const block of blocks.sort((a, b) => b.value - a.value)) {
    if (!left) break;
    const n = Math.min(left, block.qty);
    opt[block.i] += n;
    left -= n;
  }
  const proportional = split(p.stock, need);
  function score(name: string, a: number[]) {
    let sold = 0,
      requested = 0;
    const gains = evaluation.map((v) =>
      sum(stats, (s) => {
        const i = stats.indexOf(s),
          n = Math.min(a[i], v[i]);
        sold += n;
        requested += v[i];
        return n * s.margin;
      }),
    );
    return {
      name,
      a,
      gains,
      value: sum(gains, (x) => x) / draws,
      p10: [...gains].sort((a, b) => a - b)[Math.floor(draws * 0.1)],
      fill: requested ? sold / requested : null,
      sold: sold / draws,
      remaining: p.stock - sum(a, (x) => x),
      met: a.every((x, i) => x >= mins[i]),
    };
  }
  const policies = [
    score("Optimised", opt),
    score("Proportional", proportional),
    score(
      "Equal split",
      split(
        p.stock,
        need.map(() => 1),
      ),
    ),
  ];
  return {
    h,
    stats,
    score,
    avgDemand: sum(evaluation, (a) => sum(a, (x) => x)) / draws,
    feasible,
    requested,
    policies,
    need: sum(need, (x) => x),
    prob: evaluation.filter((a) => sum(a, (x) => x) > p.stock).length / draws,
    draws,
  };
}
export function download(name: string, rows: (string | number)[][]) {
  const blob = new Blob([Papa.unparse(rows, { escapeFormulae: true })], {
    type: "text/csv;charset=utf-8;",
  });
  const el = document.createElement("a");
  el.href = URL.createObjectURL(blob);
  el.download = name;
  el.click();
  setTimeout(() => URL.revokeObjectURL(el.href), 1000);
}
