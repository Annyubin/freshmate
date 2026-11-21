import { useState } from "react";
import type { Item } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";

const number = (value?: number, digits = 0) => value === undefined || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

export default function OrderPlanner({ item, onProduct }: { item?: Item; onProduct: () => void }) {
  const [onHand, setOnHand] = useState("");
  const [incoming, setIncoming] = useState("");
  const plan = item?.simulation;
  if (!plan) return <section className="spec-card spec-side-detail spec-order-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2><p>예상 판매량은 있지만 유통기한을 연결하지 못해 준비 재고와 발주량을 계산하지 않았습니다.</p><button className="spec-outline" onClick={onProduct}>상품 상세 보기</button></section>;
  const current = onHand.trim() === "" ? null : Math.max(0, Math.floor(Number(onHand) || 0));
  const inbound = Math.max(0, Math.floor(Number(incoming) || 0));
  const orderQty = plan && current !== null ? Math.max(0, plan.initialStock - current - inbound) : null;
  const nextBalance = plan?.baseInventoryPath?.[1];
  const nextPercent = plan && nextBalance !== undefined ? Math.max(0, Math.min(100, 100 * nextBalance / plan.initialStock)) : 0;
  const reason = item && item.qBase > item.actualMean ? "판매 증가 예상" : "95% 안전재고 준비";
  const candidates = plan ? [
    { name: "예측 수요", qty: Math.max(1, Math.ceil(plan.expectedDemand)) },
    { name: "95% 재고 계획", qty: plan.initialStock },
    { name: "여유 재고", qty: Math.ceil(plan.initialStock + plan.safetyStock / 2) },
  ].map((candidate) => {
    const sold = Math.min(candidate.qty, plan.expectedDemand);
    const waste = Math.max(0, candidate.qty - sold);
    const profit = sold - plan.costRate * candidate.qty - 0.05 * waste;
    return { ...candidate, profit, waste };
  }).sort((a, b) => b.profit - a.profit) : [];

  return <section className="spec-card spec-side-detail spec-order-detail">
    <small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>
    <h3>발주 상태 <span className="spec-badge spec-badge--orange">예측 재고 {number(nextPercent)}%</span></h3>
    <div className="spec-gauge"><span style={{ width: `${nextPercent}%` }} /></div>
    <div className="spec-gauge-labels"><span>내일 예상 잔량 {number(nextBalance, 1)}개</span><span>95% 초기재고 {number(plan?.initialStock)}개</span></div>
    <hr /><h3>왜 발주해야 하나요?</h3><span className="spec-badge spec-badge--blue">{reason}</span>
    <p>유통기한 {number(plan?.shelfLifeDays)}일 동안 예상 수요 {number(plan?.expectedDemand, 1)}개에 95% 안전재고 {number(plan?.safetyStock, 1)}개를 더했습니다.</p>
    <hr /><h3>재고안 Top 3</h3><div className="spec-order-options">{candidates.map((candidate, index) => <div key={candidate.name} className={candidate.name === "95% 재고 계획" ? "selected" : ""}><b>{index + 1}</b><span><strong>{number(candidate.qty)}개 준비</strong><small>{candidate.name} · 예상 잔량 {number(candidate.waste, 1)}개</small></span><span><small>예상 이익</small><strong>{number(candidate.profit, 2)}</strong></span></div>)}</div>
    <p className="spec-fineprint">재고안 이익은 정가 1, 원가율 60%, 폐기비 5%의 단순 기대값입니다.</p>
    <hr /><h3>실제 발주량 계산</h3><div className="spec-order-inputs"><label>현재 보유 재고<input type="number" min="0" step="1" inputMode="numeric" value={onHand} onChange={(event) => setOnHand(event.target.value)} placeholder="개수 입력" /></label><label>입고 예정량<input type="number" min="0" step="1" inputMode="numeric" value={incoming} onChange={(event) => setIncoming(event.target.value)} placeholder="없으면 0" /></label></div>
    <div className="spec-order-result"><small>발주량 = 초기재고 계획 − 보유 재고 − 입고 예정</small><strong>{orderQty === null ? "보유 재고 입력 필요" : `${number(orderQty)}개`}</strong></div>
    <button className="spec-outline" onClick={onProduct}>상품 상세 보기</button>
  </section>;
}
