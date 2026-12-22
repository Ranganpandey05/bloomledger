import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync as read } from "node:fs";
import { readData, inventory, simulate, total, sum } from "./model";

const daily = read("data/daily.csv", "utf8"),
  catalog = read("data/catalog.csv", "utf8");
const d = readData(daily, catalog),
  base = { stock: 500, sku: "6", delay: 7, surge: 1.25, floor: 0.3 };
test("demo reconciles to warehouse", () => {
  assert.equal(total(d.rows).profit, 4945518);
  assert.equal(inventory(d).filter((i) => i.risk === "Urgent").length, 4);
  assert.equal(inventory(d).find((i) => i.sku === "6")?.reorder, 585);
});
test("reproducible, stock limits and quota compliance", () => {
  const a = simulate(d, base);
  const { score, ...first } = a;
  const { score: score2, ...second } = simulate(d, base);
  assert.deepEqual(first, second);
  assert.deepEqual(
    score("example", a.policies[0].a),
    score2("example", a.policies[0].a),
  );
  for (const stock of [0, 5, 100, 500, 10000]) {
    for (const floor of [0, 0.2, 0.9, 1]) {
      const b = simulate(d, { ...base, stock, floor });
      for (const p of b.policies) {
        assert.ok(p.a.every((x) => x >= 0 && Number.isInteger(x)));
        assert.ok(sum(p.a, (x) => x) <= stock);
        assert.ok(Number.isFinite(p.value));
      }
      assert.equal(b.feasible, b.policies[0].met);
    }
  }
});
test("manual allocation scores comparable policies and flags overbooking", () => {
  const result = simulate(d, base);
  for (const p of result.policies)
    assert.deepEqual(result.score(p.name, p.a), p);
  assert.equal(
    result.score(
      "over",
      result.stats.map(() => 501),
    ).remaining < 0,
    true,
  );
  assert.equal(
    result.score(
      "none",
      result.stats.map(() => 0),
    ).value,
    0,
  );
});
const h = "date,sku,channel,units,revenue,cost,ad_spend\n";
const c = 'sku,product,category,stock,lead_days\nA,"Coffee, 250g",Food,5,1';
const r = "2026-02-28,A,Web,10,100,70,2";
test("new data, quoted names, negative margin and zero demand", () => {
  const custom = readData(h + r + "\n2026-02-28,A,Shop,10,40,50,0", c);
  assert.equal(custom.items[0].product, "Coffee, 250g");
  const b = simulate(custom, {
    ...base,
    sku: "A",
    stock: 5,
    floor: 0,
    delay: 0,
    surge: 1,
  });
  assert.equal(b.policies[0].value, 15);
  const no = simulate(readData(h + r.replace(",10,", ",0,"), c), {
    ...base,
    sku: "A",
  });
  assert.equal(no.policies[0].fill, null);
  assert.equal(no.policies[0].remaining, 500);
});
test("reject duplicated, unknown and malformed inputs", () => {
  for (const rows of [
    r + "\n" + r,
    r.replace("02-28", "02-30"),
    r.replace(",A,", ",X,"),
    r.replace("100", "-3"),
    r + ",4",
    r.replace("10,", "1.1,"),
  ])
    assert.throws(() => readData(h + rows, c));
  assert.throws(() => readData(h + r, c.replace(",5,1", ",5,0")));
});
