import { useState } from "react";
import type { Item } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";

const number = (value?: number, digits = 0) => value === undefined || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const shortDate = (date?: string) => date ? date.slice(5).replace("-", ".") : "—";

export function InventoryFlow({ item, compact = false }: { item?: Item; compact?: boolean }) {
  const simulation = item?.simulation;
  const base = simulation?.baseInventoryPath;
  const discount = simulation?.discountInventoryPath;
  if (!simulation || !base?.length) return <div className="spec-inventory-unavailable"><strong>재고 계획을 계산할 유통기한이 없습니다.</strong><span>이 품목은 수요예측은 있지만 유통기한 매핑이 없어 초기재고 시뮬레이션에서 제외됐습니다.</span></div>;
  const visibleBase = base.slice(0, 8);
  const visibleDiscount = discount?.slice(0, 8);
  const length = Math.max(visibleBase.length, visibleDiscount?.length || 0);
  const x = (index: number) => 45 + index * 590 / Math.max(1, length - 1);
  const y = (value: number) => 185 - value / Math.max(1, simulation.initialStock) * 145;
  const points = (values: number[]) => values.map((value, index) => `${x(index)},${y(value)}`).join(" ");
  return <div className={`spec-inventory-flow ${compact ? "spec-inventory-flow--compact" : ""}`}><svg viewBox="0 0 680 220" role="img" aria-label="시뮬레이션 초기재고에서 예측 판매량을 차감한 재고 흐름">
    {[0, 1, 2, 3].map((index) => <line key={index} x1="45" x2="635" y1={40 + index * 48} y2={40 + index * 48} stroke="#e7ece8" />)}
    <line x1="45" x2="635" y1="185" y2="185" stroke="#cdd8d0" />
    {simulation.shelfLifeDays < length && <><line x1={x(simulation.shelfLifeDays)} x2={x(simulation.shelfLifeDays)} y1="35" y2="185" stroke="#d68d54" strokeDasharray="4 4" /><text x={x(simulation.shelfLifeDays) - 4} y="31" textAnchor="end" fill="#a86734" fontSize="10">유통기한</text></>}
    <polyline points={points(visibleBase)} fill="none" stroke="#c6613e" strokeWidth="3" strokeDasharray="5 5" strokeLinejoin="round" />
    {visibleDiscount && <polyline points={points(visibleDiscount)} fill="none" stroke="#177455" strokeWidth="3" strokeLinejoin="round" />}
    <circle cx={x(0)} cy={y(simulation.initialStock)} r="5" fill="#177455" />
    <text x="51" y="31" fill="#27543e" fontSize="12" fontWeight="700">초기재고 {number(simulation.initialStock)}개</text>
    {visibleBase.map((_, index) => <text key={index} x={x(index)} y="207" textAnchor="middle" fill="#728376" fontSize="10">{index === 0 ? "기준일" : `${index}일 뒤`}</text>)}
  </svg><div className="spec-inventory-flow__legend"><span><i className="spec-key spec-key--orange" />할인 없음</span>{visibleDiscount && <span><i className="spec-key spec-key--green" />SDP 할인 정책</span>}</div><p>95% 안전재고를 포함한 초기재고 계획에서 예측 판매량을 차감했습니다. 실제 매장 재고·입고를 반영한 값은 아닙니다. 화면은 첫 7일을 그리고, 유통기한 {simulation.shelfLifeDays}일까지 계산합니다.</p></div>;
}

function ForecastChart({ item, showBand }: { item: Item; showBand: boolean }) {
  const forecast = item.qByH || [];
  const q90 = item.quantiles?.q90 || [];
  const q95 = item.quantiles?.q95 || [];
  if (!forecast.length) return <p>예측 결과가 없습니다.</p>;
  const all = [...forecast, ...(showBand ? q95 : [])];
  const max = Math.max(1, ...all) * 1.12;
  const x = (index: number) => 47 + index * 97;
  const y = (value: number) => 185 - value / max * 145;
  const points = (values: number[]) => values.map((value, index) => `${x(index)},${y(value)}`).join(" ");
  const upper = points(q95);
  const lower = [...q90].reverse().map((value, index) => `${x(q90.length - 1 - index)},${y(value)}`).join(" ");
  return <div className="spec-product-forecast-chart"><svg viewBox="0 0 680 225" role="img" aria-label="7일 예측 수요와 q90 q95 준비 범위">
    {[0, 1, 2, 3].map((index) => <line key={index} x1="42" x2="638" y1={40 + index * 48} y2={40 + index * 48} stroke="#e8ede9" />)}
    {item.future?.map((day, index) => day.holidayWindow ? <rect key={day.date} x={x(index) - 45} y="30" width="90" height="155" fill="#fff3df" /> : null)}
    {showBand && q90.length === forecast.length && q95.length === forecast.length && <polygon points={`${upper} ${lower}`} fill="#cee8d9" />}
    <polyline points={points(forecast)} fill="none" stroke="#177455" strokeWidth="3" strokeLinejoin="round" />
    {forecast.map((_, index) => <text key={index} x={x(index)} y="213" fill="#64786a" fontSize="10" textAnchor="middle">{shortDate(item.future?.[index]?.date)}</text>)}
  </svg><div className="spec-chart-legend"><span><i className="spec-key spec-key--green" />예측 수요</span>{showBand && <span><i className="spec-key spec-key--pale" />q90–q95 준비 참고 구간</span>}<span><i className="spec-key spec-key--orange" />공휴일 주의</span></div></div>;
}

export default function ProductDetail({ items, selected, onSelect }: { items: Item[]; selected: string; onSelect: (id: string) => void }) {
  const [showBand, setShowBand] = useState(true);
  const item = items.find((entry) => entry.id === selected) || items[0];
  if (!item) return <section className="spec-card">예측 데이터를 불러오는 중입니다.</section>;
  const forecast = item.qByH || [];
  const q90 = item.quantiles?.q90 || [];
  const q95 = item.quantiles?.q95 || [];
  const holidayDays = item.future?.filter((day) => day.holidayWindow) || [];
  const peakIndex = q95.length ? q95.indexOf(Math.max(...q95)) : -1;
  const dynamic = item.dynamicDiscount;
  return <><div className="spec-product-filters"><label>카테고리<select><option>PRODUCE</option></select></label><label>품목<select><option>신선식품</option></select></label><label>세부품목<select value={item.id} onChange={(event) => onSelect(event.target.value)}>{items.map((entry) => <option key={entry.id} value={entry.id}>{entry.id}</option>)}</select></label><label>상품<select><option>{item.id} · 사례 상품</option></select></label></div><div className="spec-product-title"><h1><ProductIcon name={item.id} />{item.id}</h1><span>PRODUCE · dunnhumby 과거 사례 · 기준일 {item.decisionDate}</span></div>
    <section className="spec-card spec-forecast-card"><div className="spec-forecast-title"><h2>기준일({shortDate(item.decisionDate)}) 이후 7일 수요예측</h2><button className={showBand ? "active" : ""} onClick={() => setShowBand((value) => !value)}>q90–q95 {showBand ? "표시" : "숨김"}</button></div><ForecastChart item={item} showBand={showBand} /><div className="spec-product-day-grid">{forecast.map((value, index) => <div key={index}><small>{shortDate(item.future?.[index]?.date)} · {index + 1}일 뒤</small><strong>{number(value, 1)}개 예측</strong><span>넉넉하게: {number(q90[index], 1)}–{number(q95[index], 1)}개</span></div>)}</div><p className="spec-fineprint">q90·q95는 원본 시계열별 분위수의 합계로, 합산 품목의 보장 확률은 아닙니다.</p></section>
    <div className="spec-product-metrics"><section className="spec-card"><small>권장 재고 수준 · 95% 계획</small><strong>{number(item.simulation?.initialStock)}개</strong><p>안전재고 {number(item.simulation?.safetyStock, 1)}개 포함 · 유통기한 {number(item.simulation?.shelfLifeDays)}일</p></section><section className="spec-card"><small>7일 총 예측 수요</small><strong>{number(forecast.reduce((sum, value) => sum + value, 0), 1)}개</strong><p>기준일 이후 7일간 모델 예측 합계</p></section><section className="spec-card"><small>β 기반 할인율 · 모의 재고</small><strong>{dynamic?.status === "ok" ? `${number(dynamic.recommended_discount_percent ?? undefined)}%` : "추천 없음"}</strong><p>최종 β {number(dynamic?.final_beta ?? undefined, 3)} · {dynamic?.beta_source || "β 미산출"}</p></section></div>
    <section className="spec-card spec-product-caution"><h2>할인율별 기대 이익 · 정규화</h2><p>{dynamic?.value_by_discount ? Object.entries(dynamic.value_by_discount).map(([discount, value]) => `${discount} ${number(value, 2)}`).join(" · ") : "β 추정 결과가 없습니다."}</p><p>정가 유지 대비 기대 이익 차이 {number(dynamic?.gain_vs_no_discount ?? undefined, 2)} · 모의 품절 위험 {number(dynamic?.stockout_risk_percent ?? undefined, 1)}%</p><p className="spec-fineprint">실제 보유 재고·정가가 아닌 초기재고 계획·가격 지수 1을 사용한 사례입니다.</p></section>
    <section className="spec-card spec-product-caution"><h2>조심할 날</h2>{holidayDays.length ? holidayDays.map((day) => <p key={day.date}><strong>{shortDate(day.date)}</strong> · {day.holidayWindow}</p>) : <p>이번 7일에는 원본 예측의 공휴일 주의 표시가 없습니다.</p>}{peakIndex >= 0 && <p><strong>{shortDate(item.future?.[peakIndex]?.date)}</strong> · q95 상단 수요 {number(q95[peakIndex], 1)}개로 이번 주에 가장 높습니다.</p>}</section>
    <section className="spec-card spec-status-card"><strong>발주 상태</strong><span>● 초기재고 계획은 계산됨 · 현재 보유 재고와 입고 일정이 없어 실제 발주량은 미산출</span></section>
  </>;
}
