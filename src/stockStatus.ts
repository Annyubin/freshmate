import type { Item } from "./SpecDashboard";

export const isShort = (item: Item) => Boolean(orderStatus(item)?.short);

// ---- Order status (발주 상태): stock today vs. recommended level for the cover period ----
// Assumptions: order daily, delivered next day (lead time 1 day, review period 0); safety stock at a 95% service level.
export const LEAD_DAYS = 1;
export const REVIEW_DAYS = 0;
export const Z95 = 1.645;
const HORIZON_CORR = 0.08;   // teammate safety_stock.py: error correlation between horizons
/** Cover days per applied shelf life: each order brings enough for this many days of sales. */
export const coverDays = (life: number) => life <= 3 ? 1 : life <= 7 ? 2 : life <= 14 ? 4 : 5;
export const dailySigma = (item: Item) => Number.isFinite(item.sigma) && item.sigma > 0 ? item.sigma : Math.sqrt(Math.max(item.qBase, 0));
/** Safety stock, teammate rule (model/safety_stock.py): protection period P = lead time + review period,
 *  d_h = max(q95_h − forecast_h, 0), SS = ceil(√(Σd² + 2ρ·Σ_{i<j} d_i·d_j)), ρ = 0.08.
 *  Falls back to 1.645 × daily σ × √P when the forecast quantiles are missing. */
export function safetyStockOf(item: Item) {
  const period = LEAD_DAYS + REVIEW_DAYS;
  const q95 = item.quantiles?.q95, forecast = item.qByH;
  if (q95 && forecast && q95.length >= period && forecast.length >= period) {
    const gaps = Array.from({ length: period }, (_, i) => Math.max(q95[i] - forecast[i], 0));
    const s1 = gaps.reduce((sum, value) => sum + value, 0), s2 = gaps.reduce((sum, value) => sum + value * value, 0);
    return Math.ceil(Math.sqrt(Math.max(s2 + HORIZON_CORR * (s1 * s1 - s2), 0)) - 1e-9);
  }
  return Math.ceil(Z95 * dailySigma(item) * Math.sqrt(period));
}
export const safetyStockSource = (item: Item) => item.quantiles?.q95?.length ? "q95" : "sigma";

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
