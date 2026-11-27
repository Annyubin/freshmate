import { useState } from "react";
import ProductIcon from "./ProductIcon";
import { authHeaders } from "./auth";
import { cleanDiscountMessage, discountRows, DISCOUNT_BASIS } from "./discountView";

type Forecast = { store: string; item: string; displayItem?: string; targetDate: string; h: number; forecast: number };
type Plan = { item: string; initialStock: number; shelfLifeDays: number };
type Beta = { commodity: string; sub_commodity: string; final_beta: number | null; beta_source: string; n_obs?: number; n_discount?: number };
type Relation = { store: string; item: string; commodity: string; sub_commodity: string };
type Decision = { price?: number; cost_rate_assumption?: number; store_id: string; product_id: string; current_inventory: number; remaining_shelf_life: number; q_base: number; final_beta: number | null; beta_source: string; recommended_discount_percent: number | null; expected_value: number | null; gain_vs_no_discount: number | null; stockout_risk_percent: number | null; value_by_discount: Record<string, number>; status: string; message: string; input_source?: string };
type Analysis = { forecasts: Forecast[]; inventoryPlans?: Plan[]; discount?: null | { betaTable: Beta[]; betaItems: Relation[]; decisions: Decision[]; assumption: string } };
type Inputs = { stock: string; life: string; price: string };
const fmt = (value?: number | null, digits = 2) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const sourceName = (source?: string) => ({ sub_direct: "해당 상품의 할인 기록", empirical_bayes: "비슷한 상품 기록도 함께 사용", commodity: "같은 분류의 할인 기록", unavailable: "할인 기록 부족" }[source || ""] || "할인 기록 부족");

export default function UploadDiscountDecisions({ uploadId, analysis }: { uploadId: string; analysis: Analysis }) {
  const [inputs, setInputs] = useState<Record<string, Inputs>>({});
  const [results, setResults] = useState<Record<string, Decision>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const h1 = analysis.forecasts.filter((row) => row.h === 1);
  const discount = analysis.discount;
  if (!discount) return null;
  function setInput(key: string, name: keyof Inputs, value: string) {
    setInputs((current) => ({ ...current, [key]: { ...(current[key] || { stock: "", life: "", price: "" }), [name]: value } }));
  }
  async function calculate(row: Forecast) {
    const key = `${row.store}/${row.item}`;
    const values = inputs[key];
    if (!values || values.stock === "" || values.life === "" || values.price === "") {
      setErrors((current) => ({ ...current, [key]: "현재 재고·남은 유통기한·정가를 입력해 주세요." }));
      return;
    }
    setBusy(key);
    setErrors((current) => ({ ...current, [key]: "" }));
    try {
      const response = await fetch("/api/upload/discount", { method: "POST", headers: { ...await authHeaders(), "Content-Type": "application/json" },
        body: JSON.stringify({ uploadId, store: row.store, item: row.item,
          currentInventory: Number(values.stock), remainingShelfLifeDays: Number(values.life), price: Number(values.price) }) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error || "할인 계산에 실패했습니다.");
      setResults((current) => ({ ...current, [key]: body.decision }));
    } catch (error) {
      setErrors((current) => ({ ...current, [key]: error instanceof Error ? error.message : "할인 계산에 실패했습니다." }));
    } finally { setBusy(""); }
  }
  return <section className="spec-card spec-upload-discount"><h3>내 상품 할인 검토</h3><p>과거 할인 기록으로 계산한 결과입니다. 실제 보유 재고·남은 유통기한·정가를 입력하면 내 매장 상황에 맞춰 다시 계산합니다.</p>
    {h1.map((row) => { const key = `${row.store}/${row.item}`; const relation = discount.betaItems.find((item) => item.store === row.store && item.item === row.item); const beta = discount.betaTable.find((entry) => entry.commodity === relation?.commodity && entry.sub_commodity === relation?.sub_commodity); const plan = analysis.inventoryPlans?.find((entry) => entry.item === `${row.store} / ${row.item}`); const decision = results[key] || discount.decisions?.find((entry) => entry.store_id === row.store && entry.product_id === row.item); const value = inputs[key] || { stock: "", life: "", price: "" }; return <div className="spec-upload-discount__item" key={key}><h4><ProductIcon name={row.displayItem || row.item} />{row.store} / {row.displayItem || row.item}</h4><p>할인 전 예상 판매량 {fmt(row.forecast)}개 · 할인 때 판매 변화 {fmt(beta?.final_beta, 3)} · {sourceName(beta?.beta_source)} · 판매 기록 {fmt(beta?.n_obs, 0)}일 / 할인 기록 {fmt(beta?.n_discount, 0)}일</p><div className="spec-upload-discount__inputs"><label>현재 보유 재고<input type="number" min="0" step="1" value={value.stock} onChange={(event) => setInput(key, "stock", event.target.value)} placeholder={plan ? `준비 목표 ${plan.initialStock}개` : "실제 개수"} /></label><label>남은 유통기한<input type="number" min="1" max="90" step="1" value={value.life} onChange={(event) => setInput(key, "life", event.target.value)} placeholder={plan ? `새 상품 기준 ${plan.shelfLifeDays}일` : "남은 일수"} /></label><label>정가<input type="number" min="0.01" step="any" value={value.price} onChange={(event) => setInput(key, "price", event.target.value)} placeholder="개당 가격" /></label><button className="spec-solid" disabled={busy === key} onClick={() => void calculate(row)}>{busy === key ? "계산 중…" : "할인 결과 계산"}</button></div>{errors[key] && <p className="new-upload__error" role="alert">{errors[key]}</p>}{decision && <div className="spec-upload-discount__result"><p className="footnote">{decision.input_source === "manual_current_inputs" ? "실제 입력값 기준" : "준비 목표·최근 가격 기준 시나리오"} · 재고 {fmt(decision.current_inventory, 0)}개 · 남은 기간 {fmt(decision.remaining_shelf_life, 0)}일</p><strong>{decision.status === "ok" ? `계산 할인율 ${fmt(decision.recommended_discount_percent, 0)}%` : decision.message}</strong><p>정가 유지 대비 차이 {decision.gain_vs_no_discount != null && decision.gain_vs_no_discount > 0 ? "+" : ""}{fmt(decision.gain_vs_no_discount, 0)}원 · 시뮬레이션상 품절 가능성 {fmt(decision.stockout_risk_percent, 1)}%</p>{Object.keys(decision.value_by_discount || {}).length > 0 && <div className="table-scroll"><table><thead><tr><th>할인율</th><th>정가 유지 대비</th></tr></thead><tbody>{discountRows(decision).map((entry) => <tr key={entry.rate}><td>{entry.rate}</td><td>{entry.percent === 0 ? "기준" : `${entry.diff != null && entry.diff > 0 ? "+" : ""}${fmt(entry.diff, 0)}원${entry.diffPercent != null ? ` (${entry.diffPercent > 0 ? "+" : ""}${fmt(entry.diffPercent, 1)}%)` : ""}`}</td></tr>)}</tbody></table></div>}<p className="footnote">{cleanDiscountMessage(decision.message)} {DISCOUNT_BASIS}</p></div>}</div>; })}<p className="footnote">{discount.assumption}</p></section>;
}

