import { useState } from "react";
import type { Item } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";
import { useDataset } from "./datasetMode";

const number = (value?: number, digits = 0) => value === undefined || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

export default function OrderPlanner({ item, onProduct }: { item?: Item; onProduct: () => void }) {
  const { mode } = useDataset();
  const [onHand, setOnHand] = useState("");
  const [incoming, setIncoming] = useState("");
  const plan = item?.simulation;
  if (!plan) return <section className="spec-card spec-side-detail spec-order-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2><p>{item && item.daily.length < 7 ? "이 날짜 이전의 판매 기록이 7일 미만이라 준비 재고와 발주량을 계산하지 않았습니다." : item?.shelfLives?.length && (item.qByH?.length || 0) < item.shelfLives[0] ? "남은 예측 기간이 유통기한보다 짧아 준비 재고와 발주량을 계산하지 않았습니다." : "예상 판매량은 있지만 유통기한을 연결하지 못해 준비 재고와 발주량을 계산하지 않았습니다."}</p><button className="spec-outline" onClick={onProduct}>상품 상세 보기</button></section>;
  const current = onHand.trim() === "" ? null : Math.max(0, Math.floor(Number(onHand) || 0));
  const inbound = Math.max(0, Math.floor(Number(incoming) || 0));
  const orderQty = plan && current !== null ? Math.max(0, plan.initialStock - current - inbound) : null;
  const nextBalance = plan?.baseInventoryPath?.[1];
  const nextPercent = plan && nextBalance !== undefined ? Math.max(0, Math.min(100, 100 * nextBalance / plan.initialStock)) : 0;
  const reason = item && item.qBase > item.actualMean ? "평소보다 판매 증가 예상" : "판매가 예상보다 많을 때 대비";
  const candidates = plan ? [
    { name: "예측 수요", qty: Math.max(1, Math.ceil(plan.expectedDemand)) },
    { name: "판매 증가 대비 준비량", qty: plan.initialStock },
    { name: "여유 재고", qty: Math.ceil(plan.initialStock + plan.safetyStock / 2) },
  ].map((candidate) => {
    const sold = Math.min(candidate.qty, plan.expectedDemand);
    const waste = Math.max(0, candidate.qty - sold);
    const profit = sold - plan.costRate * candidate.qty - 0.05 * waste;
    return { ...candidate, profit, waste };
  }).sort((a, b) => mode === "user" ? a.qty - b.qty : b.profit - a.profit) : [];

  return <section className="spec-card spec-side-detail spec-order-detail">
    <small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>
    <h3>준비 재고 흐름 <span className="spec-badge spec-badge--orange">계획상 남는 재고 {number(nextPercent)}%</span></h3>
    <div className="spec-gauge"><span style={{ width: `${nextPercent}%` }} /></div>
    <div className="spec-gauge-labels"><span>내일 예상 잔량 {number(nextBalance, 1)}개</span><span>처음 준비할 재고 {number(plan?.initialStock)}개</span></div><p className="spec-fineprint">현재 매장 재고가 아닌, 계산상 처음 준비한 뒤 내일 남는 수량입니다.</p>
    <hr /><h3>왜 발주해야 하나요?</h3><span className="spec-badge spec-badge--blue">{reason}</span>
    <p>유통기한 {number(plan?.shelfLifeDays)}일 동안 예상 판매 {number(plan?.expectedDemand, 1)}개에 판매가 예상보다 많을 때를 대비한 여유분 {number(plan?.safetyStock, 1)}개를 더한 시작 재고입니다. 모델의 약 95% 수요 대응 기준이며 실제 판매를 보장하지는 않습니다.</p>
    <hr /><h3>준비량 비교</h3><div className="spec-order-options">{candidates.map((candidate, index) => <div key={candidate.name} className={candidate.name === "판매 증가 대비 준비량" ? "selected" : ""}><b>{index + 1}</b><span><strong>{number(candidate.qty)}개 준비</strong><small>{candidate.name} · 예상 잔량 {number(candidate.waste, 1)}개</small></span>{mode !== "user" && <span><small>모의 이익</small><strong>{number(candidate.profit, 2)}</strong></span>}</div>)}</div>
    <p className="spec-fineprint">{mode === "user" ? "상품별 원가 정보가 없어 이익 대신 준비량별 예상 잔량(폐기 위험)만 비교합니다. 원가가 높을수록 적게, 품절 손해가 클수록 넉넉하게 준비하는 편이 유리합니다." : "재고안 이익은 정가 1, 원가율 60%, 폐기비 5%의 단순 기대값입니다."}</p>
    <hr /><h3>실제 발주량 계산</h3><div className="spec-order-inputs"><label>현재 보유 재고<input type="number" min="0" step="1" inputMode="numeric" value={onHand} onChange={(event) => setOnHand(event.target.value)} placeholder="개수 입력" /></label><label>입고 예정량<input type="number" min="0" step="1" inputMode="numeric" value={incoming} onChange={(event) => setIncoming(event.target.value)} placeholder="없으면 0" /></label></div>
    <div className="spec-order-result"><small>추가 발주량 = 준비 목표 − 보유 재고 − 입고 예정</small><strong>{orderQty === null ? "보유 재고를 입력하면 부족분을 계산합니다" : orderQty > 0 ? `추가 발주 ${number(orderQty)}개 필요` : "추가 발주 필요 없음"}</strong></div>
    <button className="spec-outline" onClick={onProduct}>상품 상세 보기</button>
  </section>;
}
