import type { Item } from "./SpecDashboard";

const fmt = (value: number, digits = 1) => new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

// Assumptions for the order chart (not in the data): delivery takes 1 day, safety stock at a 95% service level.
export const LEAD_DAYS = 1;
const Z95 = 1.645;

// Cover days per applied shelf life: each order brings enough for this many days of sales.
export const coverDays = (life: number) => life <= 3 ? 1 : life <= 7 ? 2 : life <= 14 ? 4 : 5;

type Series = { name: string; values: number[]; color: string; dashed?: boolean };
type Marker = { x: number; y: number; label: string; color: string; above?: boolean };

function LineChart({ series, labels, hLine, vLine, markers = [] }: { series: Series[]; labels: string[]; hLine?: { value: number; label: string }; vLine?: { x: number; label: string }; markers?: Marker[] }) {
  const W = 520, H = 210, left = 36, right = 30, top = 18, bottom = 30;
  const maxY = Math.max(1, ...series.flatMap((s) => s.values), hLine?.value ?? 0) * 1.12;
  const n = Math.max(2, labels.length);
  const x = (i: number) => left + (i * (W - left - right)) / (n - 1);
  const y = (v: number) => top + (1 - v / maxY) * (H - top - bottom);
  const ticks = [0, maxY / 2, maxY].map((v) => Math.round(v));
  return <svg className="stock-chart__svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="재고 흐름 그래프">
    {ticks.map((t) => <g key={t}><line x1={left} x2={W - right} y1={y(t)} y2={y(t)} stroke="#e8ece9" /><text x={left - 6} y={y(t) + 3} textAnchor="end" className="stock-chart__tick">{t}</text></g>)}
    {labels.map((label, i) => <text key={label + i} x={x(i)} y={H - 10} textAnchor="middle" className="stock-chart__tick">{label}</text>)}
    {vLine && <g><line x1={x(vLine.x)} x2={x(vLine.x)} y1={top - 6} y2={H - bottom} stroke="#8a968f" strokeDasharray="4 3" /><text x={x(vLine.x) - 4} y={top + 2} textAnchor="end" className="stock-chart__note">{vLine.label}</text></g>}
    {hLine && <g><line x1={left} x2={W - right} y1={y(hLine.value)} y2={y(hLine.value)} stroke="#d9483b" strokeDasharray="6 4" /><text x={left + 4} y={y(hLine.value) - 5} textAnchor="start" className="stock-chart__note stock-chart__note--red">{hLine.label}</text></g>}
    {series.map((s) => <g key={s.name}><polyline fill="none" stroke={s.color} strokeWidth={2.5} strokeDasharray={s.dashed ? "6 4" : undefined} points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />{s.values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={3} fill={s.color} />)}</g>)}
    {markers.map((m) => <g key={m.label + m.x}><circle cx={x(m.x)} cy={y(m.y)} r={6} fill="none" stroke={m.color} strokeWidth={2} /><text x={x(m.x)} y={m.above ? y(m.y) - 11 : y(m.y) + 18} textAnchor={m.x >= n - 1 ? "end" : "middle"} className="stock-chart__note" fill={m.color}>{m.label}</text></g>)}
  </svg>;
}

const dayLabels = (count: number) => Array.from({ length: count }, (_, i) => (i === 0 ? "오늘" : `${i}일 뒤`));

/** Expected stock over the next 7 days if sales follow the forecast, reordering when stock would fall under safety stock by arrival. */
export function orderStockPlan(item: Item) {
  const plan = item.simulation;
  if (!plan) return null;
  const demand = (item.qByH?.length ? item.qByH : Array(7).fill(item.qBase)).slice(0, 7);
  const sigma = Number.isFinite(item.sigma) && item.sigma > 0 ? item.sigma : Math.sqrt(Math.max(item.qBase, 0));
  const safety = Math.ceil(Z95 * sigma * Math.sqrt(LEAD_DAYS));
  const cover = coverDays(plan.shelfLifeDays);
  const demandOn = (day: number) => demand[Math.min(day, demand.length) - 1] ?? item.qBase;   // day 1 = tomorrow
  const life = Math.max(1, plan.shelfLifeDays);
  let batches = [{ qty: plan.initialStock, age: 0 }];
  const pending: { arrive: number; qty: number }[] = [];
  const stock = [plan.initialStock];
  const orders: { day: number; arrive: number; qty: number }[] = [];
  let waste = 0;
  for (let day = 1; day <= demand.length; day += 1) {
    pending.filter((p) => p.arrive === day).forEach((p) => batches.push({ qty: p.qty, age: 0 }));
    let need = demand[day - 1];
    for (const batch of batches) { const sold = Math.min(batch.qty, need); batch.qty -= sold; need -= sold; }   // oldest first
    batches.forEach((batch) => { batch.age += 1; });
    waste += batches.filter((batch) => batch.age >= life).reduce((sum, batch) => sum + batch.qty, 0);
    batches = batches.filter((batch) => batch.age < life && batch.qty > 1e-9);
    const onHand = batches.reduce((sum, batch) => sum + batch.qty, 0);
    stock.push(onHand);
    const nextDemand = demand.slice(day, day + LEAD_DAYS).reduce((sum, value) => sum + value, 0);
    const onOrder = pending.some((p) => p.arrive > day);
    if (!onOrder && day < demand.length && onHand - nextDemand <= safety) {
      // Order-up-to: cover-day sales from arrival + safety stock − stock expected at arrival.
      const arrive = day + LEAD_DAYS;
      const atArrival = Math.max(0, onHand - nextDemand);
      const coverDemand = Array.from({ length: cover }, (_, i) => demandOn(arrive + i)).reduce((sum, value) => sum + value, 0);
      const qty = Math.max(1, Math.ceil(coverDemand + safety - atArrival));
      pending.push({ arrive, qty });
      orders.push({ day, arrive, qty });
    }
  }
  return { stock, safety, cover, orders, waste, sigma };
}

export function OrderStockChart({ item }: { item?: Item }) {
  const result = item && orderStockPlan(item);
  if (!item || !result) return <p className="spec-muted">재고 계획이 있는 상품을 선택해 주세요.</p>;
  const { stock, safety, cover, orders, sigma } = result;
  const markers: Marker[] = orders.flatMap((o) => [
    { x: o.day, y: stock[o.day], label: "발주", color: "#c2701b" },
    ...(o.arrive < stock.length ? [{ x: o.arrive, y: stock[o.arrive], label: `입고 +${o.qty}`, color: "#16683f", above: true }] : []),
  ]);
  const first = orders[0];
  return <div className="stock-chart">
    <LineChart labels={dayLabels(stock.length)} series={[{ name: "예상 재고", values: stock, color: "#2f9e6b" }]} hLine={{ value: safety, label: `권장 재고 수준 ${safety}개` }} markers={markers} />
    <p className="stock-chart__summary">{first ? <>재고가 {first.day}일 뒤 권장 재고 수준 가까이 내려가면 발주하고, {cover}일 치 필요수량 <b>{first.qty}개</b>를 한 번에 주문해 배송 {LEAD_DAYS}일 뒤 다시 올라가요.</> : <>앞으로 7일 동안 재고가 권장 재고 수준 위에 머물러 추가 발주가 필요 없어요.</>}</p>
    <p className="spec-fineprint">오늘 {stock[0]}개가 입고됐다고 보고 예측 판매량만큼 팔리는 흐름입니다(유통기한 {item.simulation?.shelfLifeDays}일 지나면 폐기). 권장 재고 수준 = 안전재고(서비스 수준 95%, 1.645 × 일 판매 표준편차 {fmt(sigma)} × √배송 {LEAD_DAYS}일). 주문량 = 입고일부터 {cover}일 치 예측 판매(유통기한 {item.simulation?.shelfLifeDays}일 → {cover}일 치) + 안전재고 − 입고 시점 예상 재고. 배송기간 {LEAD_DAYS}일은 가정입니다.</p>
  </div>;
}

export function DiscountStockChart({ item }: { item?: Item }) {
  const d = item?.dynamicDiscount;
  const none = d?.inventory_path_no_discount, sdp = d?.inventory_path_sdp;
  if (!item || !d || d.status !== "ok" || !none?.length || !sdp?.length) return <p className="spec-muted">할인 결과가 있는 상품을 선택해 주세요.</p>;
  const rate = d.recommended_discount_percent ?? 0;
  const last = none.length - 1;
  const wasteNone = none[last], wasteSdp = sdp[last];
  return <div className="stock-chart">
    <LineChart labels={dayLabels(none.length)} vLine={{ x: last, label: "판매 마감일" }} series={[
      { name: "할인 안 할 때", values: none, color: "#8a968f", dashed: true },
      { name: "추천대로 할인할 때", values: sdp, color: "#2f9e6b" },
    ]} />
    <div className="stock-chart__legend"><span><i className="is-gray" />할인 안 할 때</span><span><i className="is-green" />추천대로 할인할 때{rate > 0 ? ` (오늘 ${fmt(rate, 0)}%)` : ""}</span></div>
    <p className="stock-chart__summary">할인 안 하면 천천히 줄어 마감일에 <b>{fmt(wasteNone)}개</b>가 남아 폐기돼요. {rate > 0 || wasteSdp < wasteNone - 0.05 ? <>추천대로 할인하면 더 빨리 팔려 <b>{fmt(wasteSdp)}개</b>만 남아요(폐기 {fmt(Math.max(0, wasteNone - wasteSdp))}개 감소).</> : <>이 상품은 할인해도 이득이 없어 정가 유지를 추천해요.</>}</p>
    <p className="spec-fineprint">오늘 재고 {d.current_inventory}개, 남은 유통기한 {d.remaining_shelf_life}일 기준 SDP 계산의 평균 재고입니다. 추천 할인은 날마다 남은 재고에 맞춰 할인율을 다시 고른 결과예요.</p>
  </div>;
}
