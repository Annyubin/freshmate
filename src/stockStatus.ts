import type { Item } from "./SpecDashboard";

type Plan = NonNullable<Item["simulation"]>;
export type StockTone = { badge: "red" | "orange" | "green" | "gray"; label: string; note: string };

const number = (value: number) => new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 1 }).format(value);

// Compare the rounded-up stock itself with the average, so ceil() rounding that lifts stock back above average is not flagged.
export function stockTone(plan?: Item["simulation"]): StockTone {
  if (!plan) return { badge: "gray", label: "—", note: "" };
  const average = (plan as Plan).blockMean ?? plan.expectedDemand;
  if (plan.initialStock < average - 0.05) return { badge: "red", label: "재고 빠듯 · 품절 위험", note: `평균 판매(${number(average)}개)보다 ${number(average - plan.initialStock)}개 적게 준비해 판매가 많은 날엔 모자랄 수 있어요.` };
  if (plan.safetyStock > 0.05) return { badge: "orange", label: "재고 넉넉 · 폐기 주의", note: `평균 판매보다 ${number(plan.safetyStock)}개 많이 준비해 남으면 할인으로 소진하는 게 좋아요.` };
  return { badge: "green", label: "재고 적정", note: "평균 판매만큼 준비했어요." };
}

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
