import type { Item } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";
import { useDataset } from "./datasetMode";

const number = (value?: number, digits = 0) => value === undefined || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

export default function OrderPlanner({ item, onProduct }: { item?: Item; onProduct: () => void }) {
  const { mode } = useDataset();
  const plan = item?.simulation;
  if (!plan) return <section className="spec-card spec-side-detail spec-order-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2><p>{item && item.daily.length < 7 ? "이 날짜 이전의 판매 기록이 7일 미만이라 준비 재고를 계산하지 않았습니다." : item?.shelfLives?.length && (item.qByH?.length || 0) < item.shelfLives[0] ? "남은 예측 기간이 유통기한보다 짧아 준비 재고를 계산하지 않았습니다." : "예상 판매량은 있지만 유통기한을 연결하지 못해 준비 재고를 계산하지 않았습니다."}</p><button className="spec-outline" onClick={onProduct}>상품 상세 보기</button></section>;
  const nextBalance = plan?.baseInventoryPath?.[1];
  const nextPercent = plan && nextBalance !== undefined ? Math.max(0, Math.min(100, 100 * nextBalance / plan.initialStock)) : 0;
  const reason = item && item.qBase > item.actualMean ? "평소보다 판매 증가 예상" : "판매가 예상보다 많을 때 대비";
  // Team rule (초기재고/): S = W-day sales mean + k·σ. Neighbours: no safety (k=0) and a bit more (k+0.5).
  const team = plan?.windowDays != null && plan.blockMean != null && plan.blockStd != null && plan.safetyK != null;
  const candidates = plan ? (team ? [
    { name: "평균 판매량만 (k=0)", qty: Math.max(1, Math.ceil(plan.blockMean!)) },
    { name: "초기재고", qty: plan.initialStock },
    { name: "더 넉넉하게 (k+0.5)", qty: Math.max(1, Math.ceil(plan.blockMean! + (plan.safetyK! + 0.5) * plan.blockStd!)) },
  ] : [
    { name: "예측 수요", qty: Math.max(1, Math.ceil(plan.expectedDemand)) },
    { name: "초기재고", qty: plan.initialStock },
    { name: "여유 재고", qty: Math.ceil(plan.initialStock + plan.safetyStock / 2) },
  ]).map((candidate) => {
    const sold = Math.min(candidate.qty, plan.expectedDemand);
    const waste = Math.max(0, candidate.qty - sold);
    const profit = sold - plan.costRate * candidate.qty - 0.05 * waste;
    return { ...candidate, profit, waste };
  }).sort((a, b) => mode === "user" ? a.qty - b.qty : b.profit - a.profit) : [];

  return <section className="spec-card spec-side-detail spec-order-detail">
    <small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>
    <h3>준비 재고 흐름 <span className="spec-badge spec-badge--orange">계획상 남는 재고 {number(nextPercent)}%</span></h3>
    <div className="spec-gauge"><span style={{ width: `${nextPercent}%` }} /></div>
    <div className="spec-gauge-labels"><span>내일 예상 잔량 {number(nextBalance, 1)}개</span><span>초기재고 {number(plan?.initialStock)}개</span></div><p className="spec-fineprint">현재 매장 재고가 아닌, 초기재고가 막 입고됐다고 보고 계산한 내일 남는 수량입니다.</p>
    <hr /><h3>초기재고는 어떻게 정했나요?</h3><span className="spec-badge spec-badge--blue">{reason}</span>
    {team ? <><p>과거 판매를 {number(plan.windowDays)}일씩 묶은 판매량의 평균 {number(plan.blockMean, 1)}개에 안전재고 {number(plan.safetyStock, 1)}개(k {number(plan.safetyK, 1)} × 표준편차 {number(plan.blockStd, 1)}개)를 더해 올림한 값입니다.</p><p className="spec-fineprint">묶는 기간은 유통기한({number(plan.shelfLifeDays)}일)과 7일 중 짧은 쪽입니다. k는 과거 기록에서 품절·폐기 손실(마진 40%·원가 60% 가정)이 가장 작도록 고른 값이라, 판매 변동이 작은 상품은 음수가 될 수 있습니다. 시뮬레이션에서는 이 수량이 막 입고됐다고 보고 할인을 계산합니다.</p></> : <p>유통기한 {number(plan?.shelfLifeDays)}일 동안 예상 판매 {number(plan?.expectedDemand, 1)}개에 여유분 {number(plan?.safetyStock, 1)}개를 더한 시작 재고입니다.</p>}
    <hr /><h3>준비량 비교</h3><div className="spec-order-options">{candidates.map((candidate, index) => <div key={candidate.name} className={candidate.name === "초기재고" ? "selected" : ""}><b>{index + 1}</b><span><strong>{number(candidate.qty)}개 준비</strong><small>{candidate.name} · 예상 잔량 {number(candidate.waste, 1)}개</small></span>{mode !== "user" && <span><small>이익</small><strong>{number(candidate.profit, 2)}</strong></span>}</div>)}</div>
    <p className="spec-fineprint">{mode === "user" ? "상품별 원가 정보가 없어 이익 대신 준비량별 예상 잔량(폐기 위험)만 비교합니다. 원가가 높을수록 적게, 품절 손해가 클수록 넉넉하게 준비하는 편이 유리합니다." : "재고안 이익은 정가 1, 원가율 60%, 폐기비 5%의 단순 기대값입니다."}</p>
    <button className="spec-outline" onClick={onProduct}>상품 상세 보기</button>
  </section>;
}
