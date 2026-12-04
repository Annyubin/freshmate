// How discount results are shown. The recommended rate does not depend on the
// purchase cost (it is already spent and equal for every option), so screens
// compare each rate against keeping the full price instead of showing a profit
// that relies on an assumed cost rate.
type Result = { value_by_discount?: Record<string, number> | null; sales_by_discount?: Record<string, number> | null; waste_by_discount?: Record<string, number> | null; price?: number; cost_rate_assumption?: number; current_inventory?: number };

export function discountRows(result?: Result | null) {
  const entries = Object.entries(result?.value_by_discount || {}).sort((a, b) => Number(a[0].replace("%", "")) - Number(b[0].replace("%", "")));
  const base = result?.value_by_discount?.["0%"];
  const cost = (result?.price ?? 0) * (result?.cost_rate_assumption ?? 0) * (result?.current_inventory ?? 0);
  // Remaining-period sales minus disposal cost at full price (cost added back).
  const fullPrice = base == null ? null : base + cost;
  return entries.map(([rate, value]) => {
    const diff = base == null ? null : value - base;
    const percent = diff != null && fullPrice != null && fullPrice > 0 ? 100 * diff / fullPrice : null;
    // Expected units sold / left to dispose over the remaining shelf life (same SDP recursion as the value).
    const sales = result?.sales_by_discount?.[rate] ?? null;
    const waste = result?.waste_by_discount?.[rate] ?? null;
    return { rate, percent: Number(rate.replace("%", "")), diff, diffPercent: percent, sales, waste };
  });
}

export function cleanDiscountMessage(message?: string | null) {
  return (message || "").replace(/\s*원가율 \d+%는 가정입니다\./g, "").replace(/모의\s*/g, "").trim();
}


// Where the discount response (β) came from — teammate's final rules plus older labels.
const BETA_SOURCES: Record<string, string> = {
  sub_direct: "이 상품의 과거 할인 기록",
  commodity_fallback: "같은 분류 상품의 과거 할인 기록",
  commodity_prior_fallback: "같은 분류의 사전 검증값(최근 추정이 0 이하라 대체)",
  global_prior_fallback: "기본값(분류 정보 부족)",
  dunnhumby_sub: "외국 공개 판매 데이터 속 같은 상품의 할인 기록",
  empirical_bayes: "이 상품과 비슷한 상품의 과거 할인 기록",
  commodity: "같은 분류 상품의 과거 할인 기록",
  unavailable: "할인 기록 부족",
};
export const betaSourceLabel = (source?: string | null) => BETA_SOURCES[source || ""] || "할인 기록 부족";
