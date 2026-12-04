import type { Item } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";
import { orderStatus } from "./stockStatus";
import { OrderStockChart } from "./StockCharts";
import { useDataset } from "./datasetMode";

const number = (value?: number, digits = 0) => value === undefined || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

export default function OrderPlanner({ item, onProduct }: { item?: Item; onProduct: () => void }) {
  const { mode } = useDataset();
  const plan = item?.simulation;
  if (!plan) return <section className="spec-card spec-side-detail spec-order-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2><p>{item && item.daily.length < 7 ? "이 날짜 이전의 판매 기록이 7일 미만이라 준비 재고를 계산하지 않았습니다." : item?.shelfLives?.length && (item.qByH?.length || 0) < item.shelfLives[0] ? "남은 예측 기간이 유통기한보다 짧아 준비 재고를 계산하지 않았습니다." : "예상 판매량은 있지만 유통기한을 연결하지 못해 준비 재고를 계산하지 않았습니다."}</p><button className="spec-outline" onClick={onProduct}>상품 상세 보기</button></section>;
  const status = orderStatus(item);
  const scale = status ? Math.max(status.stock, status.target) * 1.2 : 1;
  const reason = item && item.qBase > item.actualMean ? "평소보다 판매 증가 예상" : "판매가 예상보다 많을 때 대비";
  // Team rule (초기재고/): S = W-day sales mean + k·σ. Neighbours: no safety (k=0) and a bit more (k+0.5).
  const team = plan?.windowDays != null && plan.blockMean != null && plan.blockStd != null && plan.safetyK != null;
  const candidates = plan ? (team ? [
    { name: "평균만큼", qty: Math.max(1, Math.ceil(plan.blockMean!)) },
    { name: "현재 재고", qty: plan.initialStock },
    { name: "더 넉넉하게", qty: Math.max(1, Math.ceil(plan.blockMean! + (plan.safetyK! + 0.5) * plan.blockStd!)) },
  ] : [
    { name: "예측 수요", qty: Math.max(1, Math.ceil(plan.expectedDemand)) },
    { name: "현재 재고", qty: plan.initialStock },
    { name: "여유 재고", qty: Math.ceil(plan.initialStock + plan.safetyStock / 2) },
  ]).filter((candidate, index, list) => candidate.name === "현재 재고"   // drop options equal to another quantity
    || (candidate.qty !== plan.initialStock && list.findIndex((other) => other.qty === candidate.qty) === index))
    .map((candidate) => {
    const sold = Math.min(candidate.qty, plan.expectedDemand);
    const waste = Math.max(0, candidate.qty - sold);
    const profit = sold - plan.costRate * candidate.qty - 0.05 * waste;
    return { ...candidate, profit, waste };
  }).sort((a, b) => team || mode === "user" ? a.qty - b.qty : b.profit - a.profit) : [];

  return <section className="spec-card spec-side-detail spec-order-detail">
    <small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>
    {status && <><h3>발주 상태 <span className={`spec-badge spec-badge--${status.short ? "red" : "green"}`}>{status.short ? "품절 위험" : "재고 충분 · 품절 위험"} {number(status.risk, 0)}%</span></h3>
    <div className={`spec-gauge spec-gauge--marked spec-gauge--${status.short ? "red" : "green"}`}><span style={{ width: `${100 * status.stock / scale}%` }} /><i style={{ left: `${100 * status.target / scale}%` }} /></div>
    <div className="spec-gauge-labels"><span>현재 재고 {number(status.stock)}개</span><span>권장 재고 수준 {number(status.target)}개</span></div>
    <p className="spec-order-need">{status.short ? <>권장 재고 수준보다 <b>{number(status.shortage)}개</b> 부족해요. 커버 {status.cover}일 치 필요수량에 맞춰 <b>{number(status.shortage)}개</b>를 발주하세요.</> : <>커버 {status.cover}일 치 필요수량을 이미 갖고 있어 오늘은 추가 발주가 필요 없어요.</>}</p>
    <p className="spec-fineprint">권장 재고 수준 = 커버 {status.cover}일 치 예측 판매 {number(status.coverDemand, 1)}개 + 안전재고 {number(status.safety)}개(서비스 수준 95%). 품절 위험은 앞으로 {status.cover}일 판매가 현재 재고를 넘을 확률이에요. {plan?.stockSource === "uploaded_stock" ? `현재 재고는 업로드한 재고(${plan.stockDate} 기준)예요.` : mode === "user" ? "재고 열이 없어 최근 판매로 계산한 준비 목표를 현재 재고로 썼어요." : "현재 재고는 오늘 입고됐다고 가정한 값입니다(데모)."}</p></>}
    <hr /><h3>앞으로 7일 재고와 발주</h3><OrderStockChart item={item} />
    <hr /><h3>현재 재고는 어떻게 정했나요?</h3><span className="spec-badge spec-badge--blue">{reason}</span>
    {plan?.stockSource === "uploaded_stock" && <p className="spec-order-need">업로드한 현재 재고는 <b>{number(plan.initialStock)}개</b>({plan.stockDate} 기준)예요. 아래는 최근 판매로 계산한 준비 목표({number(plan.planStock)}개)를 정하는 방법이에요.</p>}
    {team ? <><p>최근 판매를 {number(plan.windowDays)}일 단위로 보면 평균 {number(plan.blockMean, 1)}개가 팔렸어요. {plan.safetyStock > 0.05 ? `판매가 들쭉날쭉할 때를 대비해 ${number(plan.safetyStock, 1)}개를 더 준비해` : plan.safetyStock < -0.05 ? `평균보다 ${number(-plan.safetyStock, 1)}개 적게 잡아` : "평균만큼 준비해"} {plan.cutRate != null ? `${number(plan.stockBeforeCut)}개가 되지만, 데모 부족 상황 연출로 ${number(plan.cutRate * 100)}% 줄여 ${number(plan.initialStock)}개로 정했어요.` : `${number(plan.initialStock)}개로 정했어요.`}</p>
      <details className="spec-calc-details"><summary>계산 방법 자세히</summary><p>현재 재고 = 올림({number(plan.windowDays)}일 판매합 평균 {number(plan.blockMean, 1)} + k {number(plan.safetyK, 1)} × 표준편차 {number(plan.blockStd, 1)}). 묶는 기간은 유통기한({number(plan.shelfLifeDays)}일)과 7일 중 짧은 쪽입니다.</p>{plan.kSource?.startsWith("scenario") ? <p>데모 시연용 설정이에요. 평균만큼(k = 0) 준비한 뒤, 재고가 부족한 상황도 보여주려고 상품의 절반을 무작위로 골라 입고량을 30~60% 줄였어요.{plan.cutRate != null ? ` 이 상품은 ${number(plan.stockBeforeCut)}개에서 ${number(plan.cutRate * 100)}% 줄여 ${number(plan.initialStock)}개예요.` : " 이 상품은 줄이지 않았어요."} 데모에서는 이 수량을 오늘 들어온 현재 재고로 봐요.</p> : <p>k는 팀 재고 시뮬레이션({number(plan.windowDays)}일마다 다시 채우고, 남은 재고는 이어서 팔고, 유통기한이 지나면 폐기)에서 과거 기록 기준 품절·폐기 손실(마진 40%·원가 60% 가정)이 가장 작았던 값이에요. 평균보다 많이 잡지 않도록 k는 0 이하에서만 골라요.</p>}</details></> : <p>유통기한 {number(plan?.shelfLifeDays)}일 동안 예상 판매 {number(plan?.expectedDemand, 1)}개에 여유분 {number(plan?.safetyStock, 1)}개를 더한 시작 재고입니다.</p>}
    <hr /><h3>준비량 비교</h3><div className="spec-order-options">{candidates.map((candidate, index) => <div key={candidate.name} className={candidate.name === "현재 재고" ? "selected" : ""}><b>{index + 1}</b><span><strong>{number(candidate.qty)}개 준비</strong><small>{team ? candidate.name : `${candidate.name} · 예상 잔량 ${number(candidate.waste, 1)}개`}</small></span>{!team && mode !== "user" && <span><small>이익</small><strong>{number(candidate.profit, 2)}</strong></span>}</div>)}</div>
    {!team && <p className="spec-fineprint">{mode === "user" ? "상품별 원가 정보가 없어 이익 대신 준비량별 예상 잔량(폐기 위험)만 비교합니다. 원가가 높을수록 적게, 품절 손해가 클수록 넉넉하게 준비하는 편이 유리합니다." : "재고안 이익은 정가 1, 원가율 60%, 폐기비 5%의 단순 기대값입니다."}</p>}
    <button className="spec-outline" onClick={onProduct}>상품 상세 보기</button>
  </section>;
}
