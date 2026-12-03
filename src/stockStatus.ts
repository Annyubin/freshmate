import type { Item } from "./SpecDashboard";

export const isShort = (item: Item) => Boolean(orderStatus(item)?.short);

// ---- Order status (발주 상태): stock today vs. recommended level for the cover period ----
// Assumptions: order daily, delivered next day (lead time 1 day); safety stock at a 95% service level.
export const LEAD_DAYS = 1;
export const Z95 = 1.645;
/** Cover days per applied shelf life: each order brings enough for this many days of sales. */
export const coverDays = (life: number) => life <= 3 ? 1 : life <= 7 ? 2 : life <= 14 ? 4 : 5;
export const dailySigma = (item: Item) => Number.isFinite(item.sigma) && item.sigma > 0 ? item.sigma : Math.sqrt(Math.max(item.qBase, 0));
export const safetyStockOf = (item: Item) => Math.ceil(Z95 * dailySigma(item) * Math.sqrt(LEAD_DAYS));

const normalTail = (z: number) => {   // P(Z > z), Abramowitz–Stegun erf approximation
  const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
  const erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-(z * z) / 2);
  const cdf = 0.5 * (1 + Math.sign(z) * erf);
  return 1 - cdf;
};

export function orderStatus(item?: Item) {
  const plan = item?.simulation;
  if (!item || !plan) return null;
  const cover = coverDays(plan.shelfLifeDays);
  const demand = item.qByH?.length ? item.qByH : Array(7).fill(item.qBase);
  const coverDemand = Array.from({ length: cover }, (_, i) => demand[Math.min(i, demand.length - 1)]).reduce((sum, value) => sum + value, 0);
  const safety = safetyStockOf(item);
  const target = Math.ceil(coverDemand + safety);
  const stock = plan.initialStock;   // demo: today's arrival is treated as current stock
  const sd = dailySigma(item) * Math.sqrt(cover);
  const risk = sd > 0 ? 100 * normalTail((stock - coverDemand) / sd) : stock < coverDemand ? 100 : 0;
  return { stock, safety, cover, coverDemand, target, risk, short: stock < target, shortage: Math.max(0, target - stock) };
}
