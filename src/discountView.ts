// How discount results are shown. The recommended rate does not depend on the
// purchase cost (it is already spent and equal for every option), so screens
// compare each rate against keeping the full price instead of showing a profit
// that relies on an assumed cost rate.
type Result = { value_by_discount?: Record<string, number> | null; price?: number; cost_rate_assumption?: number; current_inventory?: number };

export function discountRows(result?: Result | null) {
  const entries = Object.entries(result?.value_by_discount || {}).sort((a, b) => Number(a[0].replace("%", "")) - Number(b[0].replace("%", "")));
  const base = result?.value_by_discount?.["0%"];
  const cost = (result?.price ?? 0) * (result?.cost_rate_assumption ?? 0) * (result?.current_inventory ?? 0);
  // Remaining-period sales minus disposal cost at full price (cost added back).
  const fullPrice = base == null ? null : base + cost;
  return entries.map(([rate, value]) => {
    const diff = base == null ? null : value - base;
    const percent = diff != null && fullPrice != null && fullPrice > 0 ? 100 * diff / fullPrice : null;
    return { rate, percent: Number(rate.replace("%", "")), diff, diffPercent: percent };
  });
}

export function cleanDiscountMessage(message?: string | null) {
  return (message || "").replace(/\s*원가율 \d+%는 가정입니다\./g, "").trim();
}

export const DISCOUNT_BASIS = "정가 유지(0%)와 비교한 남은 기간의 모의 매출(폐기비용 차감) 차이입니다. 매입 원가는 어떤 할인율을 골라도 같아서 추천 결과에 영향을 주지 않으므로 빼고 비교했습니다.";
