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

export const isShort = (item: Item) => stockTone(item.simulation).badge === "red";
