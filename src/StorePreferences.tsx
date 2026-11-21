import { useEffect, useState } from "react";
import { authHeaders } from "./auth";

type Preferences = { configured: boolean; disposalCostRate: number };
const choices = [{ rate: 0, label: "0%", detail: "별도 폐기 처리비를 반영하지 않음" }, { rate: 0.02, label: "2%", detail: "폐기 1개당 정가의 2%" }, { rate: 0.05, label: "5%", detail: "기본값 · 폐기 1개당 정가의 5%" }, { rate: 0.10, label: "10%", detail: "폐기 1개당 정가의 10%" }];

export default function StorePreferences() {
  const [value, setValue] = useState<Preferences | null>(null);
  const [rate, setRate] = useState(0.05);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => { void authHeaders().then((headers) => fetch("/api/preferences", { headers }))
    .then(async (response) => { const body = await response.json(); if (!response.ok) throw new Error(body.error || "설정을 불러오지 못했습니다."); setValue(body); setRate(body.disposalCostRate); setEditing(!body.configured); })
    .catch((error: Error) => setMessage(error.message)); }, []);
  async function save() {
    setBusy(true); setMessage("");
    try {
      const response = await fetch("/api/preferences", { method: "POST", headers: { ...await authHeaders(), "Content-Type": "application/json" }, body: JSON.stringify({ disposalCostRate: rate }) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error || "설정을 저장하지 못했습니다.");
      setValue(body); setEditing(false); setMessage("매장 설정을 저장했습니다. 다음 할인 계산부터 적용됩니다.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "설정을 저장하지 못했습니다."); }
    finally { setBusy(false); }
  }
  return <section className="spec-card store-preferences"><div className="spec-section-heading"><div><h2>{value?.configured ? "내 매장 폐기비용 설정" : "처음 시작할 때 정할 값"}</h2><p>판매가 아닌 폐기 처리에 드는 추가 비용을 정가 대비 비율로 고릅니다. 원화 금액을 입력할 필요는 없습니다.</p></div>{value?.configured && !editing && <button className="spec-link" onClick={() => setEditing(true)}>변경하기</button>}</div>
    {editing ? <><div className="store-preferences__choices">{choices.map((choice) => <label key={choice.rate} className={rate === choice.rate ? "selected" : ""}><input type="radio" name="disposal-cost" checked={rate === choice.rate} onChange={() => setRate(choice.rate)} /><strong>{choice.label}</strong><span>{choice.detail}</span></label>)}</div><p className="spec-fineprint">예: 정가가 1로 정규화된 계산에서 5%를 고르면 폐기 1개당 비용은 0.05입니다. 이는 상품 매입 원가와 별개의 처리비 가정입니다.</p><button className="spec-solid" onClick={() => void save()} disabled={busy}>{busy ? "저장 중…" : "이 값으로 시작하기"}</button></> : value && <p className="store-preferences__saved">현재 선택: 정가의 {(value.disposalCostRate * 100).toFixed(0)}% · 할인 계산에 적용</p>}
    {message && <p role="status" className="spec-fineprint">{message}</p>}</section>;
}
