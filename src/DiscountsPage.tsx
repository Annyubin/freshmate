import { useState } from "react";
import type { Item, Policy } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";

const fmt = (value?: number | null, digits = 1) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const policyName = (name: string) => name === "No Discount" ? "정가 유지" : name.includes("1.5") ? "할인 반응을 크게 가정" : "할인 반응을 낮게 가정";
const betaSource = (source?: string) => ({ sub_direct: "이 상품의 과거 할인 기록", empirical_bayes: "비슷한 상품 기록도 함께 사용", commodity: "같은 분류의 할인 기록", unavailable: "할인 기록 부족" }[source || ""] || "할인 기록 부족");
const missingComparison = (item: Item) => item.dynamicDiscount
  ? "세 가지 할인 가정 비교 자료는 없지만, 아래에서 과거 할인 기록을 이용한 할인율별 결과를 볼 수 있습니다."
  : !item.simulation ? "유통기한이 연결되지 않아 준비 재고와 할인 비교를 계산하지 못했습니다. 상품명과 유통기한 연결을 확인해 주세요."
  : "준비 재고는 계산됐지만 이 상품의 할인 비교 결과가 저장되지 않았습니다. 결과를 다시 계산해야 합니다.";

function PolicyComparison({ policies }: { policies: Policy[] }) {
  const baseline = policies.find((row) => row.name === "No Discount");
  const bestProfit = Math.max(...policies.map((row) => row.profit));
  const winners = policies.filter((row) => Math.abs(row.profit - bestProfit) < 1e-6);
  return <><div className="discount-best-summary"><small>모의 비교에서 가장 유리한 방법</small><strong>{winners.map((row) => policyName(row.name)).join(" · ")}</strong><span>{winners.length === 1 ? `모의 기간 평균 할인 ${fmt(winners[0].discount)}% · 정가 유지보다 비교값 ${fmt(bestProfit - (baseline?.profit ?? bestProfit), 2)} 높음` : "비교값이 같은 방법이 여러 개입니다."}</span><p>평균 할인율은 모의 기간의 평균이며, 선택한 날짜의 할인율 계산값은 아닙니다.</p></div><div className="discount-comparison">{policies.map((row) => <div key={row.name} className={`discount-comparison__row ${winners.includes(row) ? "discount-comparison__row--best" : ""}`}><strong>{policyName(row.name)}{winners.length === 1 && winners[0] === row ? " · 비교상 가장 유리" : ""}</strong><span>모의 기간 평균 할인 {fmt(row.discount)}%</span><span>할인 방법 비교값 {fmt(row.profit, 2)}</span><span>모의 예상 폐기량 {fmt(row.waste)}개</span><small>{baseline && row.name !== baseline.name ? `정가 유지 대비 비교값 차이 ${row.profit - baseline.profit >= 0 ? "+" : ""}${fmt(row.profit - baseline.profit, 2)}` : "비교 기준"}</small></div>)}</div></>;
}

export default function DiscountsPage({ items, selected, onSelect, onProduct, loading = false }: {
  items: Item[]; selected: string; onSelect: (id: string) => void; onProduct: (id: string) => void; loading?: boolean;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "compared" | "history">("all");
  const [limit, setLimit] = useState(40);
  const comparable = items.filter((entry) => entry.policies.length > 0 || entry.dynamicDiscount?.status === "ok");
  const visible = comparable.filter((entry) => entry.id.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()) &&
    (filter === "all" || filter === "compared" && entry.policies.length > 0 || filter === "history" && Boolean(entry.dynamicDiscount)));
  const item = visible.find((entry) => entry.id === selected) || visible[0];
  const result = item?.dynamicDiscount;
  const rows = Object.entries(result?.value_by_discount || {}).sort((a, b) => Number(a[0].replace("%", "")) - Number(b[0].replace("%", "")));
  return <><div className="spec-page-title"><small>{item?.decisionDate || items[0]?.decisionDate} · dunnhumby 과거 사례</small><h1>할인 결과 전체 보기</h1><p>{loading ? "선택한 날짜의 할인 결과를 불러오고 있습니다." : items.some((entry) => entry.policies.length) ? "저장된 할인 방법 비교와 대표 상품의 할인율 계산을 볼 수 있습니다." : "선택한 날짜의 예측과 과거 할인 기록으로 다시 계산한 대표 상품의 할인율입니다. 세 가지 할인 가정 비교는 이 날짜에 저장된 결과가 없습니다."}</p></div>
    <div className="spec-selected-sticky">선택한 상품 <strong>{item?.id || "—"}</strong></div>
    <div className="discount-toolbar"><input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(40); }} placeholder="상품명 검색" aria-label="할인 상품 검색" />{[["all", `전체 ${comparable.length}`], ["compared", `할인 비교 ${comparable.filter((entry) => entry.policies.length).length}`], ["history", `할인 기록 계산 ${comparable.filter((entry) => entry.dynamicDiscount?.status === "ok").length}`]].map(([key, label]) => <button key={key} className={filter === key ? "active" : ""} onClick={() => { setFilter(key as typeof filter); setLimit(40); }}>{label}</button>)}</div>
    <div className="spec-detail-layout"><div><section className="spec-card spec-table-card"><div className="spec-table-head discount-columns"><span>상품</span><span>내일 예상 판매</span><span>할인 결과</span></div>{visible.slice(0, limit).map((entry) => <button key={entry.id} className={`spec-table-row discount-columns ${entry.id === item?.id ? "selected" : ""}`} onClick={() => onSelect(entry.id)}><span><strong><ProductIcon name={entry.id} />{entry.id}</strong></span><span>{fmt(entry.qBase)}개</span><span><b>{entry.dynamicDiscount ? "할인율 계산 있음" : entry.policies.length ? "할인 방법 비교 있음" : "비교 자료 없음"}</b></span></button>)}{visible.length === 0 && <div className="spec-empty-state">{loading ? "이 날짜의 할인 결과 불러오는 중…" : comparable.length ? "검색 결과가 없습니다." : "이 날짜에는 계산 가능한 할인 결과가 없습니다."}</div>}</section>{visible.length > limit && <button className="catalog-more" onClick={() => setLimit((value) => value + 40)}>상품 더 보기 ({visible.length - limit}개 남음)</button>}{items.some((entry) => entry.policies.length > 0) && <section className="spec-card spec-hold-card"><h3>계산 기준</h3><p>정가 유지는 할인 0%일 때의 비교 기준입니다. 나머지 두 줄은 가격을 내리면 판매량이 많이 늘어난다고 가정한 경우와 조금 늘어난다고 가정한 경우입니다. 모두 과거 자료를 이용한 모의 계산으로, 실제 매장 가격이나 재고가 아닙니다.</p><p>할인 방법 비교값은 정가를 1로 놓고 매출에서 가정 원가와 폐기 비용을 뺀 값으로, 원화 이익이 아닙니다. 높을수록 이 계산에서 유리합니다. 모의 예상 폐기량은 계산상 팔지 못하고 남는 상품 개수이며 낮을수록 좋습니다.</p></section>}</div>
      <section className="spec-card spec-side-detail spec-discount-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>{item ? <><p>내일 예상 판매 {fmt(item.qBase)}개 · 준비 재고 {fmt(item.simulation?.initialStock, 0)}개</p><div className="discount-today-result"><small>선택한 날짜의 할인율 계산값</small><strong>{result?.status === "ok" ? `${fmt(result.recommended_discount_percent, 0)}%` : loading ? "불러오는 중" : "계산 결과 없음"}</strong><p>{result?.status === "ok" ? "과거 할인 기록과 모의 준비 재고로 계산했습니다. 0%는 정가 유지를 뜻합니다." : "아래 평균 할인율은 모의 비교의 평균이며, 선택한 날짜의 할인율 계산값은 아닙니다."}</p></div><h3>할인 방법 비교</h3>{item.policies.length ? <PolicyComparison policies={item.policies} /> : <p>{missingComparison(item)}</p>}{result && <><hr /><h3>과거 할인 기록을 이용한 계산</h3><p>할인 반응도 {fmt(result.final_beta, 3)} · {betaSource(result.beta_source)}</p><p>남은 유통기한 {fmt(result.remaining_shelf_life, 0)}일 · 모의 재고 {fmt(result.current_inventory, 0)}개</p><p>정가 유지 대비 할인 방법 비교값 차이 {fmt(result.gain_vs_no_discount, 2)}</p>{rows.length > 0 && <div className="discount-comparison">{rows.map(([discount, value]) => <div className="discount-comparison__row" key={discount}><strong>{discount} 할인</strong><span>할인 방법 비교값 {fmt(value, 2)}</span></div>)}</div>}</>}<button className="spec-outline" onClick={() => onProduct(item.id)}>상품 상세 보기</button></> : <p>상품을 선택해 주세요.</p>}</section></div></>;
}

