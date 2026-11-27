import { useState } from "react";
import type { Item } from "./SpecDashboard";
import OrderPlanner from "./OrderPlanner";
import ProductIcon from "./ProductIcon";
import { useDataset } from "./datasetMode";

const number = (value?: number) => value === undefined ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 0 }).format(value);

// Demo plans say "catalog"; uploads record where the shelf life came from.
const shelfFromTable = (source?: string) => source === "catalog" || Boolean(source && (source.startsWith("category_shelf_life") || source.startsWith("approved_alias") || source.startsWith("owner")));
const shelfLabel = (source?: string) => source === "user_fallback_assumption" ? "유통기한 임시 입력" : shelfFromTable(source) ? "유통기한 표" : "유통기한 규칙 가정";
type Filter = "전체" | "판매 증가 대비 준비량" | "판매 증가 예상" | "폐기 예상" | "품절 예상";
const filters: Filter[] = ["전체", "판매 증가 대비 준비량", "판매 증가 예상", "폐기 예상", "품절 예상"];

function matches(item: Item, filter: Filter) {
  const path = item.simulation?.baseInventoryPath;
  if (filter === "전체") return true;
  if (filter === "판매 증가 대비 준비량") return Boolean(item.simulation);
  if (filter === "판매 증가 예상") return item.qBase > item.actualMean;
  if (filter === "폐기 예상") return Boolean(path && path[path.length - 1] > 0.5);
  if (filter === "품절 예상") return Boolean(path && path.length > 1 && path[path.length - 1] <= 0.5);
  return true;
}

export default function OrdersPage({ items, selected, onSelect, onProduct }: { items: Item[]; selected: string; onSelect: (id: string) => void; onProduct: () => void }) {
  const { label } = useDataset();
  const [filter, setFilter] = useState<Filter>("전체");
  const [query, setQuery] = useState("");
  const visible = items.filter((item) => matches(item, filter) && item.id.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const item = visible.find((entry) => entry.id === selected) || visible[0];
  return <><div className="spec-page-title"><small>{item?.decisionDate?.slice(5).replace("-", ".")} · {label}</small><h1>발주 상세</h1><p>{items.length}개 {label === "dunnhumby 과거 사례" ? "상품 분류" : "상품"}의 예상 판매량을 보고, 준비 재고가 계산된 상품은 실제 발주량을 입력해 확인할 수 있습니다.</p></div><div className="spec-selected-sticky">선택한 상품 <strong>{item?.id || "—"}</strong></div><div className="spec-filter-row"><input className="spec-order-search" type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="상품명 검색" aria-label="발주 상품 검색" /><div className="spec-chips">{filters.map((name) => <button key={name} className={filter === name ? "active" : ""} onClick={() => setFilter(name)}>{name} <span>{items.filter((entry) => matches(entry, name)).length}</span></button>)}</div></div><div className="spec-detail-layout"><section className="spec-card spec-table-card"><div className="spec-table-head spec-order-columns"><span>상품</span><span>계획 근거</span><span>처음 준비할 재고</span></div>{visible.map((entry) => <button key={entry.id} className={`spec-table-row spec-order-columns ${entry.id === item?.id ? "selected" : ""}`} onClick={() => onSelect(entry.id)}><span><strong><ProductIcon name={entry.id} />{entry.id}</strong><small>다음 날 예측 {number(entry.qBase)}개 · 과거 평균 판매 {number(entry.actualMean)}개</small></span><span><span className={`spec-badge spec-badge--${shelfFromTable(entry.simulation?.shelfLifeSource) ? "green" : "orange"}`}>{entry.qBase > entry.actualMean ? "판매 증가 예상" : shelfLabel(entry.simulation?.shelfLifeSource)}</span></span><b>{entry.simulation ? `${number(entry.simulation.initialStock)}개` : "—"}</b></button>)}{visible.length === 0 && <div className="spec-empty-state spec-table-empty">이 조건에 해당하는 품목이 없습니다.</div>}</section><OrderPlanner key={item?.id} item={item} onProduct={onProduct} /></div><p className="spec-fineprint">초기재고는 예측 수요와 판매 증가 대비 여유 재고를 더한 계획값입니다. 실제 발주 수량은 현재 보유 재고와 입고 예정량을 입력해 계산합니다.</p></>;
}
