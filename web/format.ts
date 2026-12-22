export const fmt = (v: number) => Math.round(v).toLocaleString("en-IN");
export const pct = (v: number | null) =>
  v === null ? "—" : (v * 100).toFixed(1) + "%";
export const money = (v: number) =>
  new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", {
    currency,
    style: "currency",
    maximumFractionDigits: 0,
  }).format(Math.round(v) || 0);
export const nice = (day: string) =>
  new Date(day + "T12:00:00").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
export let currency = "INR";
export function setMoney(s: string) {
  currency = s;
}
