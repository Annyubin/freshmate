import { useEffect, useState } from "react";
import type { DynamicDiscount, Item, Policy } from "./SpecDashboard";
import ProductIcon from "./ProductIcon";
import { useDataset } from "./datasetMode";
import { cleanDiscountMessage, discountRows, DISCOUNT_BASIS } from "./discountView";

const fmt = (value?: number | null, digits = 1) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const policyName = (name: string) => name === "No Discount" ? "정가 유지" : name.includes("1.5") ? "할인하면 판매가 많이 늘어난다고 가정" : "할인하면 판매가 조금 늘어난다고 가정";
const betaSource = (source?: string) => ({ sub_direct: "이 상품의 과거 할인 기록", empirical_bayes: "이 상품과 비슷한 상품의 과거 할인 기록", commodity: "같은 분류 상품의 과거 할인 기록", unavailable: "할인 기록 부족" }[source || ""] || "할인 기록 부족");

function PolicyComparison({ policies }: { policies: Policy[] }) {
  const baseline = policies.find((row) => row.name === "No Discount");
  const bestProfit = Math.max(...policies.map((row) => row.profit));
  const winners = policies.filter((row) => Math.abs(row.profit - bestProfit) < 1e-6);
  return <div className="discount-legacy-content">
    <p>아래는 상품별 가격 반응도를 추정한 결과가 아닙니다. 판매가 늘어나는 정도를 두 가지로 정해 놓고 비교한 과거 모의 실험입니다.</p>
    <div className="discount-best-summary"><small>이 가정에서 비교값이 가장 높은 방법</small><strong>{winners.map((row) => policyName(row.name)).join(" · ")}</strong><span>{winners.length === 1 ? `모의 기간 평균 할인 ${fmt(winners[0].discount)}%` : "비교값이 같은 방법이 여러 개입니다."}</span><p>기간 평균 할인율은 선택한 날짜의 추천 할인율이 아닙니다.</p></div>
    <div className="discount-comparison">{policies.map((row) => <div key={row.name} className={`discount-comparison__row ${winners.includes(row) ? "discount-comparison__row--best" : ""}`}><strong>{policyName(row.name)}</strong><span>모의 기간 평균 할인 {fmt(row.discount)}%</span><span>비교값 {fmt(row.profit, 2)}{baseline && row.name !== baseline.name ? ` · 정가 유지보다 ${fmt(row.profit - baseline.profit, 2)} 높음` : ""}</span><span>모의 예상 폐기량 {fmt(row.waste)}개</span></div>)}</div>
  </div>;
}

export type RecalculateInputs = { stock: number; life: number; price: number };

export default function DiscountsPage({ items, selected, onSelect, onProduct, loading = false, onRecalculate }: {
  items: Item[]; selected: string; onSelect: (id: string) => void; onProduct: (id: string) => void; loading?: boolean;
  onRecalculate?: (item: Item, inputs: RecalculateInputs) => Promise<DynamicDiscount>;
}) {
  const { mode, label } = useDataset();
  const [manual, setManual] = useState<Record<string, DynamicDiscount>>({});
  const [inputs, setInputs] = useState({ stock: "", life: "", price: "" });
  const [recalcError, setRecalcError] = useState("");
  const [recalculating, setRecalculating] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "compared" | "history">("all");
  const [limit, setLimit] = useState(40);
  const [lookup, setLookup] = useState<{ key: string; result: DynamicDiscount | null; message: string } | null>(null);
  const [looking, setLooking] = useState(false);
  const hasCalculatedResults = items.some((entry) => entry.dynamicDiscount);
  const available = items.filter((entry) => entry.dynamicDiscount?.status === "ok" || (!hasCalculatedResults && entry.simulation));
  const visible = available.filter((entry) => entry.id.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()) &&
    (filter === "all" || filter === "compared" && entry.policies.length > 0 || filter === "history" && entry.dynamicDiscount?.status === "ok"));
  const item = visible.find((entry) => entry.id === selected) || visible[0];
  const key = `${item?.decisionDate || ""}/${item?.id || ""}`;

  useEffect(() => {
    if (mode !== "demo" || !item || item.dynamicDiscount || !item.simulation) { setLooking(false); return; }
    let cancelled = false;
    setLooking(true);
    void fetch(`/api/pilot/item-discount?date=${encodeURIComponent(item.decisionDate || "")}&item=${encodeURIComponent(item.id)}`)
      .then(async (response) => { const value = await response.json(); if (!response.ok) throw new Error(value.error || "할인율을 계산하지 못했습니다."); return value; })
      .then((value: { dynamicDiscount: DynamicDiscount | null; message: string }) => { if (!cancelled) setLookup({ key, result: value.dynamicDiscount, message: value.message }); })
      .catch((error: Error) => { if (!cancelled) setLookup({ key, result: null, message: error.message }); })
      .finally(() => { if (!cancelled) setLooking(false); });
    return () => { cancelled = true; };
  }, [item?.id, item?.decisionDate, item?.dynamicDiscount, item?.simulation, key]);

  const result = (item && manual[item.id]) || item?.dynamicDiscount || (lookup?.key === key ? lookup.result : null);
  async function recalculate() {
    if (!item || !onRecalculate) return;
    const stock = Number(inputs.stock), life = Number(inputs.life), price = Number(inputs.price);
    if (inputs.stock === "" || inputs.life === "" || inputs.price === "") { setRecalcError("현재 재고·남은 유통기한·정가를 모두 입력해 주세요."); return; }
    setRecalcError(""); setRecalculating(true);
    try { const value = await onRecalculate(item, { stock, life, price }); setManual((current) => ({ ...current, [item.id]: value })); }
    catch (error) { setRecalcError(error instanceof Error ? error.message : "할인 계산에 실패했습니다."); }
    finally { setRecalculating(false); }
  }
  const pending = !result && (loading || looking || Boolean(item?.simulation && lookup?.key !== key));
  const rows = discountRows(result as Parameters<typeof discountRows>[0]);
  const rate = result?.status === "ok" ? result.recommended_discount_percent : null;
  const resultMessage = lookup?.key === key ? lookup.message : "과거 할인 기록이 부족하거나 이 날짜의 재고 계획이 없습니다.";

  return <><div className="spec-page-title"><small>{item?.decisionDate || items[0]?.decisionDate} · {label}</small><h1>할인 상세</h1><p>{mode === "user" ? "상품을 고르면 내 매장 할인 기록으로 0~30% 중 계산한 할인율을 보여줍니다. 기본 결과는 준비 목표 재고와 최근 가격 기준이고, 아래에서 지금 보유 재고·남은 유통기한·정가로 다시 계산할 수 있습니다." : "상품과 날짜를 고르면 과거 할인 기록을 바탕으로 0~30% 중 계산한 할인율을 보여줍니다. 재고는 실제 보유량이 아닌 모의 준비 재고입니다."}</p></div>
    <div className="spec-selected-sticky">선택한 상품 <strong>{item?.id || "—"}</strong></div>
    <div className="discount-toolbar"><input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(40); }} placeholder="상품명 검색" aria-label="할인 상품 검색" />{(mode === "user" ? [["all", `전체 ${available.length}`]] : [["all", `전체 ${available.length}`], ["compared", `과거 가정 실험 ${available.filter((entry) => entry.policies.length).length}`], ["history", `미리 계산된 결과 ${available.filter((entry) => entry.dynamicDiscount?.status === "ok").length}`]]).map(([value, label]) => <button key={value} className={filter === value ? "active" : ""} onClick={() => { setFilter(value as typeof filter); setLimit(40); }}>{label}</button>)}</div>
    <div className="spec-detail-layout"><div><section className="spec-card spec-table-card"><div className="spec-table-head discount-columns"><span>상품</span><span>내일 예상 판매</span><span>할인 결과</span></div>{visible.slice(0, limit).map((entry) => <button key={entry.id} className={`spec-table-row discount-columns ${entry.id === item?.id ? "selected" : ""}`} onClick={() => onSelect(entry.id)}><span><strong><ProductIcon name={entry.id} />{entry.id}</strong></span><span>{fmt(entry.qBase)}개</span><span><b>{entry.dynamicDiscount?.status === "ok" ? `${fmt(entry.dynamicDiscount.recommended_discount_percent, 0)}% 계산됨` : entry.dynamicDiscount ? "계산 근거 부족" : "상품 선택 후 계산"}</b></span></button>)}{visible.length === 0 && <div className="spec-empty-state">{loading ? "이 날짜의 할인 결과 불러오는 중…" : "검색 결과가 없습니다."}</div>}</section>{visible.length > limit && <button className="catalog-more" onClick={() => setLimit((value) => value + 40)}>상품 더 보기 ({visible.length - limit}개 남음)</button>}</div>
      <section className="spec-card spec-side-detail spec-discount-detail"><small>선택한 상품</small><h2><ProductIcon name={item?.id} />{item?.id || "—"}</h2>{item ? <><p>내일 예상 판매 {fmt(item.qBase)}개 · {mode === "user" ? "준비 목표" : "모의 준비 재고"} {fmt(item.simulation?.initialStock, 0)}개</p><div className="discount-today-result"><small>{mode === "user" ? (item && manual[item.id] ? "입력한 내 매장 상황 기준 추천 할인율" : "준비 목표·최근 가격 기준 추천 할인율") : "선택한 날짜의 모의 추천 할인율"}</small><strong>{rate != null ? `${fmt(rate, 0)}%${rate === 0 ? " · 정가 유지" : ""}` : pending ? "계산 중…" : "계산 근거 부족"}</strong><p>{rate != null ? `${betaSource(result?.beta_source)}을 참고해 0·5·10·15·20·30%를 비교했습니다.` : pending ? "상품의 과거 할인 기록을 확인하고 있습니다." : result?.status === "beta_unavailable" ? "과거 기록에서 믿을 만한 할인 반응을 계산하지 못했습니다." : cleanDiscountMessage(result?.message) || resultMessage}</p></div>
        {rows.length > 0 && <><p className="spec-fineprint">{rate === 0 ? "과거 거래에서 관측된 판매 증가만으로는 할인 손실을 메우지 못해 정가 유지가 선택됐습니다." : "선택한 할인율에서 모의 결과가 가장 유리합니다."}</p><h3>할인율별 비교</h3><div className="discount-comparison">{rows.map((row) => <div className="discount-comparison__row" key={row.rate}><strong>{row.rate} 할인{rate != null && row.percent === rate ? " · 선택" : ""}</strong><span>{row.percent === 0 ? "기준 (정가 유지)" : `정가 유지 대비 ${row.diff != null && row.diff > 0 ? "+" : ""}${fmt(row.diff, mode === "user" ? 0 : 2)}${mode === "user" ? "원" : ""}${row.diffPercent != null ? ` (${row.diffPercent > 0 ? "+" : ""}${fmt(row.diffPercent, 1)}%)` : ""}`}</span></div>)}</div><p className="spec-fineprint">판매가 없던 날의 할인율은 확인할 수 없어 직전에 관측된 할인율을 사용했습니다. {DISCOUNT_BASIS}{mode === "demo" ? " 데모는 정가를 1로 놓은 상대값입니다." : ""}</p></>}
        {item.policies.length > 0 && <details className="discount-legacy"><summary>예전 가정 실험 보기 · 추천 할인율과 별개</summary><PolicyComparison policies={item.policies} /></details>}
        {onRecalculate && <div className="discount-recalc"><h3>내 매장 상황으로 다시 계산</h3><p className="spec-fineprint">지금 보유한 재고, 남은 유통기한, 정가를 넣으면 같은 β로 할인율을 다시 계산합니다.</p><div className="discount-recalc__inputs"><label>현재 재고(개)<input type="number" min="0" value={inputs.stock} onChange={(event) => setInputs({ ...inputs, stock: event.target.value })} placeholder={`준비 목표 ${fmt(item.simulation?.initialStock, 0)}`} /></label><label>남은 유통기한(일)<input type="number" min="1" value={inputs.life} onChange={(event) => setInputs({ ...inputs, life: event.target.value })} placeholder={`${item.simulation?.shelfLifeDays ?? ""}`} /></label><label>정가(원)<input type="number" min="1" value={inputs.price} onChange={(event) => setInputs({ ...inputs, price: event.target.value })} placeholder="개당 가격" /></label></div><button className="spec-solid" disabled={recalculating} onClick={() => void recalculate()}>{recalculating ? "계산 중…" : "할인 결과 다시 계산"}</button>{recalcError && <p className="spec-error">{recalcError}</p>}</div>}
        <button className="spec-outline" onClick={() => onProduct(item.id)}>상품 상세 보기</button></> : <p>상품을 선택해 주세요.</p>}</section></div></>;
}
