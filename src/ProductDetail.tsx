import { useState } from "react";
import type { Item } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";
import { useDataset, holidayLabel } from "./datasetMode";

const number = (value?: number | null, digits = 0) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const shortDate = (date?: string) => date ? date.slice(5).replace("-", ".") : "—";
// Weekday of the date exactly as shown (YYYY-MM-DD, calendar date, no time zone shift).
const weekdayIndex = (date?: string) => { if (!date) return -1; const [y, m, d] = date.slice(0, 10).split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)).getUTCDay(); };
const weekdayName = (date?: string) => { const index = weekdayIndex(date); return index < 0 ? "" : "일월화수목금토"[index]; };
const isWeekend = (date?: string) => { const index = weekdayIndex(date); return index === 0 || index === 6; };

export function InventoryFlow({ item, compact = false }: { item?: Item; compact?: boolean }) {
  const simulation = item?.simulation;
  const base = simulation?.baseInventoryPath;
  const discount = simulation?.discountInventoryPath;
  if (!simulation || !base?.length) return <div className="spec-inventory-unavailable"><strong>이 날짜에는 재고 계획을 계산할 자료가 부족합니다.</strong><span>유통기한, 과거 판매 기록 또는 남은 예측 기간을 확인해 주세요.</span></div>;
  const visibleBase = base.slice(0, 8);
  const visibleDiscount = discount?.slice(0, 8);
  const length = Math.max(visibleBase.length, visibleDiscount?.length || 0);
  const x = (index: number) => 45 + index * 590 / Math.max(1, length - 1);
  const y = (value: number) => 185 - value / Math.max(1, simulation.initialStock) * 145;
  const points = (values: number[]) => values.map((value, index) => `${x(index)},${y(value)}`).join(" ");
  return <div className={`spec-inventory-flow ${compact ? "spec-inventory-flow--compact" : ""}`}><svg viewBox="0 0 680 220" role="img" aria-label="시뮬레이션 현재 재고에서 예측 판매량을 차감한 재고 흐름">
    {[0, 1, 2, 3].map((index) => <line key={index} x1="45" x2="635" y1={40 + index * 48} y2={40 + index * 48} stroke="#e7ece8" />)}
    <line x1="45" x2="635" y1="185" y2="185" stroke="#cdd8d0" />
    {simulation.shelfLifeDays < length && <><line x1={x(simulation.shelfLifeDays)} x2={x(simulation.shelfLifeDays)} y1="35" y2="185" stroke="#d68d54" strokeDasharray="4 4" /><text x={x(simulation.shelfLifeDays) - 4} y="31" textAnchor="end" fill="#a86734" fontSize="10">유통기한</text></>}
    <polyline points={points(visibleBase)} fill="none" stroke="#c6613e" strokeWidth="3" strokeDasharray="5 5" strokeLinejoin="round" />
    {visibleDiscount && <polyline points={points(visibleDiscount)} fill="none" stroke="#177455" strokeWidth="3" strokeLinejoin="round" />}
    <circle cx={x(0)} cy={y(simulation.initialStock)} r="5" fill="#177455" />
    <text x="51" y="31" fill="#27543e" fontSize="12" fontWeight="700">현재 재고 {number(simulation.initialStock)}개</text>
    {visibleBase.map((_, index) => <text key={index} x={x(index)} y="207" textAnchor="middle" fill="#728376" fontSize="10">{index === 0 ? "기준일" : `${index}일 뒤`}</text>)}
  </svg><div className="spec-inventory-flow__legend"><span><i className="spec-key spec-key--orange" />할인 없음</span>{visibleDiscount && <span><i className="spec-key spec-key--green" />SDP 할인 정책</span>}</div><p>판매 증가 대비 여유 재고를 포함한 현재 재고 계획에서 예측 판매량을 차감했습니다. 실제 매장 재고·입고를 반영한 값은 아닙니다. 화면은 첫 7일을 그리고, 유통기한 {simulation.shelfLifeDays}일까지 계산합니다.</p></div>;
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
  return <div className="spec-product-forecast-chart"><svg viewBox="0 0 680 225" role="img" aria-label="선택한 날짜의 예측 수요와 판매가 예상보다 많을 때의 참고 범위">
    {[0, 1, 2, 3].map((index) => <line key={index} x1="42" x2="638" y1={40 + index * 48} y2={40 + index * 48} stroke="#e8ede9" />)}
    {/* Weekend band first, holiday band on top: a holiday always wins and is never hidden. */}
    {item.future?.map((day, index) => !day.holidayWindow && isWeekend(day.date) ? <rect key={`w${day.date}`} x={x(index) - 45} y="30" width="90" height="155" fill="#f2f5f3" /> : null)}
    {item.future?.map((day, index) => day.holidayWindow ? <rect key={day.date} x={x(index) - 45} y="30" width="90" height="155" fill="#fff3df" /> : null)}
    {showBand && q90.length === forecast.length && q95.length === forecast.length && <polygon points={`${upper} ${lower}`} fill="#cee8d9" />}
    <polyline points={points(forecast)} fill="none" stroke="#177455" strokeWidth="3" strokeLinejoin="round" />
    {forecast.map((_, index) => <text key={index} x={x(index)} y="213" fill="#64786a" fontSize="10" textAnchor="middle">{item.future?.[index]?.date ? `${shortDate(item.future[index].date)} (${weekdayName(item.future[index].date)})` : "—"}</text>)}
  </svg><div className="spec-chart-legend"><span><i className="spec-key spec-key--green" />예측 수요</span>{showBand && <span><i className="spec-key spec-key--pale" />여유 준비 범위</span>}<span><i className="spec-key spec-key--orange" />공휴일 주의</span><span><i className="spec-key spec-key--weekend" />주말</span></div></div>;
}

export default function ProductDetail({ items, selected, onSelect }: { items: Item[]; selected: string; onSelect: (id: string) => void }) {
  const { mode, label } = useDataset();
  const [showBand, setShowBand] = useState(true);
  const item = items.find((entry) => entry.id === selected) || items[0];
  if (!item) return <section className="spec-card">예측 데이터를 불러오는 중입니다.</section>;
  const forecast = item.qByH || [];
  const q90 = item.quantiles?.q90 || [];
  const q95 = item.quantiles?.q95 || [];
  const holidayDays = item.future?.filter((day) => day.holidayWindow) || [];
  const peakIndex = q95.length ? q95.indexOf(Math.max(...q95)) : -1;
  const dynamic = item.dynamicDiscount;
  return <><div className="spec-product-filters"><label>상품 선택<select value={item.id} onChange={(event) => onSelect(event.target.value)}>{items.map((entry) => <option key={entry.id} value={entry.id}>{entry.id}</option>)}</select></label></div><div className="spec-product-title"><h1><ProductIcon name={item.id} />{item.id}</h1><span>{item.category || "상품"} · {label} · 기준일 {item.decisionDate}</span></div>
    <section className="spec-card spec-forecast-card"><div className="spec-forecast-title"><h2>기준일({shortDate(item.decisionDate)}) 이후 {forecast.length}일 수요예측</h2><button className={showBand ? "active" : ""} onClick={() => setShowBand((value) => !value)}>넉넉한 판매 예상 범위 {showBand ? "표시" : "숨김"}</button></div><ForecastChart item={item} showBand={showBand} /><div className="spec-product-day-grid">{forecast.map((value, index) => <div key={index} className={item.future?.[index]?.holidayWindow ? "is-holiday" : isWeekend(item.future?.[index]?.date) ? "is-weekend" : undefined}><small>{shortDate(item.future?.[index]?.date)} · {index + 1}일 뒤</small><strong>{number(value, 1)}개 예측</strong><span>넉넉하게: {number(q90[index], 1)}–{number(q95[index], 1)}개</span></div>)}</div><p className="spec-fineprint">연한 영역은 판매가 예상보다 많을 때 참고할 수 있는 수량입니다. 낮은 쪽은 높은 수요를, 높은 쪽은 더 높은 수요를 고려한 값이며, 여러 상품을 합친 수치에서는 90%·95% 확률을 보장하지 않습니다.{mode === "user" ? " 내 매장 자료는 마지막 14일 검증 오차로 계산한 근사 범위입니다." : ""}</p></section>
    <div className="spec-product-metrics"><section className="spec-card"><small>현재 재고</small><strong>{item.simulation ? `${number(item.simulation.initialStock)}개` : "계산 자료 없음"}</strong><p>{item.simulation ? (item.simulation.windowDays != null ? `${number(item.simulation.windowDays)}일 판매 평균 ${number(item.simulation.blockMean, 1)}개${item.simulation.cutRate != null ? ` · 데모 부족 연출로 ${number(item.simulation.cutRate * 100)}% 감소` : ""} · 유통기한 ${number(item.simulation.shelfLifeDays)}일` : `여유 재고 ${number(item.simulation.safetyStock, 1)}개 포함 · 유통기한 ${number(item.simulation.shelfLifeDays)}일`) : "유통기한, 과거 기록과 남은 예측 기간을 확인해 주세요."}</p></section><section className="spec-card"><small>{forecast.length}일 총 예상 판매량</small><strong>{number(forecast.reduce((sum, value) => sum + value, 0), 1)}개</strong><p>기준일 이후 {forecast.length}일간 예상 판매량의 합계</p></section><section className="spec-card"><small>추천 할인율</small><strong>{dynamic?.status === "ok" ? `${number(dynamic.recommended_discount_percent ?? undefined)}%` : "비교 자료 없음"}</strong><p>{dynamic ? "자세한 비교는 할인 상세에서 볼 수 있어요." : "할인 계산에 필요한 자료가 부족합니다."}</p></section></div>
    <section className="spec-card spec-product-caution"><h2>조심할 날</h2>{holidayDays.length ? holidayDays.map((day) => <p key={day.date}><strong>{shortDate(day.date)}</strong> · {holidayLabel(day.holidayWindow)}</p>) : <p>앞으로 7일 동안 공휴일·명절이 없어요. 평소처럼 준비하세요.</p>}{peakIndex >= 0 && <p><strong>{shortDate(item.future?.[peakIndex]?.date)}</strong> · 넉넉히 본 예상 판매 {number(q95[peakIndex], 1)}개로 이번 주에 가장 높습니다.</p>}</section>
  </>;
}

