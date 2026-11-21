import { useState } from "react";
import type { Item, Policy } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";

const fmt = (value?: number | null, digits = 1) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const policyName = (name: string) => name === "No Discount" ? "정가 유지" : name.includes("1.5") ? "할인 반응을 크게 가정" : "할인 반응을 낮게 가정";
const betaSource = (source?: string) => ({ sub_direct: "이 상품의 과거 할인 기록", empirical_bayes: "비슷한 상품 기록도 함께 사용", commodity: "같은 분류의 할인 기록", unavailable: "할인 기록 부족" }[source || ""] || "할인 기록 부족");

function PolicyComparison({ policies }: { policies: Policy[] }) {
  const baseline = policies.find((row) => row.name === "No Discount");
  return <div className="discount-comparison">{policies.map((row) => <div key={row.name} className="discount-comparison__row"><strong>{policyName(row.name)}</strong><span>평균 할인 {fmt(row.discount)}%</span><span>비교용 이익 점수 {fmt(row.profit, 2)}</span><span>모의 폐기 지표 {fmt(row.waste)}</span><small>{baseline && row.name !== baseline.name ? `정가 유지 대비 점수 변화 ${row.profit - baseline.profit >= 0 ? "+" : ""}${fmt(row.profit - baseline.profit, 2)}` : "비교 기준"}</small></div>)}</div>;
}

export default function DiscountsPage({ items, selected, onSelect, onProduct }: {
  items: Item[]; selected: string; onSelect: (id: string) => void; onProduct: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "compared" | "history">("all");
  const [limit, setLimit] = useState(40);
  const visible = items.filter((entry) => entry.id.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()) &&
    (filter === "all" || filter === "compared" && entry.policies.length > 0 || filter === "history" && Boolean(entry.dynamicDiscount)));
  const item = visible.find((entry) => entry.id === selected) || visible[0];
  const result = item?.dynamicDiscount;
  const rows = Object.entries(result?.value_by_discount || {}).sort((a, b) => Number(a[0].replace("%", "")) - Number(b[0].replace("%", "")));
  return <><div className="spec-page-title"><small>{item?.decisionDate} · dunnhumby 과거 사례</small><h1>할인 결과 전체 보기</h1><p>102개 상품은 과거 가정을 적용한 할인 방법 비교가 있습니다. 그중 대표 5개 상품은 과거 할인 기록을 이용한 할인율 계산도 볼 수 있습니다.</p></div>
    <div className="discount-toolbar"><input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(40); }} placeholder="상품명 검색" aria-label="할인 상품 검색" />{[["all", `전체 ${items.length}`], ["compared", `할인 비교 ${items.filter((entry) => entry.policies.length).length}`], ["history", `할인 기록 계산 ${items.filter((entry) => entry.dynamicDiscount).length}`]].map(([key, label]) => <button key={key} className={filter === key ? "active" : ""} onClick={() => { setFilter(key as typeof filter); setLimit(40); }}>{label}</button>)}</div>
    <div className="spec-detail-layout"><div><section className="spec-card spec-table-card"><div className="spec-table-head discount-columns"><span>상품</span><span>내일 예상 판매</span><span>할인 결과</span></div>{visible.slice(0, limit).map((entry) => <button key={entry.id} className={`spec-table-row discount-columns ${entry.id === item?.id ? "selected" : ""}`} onClick={() => onSelect(entry.id)}><span><strong><ProductIcon name={entry.id} />{entry.id}</strong></span><span>{fmt(entry.qBase)}개</span><span><b>{entry.dynamicDiscount ? "할인율 계산 있음" : entry.policies.length ? "할인 방법 비교 있음" : "비교 자료 없음"}</b></span></button>)}{visible.length === 0 && <div className="spec-empty-state">검색 결과가 없습니다.</div>}</section>{visible.length > limit && <button className="catalog-more" onClick={() => setLimit((value) => value + 40)}>상품 더 보기 ({visible.length - limit}개 남음)</button>}<section className="spec-card spec-hold-card"><h3>결과를 읽는 법</h3><p>정가 유지는 할인 0%일 때의 비교 기준입니다. 나머지 두 줄은 가격을 내리면 판매량이 많이 늘어난다고 가정한 경우와 조금 늘어난다고 가정한 경우입니다. 모두 과거 자료를 이용한 모의 계산으로, 실제 매장 가격이나 재고가 아닙니다.</p><p>평균 할인은 모의 기간에 적용된 할인율의 평균입니다. 이익 점수는 원화가 아닌 정책 비교용 값이어서 높은 쪽이 이 모의 계산에서 유리합니다. 폐기 지표는 모의 계산에서 남아 버려진 양이며 낮을수록 좋습니다. 5개 상품의 과거 할인 기록 기반 계산은 별도 결과입니다.</p></section></div>
      <section className="spec-card spec-side-detail spec-discount-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>{item ? <><p>내일 예상 판매 {fmt(item.qBase)}개 · 준비 재고 {fmt(item.simulation?.initialStock, 0)}개</p><h3>할인 방법 비교</h3>{item.policies.length ? <PolicyComparison policies={item.policies} /> : <p>유통기한 연결이나 비교 자료가 없어 할인 방법 비교를 표시하지 않습니다.</p>}{result && <><hr /><h3>과거 할인 기록을 이용한 계산</h3><p>할인 반응도 {fmt(result.final_beta, 3)} · {betaSource(result.beta_source)}</p><p>남은 유통기한 {fmt(result.remaining_shelf_life, 0)}일 · 모의 재고 {fmt(result.current_inventory, 0)}개</p><strong>계산 할인율 {result.status === "ok" ? `${fmt(result.recommended_discount_percent, 0)}%` : "계산 불가"}</strong><p>정가 유지 대비 비교용 이익 점수 차이 {fmt(result.gain_vs_no_discount, 2)}</p>{rows.length > 0 && <div className="discount-comparison">{rows.map(([discount, value]) => <div className="discount-comparison__row" key={discount}><strong>{discount} 할인</strong><span>비교용 이익 점수 {fmt(value, 2)}</span></div>)}</div>}</>}<button className="spec-outline" onClick={() => onProduct(item.id)}>상품 상세 보기</button></> : <p>상품을 선택해 주세요.</p>}</section></div></>;
}

