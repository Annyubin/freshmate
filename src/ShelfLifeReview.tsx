import { useEffect, useState } from "react";
import { authHeaders } from "./auth";

type ReferenceRow = { excelRow: number; department: string; commodity: string; subcommodity: string; group: string; rawDays: number };
type CatalogEntry = { name: string; rawDays: number; rows: ReferenceRow[] };
type ReviewItem = { item: string; displayName: string; status: "exact" | "approved" | "missing"; rawDays: number | null; wholeDays: number | null; source: string; target: string | null };
type ReviewData = { items: ReviewItem[]; catalog: CatalogEntry[] };

export default function ShelfLifeReview({ scope, uploadId, itemColumn }: {
  scope: "demo" | "upload"; uploadId?: string; itemColumn?: string;
}) {
  const [data, setData] = useState<ReviewData | null>(null);
  const [item, setItem] = useState("");
  const [target, setTarget] = useState("");
  const [ownerDays, setOwnerDays] = useState("");
  const [reason, setReason] = useState("");
  const [alternatives, setAlternatives] = useState<CatalogEntry[]>([]);
  const [query, setQuery] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function post(path: string, body: Record<string, unknown>) {
    const response = await fetch(path, { method: "POST", headers: { ...await authHeaders(), "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const value = await response.json();
    if (!response.ok) throw new Error(value.error || "요청을 처리하지 못했어요.");
    return value;
  }

  async function load() {
    if (scope === "upload" && (!uploadId || !itemColumn)) return;
    setBusy(true); setError("");
    try {
      let value: ReviewData;
      if (scope === "demo") {
        const response = await fetch("/api/shelf-life/review");
        value = await response.json();
        if (!response.ok) throw new Error((value as ReviewData & { error?: string }).error || "목록을 읽지 못했어요.");
      } else {
        value = await post("/api/shelf-life/review", { uploadId, itemColumn });
      }
      const rank = { missing: 0, approved: 1, exact: 2 } as const;
      value.items = [...value.items].sort((a, b) => rank[a.status] - rank[b.status] || a.displayName.localeCompare(b.displayName));
      setData(value);
      const firstMissing = value.items.find((row) => row.status === "missing");
      setItem((current) => value.items.some((row) => row.item === current) ? current : firstMissing?.item || "");
      if (!value.items.some((row) => row.status === "missing")) setOnlyMissing(false);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "목록을 읽지 못했어요."); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    // 업로드 화면에서는 버튼 없이 바로 연결 결과를 보여준다.
    if (scope === "upload" && uploadId && itemColumn) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, uploadId, itemColumn]);

  async function suggest() {
    if (!item) return;
    setBusy(true); setError(""); setReason(""); setAlternatives([]);
    try {
      const value = await post("/api/shelf-life/suggest", { item });
      const choice = value.candidate as CatalogEntry | null;
      setTarget(choice?.name || "");
      setAlternatives(value.alternatives || []);
      setReason(choice ? `AI 후보입니다. 승인 전 확인해 주세요.${value.uncertain ? " 비슷한 품목이 여럿 있습니다." : ""}` : "AI가 확실한 후보를 찾지 못했습니다. 아래 목록에서 직접 선택해 주세요.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "LLM 제안을 받지 못했어요."); }
    finally { setBusy(false); }
  }

  async function approve() {
    if (!item || !target) return;
    setBusy(true); setError("");
    try {
      await post("/api/shelf-life/approve", { scope, item, target });
      setNotice(scope === "demo" ? "승인했어요. 위의 ‘사례 예측으로 할인 다시 계산’을 실행하면 결과에 반영돼요." : "승인했어요. 이 매핑으로 예측 시험하기를 실행하면 할인 분석에 반영돼요.");
      setReason(""); setAlternatives([]);
      await load();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "승인을 저장하지 못했어요."); }
    finally { setBusy(false); }
  }

  async function saveOwnerDays() {
    const days = Number(ownerDays);
    if (!item || !Number.isInteger(days) || days < 1 || days > 90) return setError("유통기한을 1~90일의 정수로 입력해 주세요.");
    setBusy(true); setError("");
    try {
      await post("/api/shelf-life/owner-days", { scope, item, days });
      setNotice("내 상품의 유통기한을 저장했어요. 이 매핑으로 예측 시험하기를 실행하면 재고·할인 분석에 적용돼요.");
      await load();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "유통기한을 저장하지 못했어요."); }
    finally { setBusy(false); }
  }

  async function revoke() {
    if (!item) return;
    setBusy(true); setError("");
    try {
      await post("/api/shelf-life/revoke", { scope, item });
      setTarget(""); setReason(""); setAlternatives([]);
      setNotice("승인을 취소했어요. 다음 분석부터 유통기한 매핑이 적용되지 않아요.");
      await load();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "승인을 취소하지 못했어요."); }
    finally { setBusy(false); }
  }

  const selected = data?.items.find((row) => row.item === item);
  const candidate = data?.catalog.find((row) => row.name === target);
  const visible = data?.items.filter((row) => (!onlyMissing || row.status === "missing") && row.displayName.toLocaleLowerCase().includes(query.toLocaleLowerCase())) || [];
  return <section className="shelf-review">
    <div className="shelf-review__heading"><div><span className="overline">SHELF LIFE REVIEW</span><h3>상품명과 유통기한 연결 확인</h3><p>정확히 일치하는 이름은 자동 적용해요. 다른 이름은 AI가 후보만 제안하고, 승인 전에는 할인 계산에 사용하지 않아요.</p></div><button type="button" className="outline-btn" disabled={busy || (scope === "upload" && !itemColumn)} onClick={() => void load()}>{data ? "다시 확인" : "매핑 목록 확인"}</button></div>
    {error && <p className="new-upload__error" role="alert">{error}</p>}{notice && <p className="shelf-review__notice">{notice}</p>}
    {data && <><div className={`shelf-review__summary${data.items.some((row) => row.status === "missing") ? " shelf-review__summary--warn" : ""}`}>{data.items.some((row) => row.status === "missing") ? `유통기한을 못 찾은 상품 ${data.items.filter((row) => row.status === "missing").length}개가 있어요. 아래에서 바로 일수를 넣거나 표의 품목을 골라 주세요.` : "모든 상품의 유통기한이 연결됐어요."} <small>전체 {data.items.length}개 · 이름 일치 {data.items.filter((row) => row.status === "exact").length}개 · 승인·직접 입력 {data.items.filter((row) => row.status === "approved").length}개</small></div><div className="shelf-review__filters"><input aria-label="상품명 검색" placeholder="상품명 검색" value={query} onChange={(event) => setQuery(event.target.value)} /><label><input type="checkbox" checked={onlyMissing} onChange={(event) => setOnlyMissing(event.target.checked)} /> 확인 필요한 품목만</label></div><div className="shelf-review__layout"><div className="shelf-review__items">{visible.slice(0, 80).map((row) => <button type="button" key={row.item} className={item === row.item ? "is-selected" : ""} onClick={() => { setItem(row.item); setTarget(row.target || ""); setOwnerDays(row.source === "owner_entered_days" ? String(row.wholeDays) : ""); setReason(""); setAlternatives([]); setNotice(""); }}><strong>{row.displayName}</strong><small className={row.status === "missing" ? "shelf-review__missing" : ""}>{row.status === "missing" ? "연결 필요" : row.status === "approved" ? `승인됨 · ${row.rawDays}일` : `이름 일치 · ${row.rawDays}일`}</small></button>)}{visible.length > 80 && <p>처음 80개를 표시해요. 상품명을 검색해 주세요.</p>}</div><div className="shelf-review__detail">{selected ? <><h4>{selected.displayName}</h4><p>현재 상태: {selected.status === "missing" ? selected.source === "approved_mapping_needs_review" ? "원본 유통기한이 바뀌어 재승인 필요" : "연결 없음" : selected.status === "approved" ? `${selected.source === "owner_entered_days" ? "내 상품에 직접 입력" : "승인된 연결"} · ${selected.rawDays}일` : `정확히 일치 · ${selected.rawDays}일`}</p>{selected.status === "approved" && <button type="button" className="text-btn" disabled={busy} onClick={() => void revoke()}>승인 취소</button>}{selected.status !== "exact" && <>{scope === "upload" && <div className="shelf-review__actions"><label>이 상품의 실제 유통기한 (일)<input type="number" min="1" max="90" step="1" value={ownerDays} onChange={(event) => setOwnerDays(event.target.value)} placeholder="예: 5" /></label><button type="button" className="outline-btn" disabled={busy} onClick={() => void saveOwnerDays()}>내 상품 값 저장</button></div>}<div className="shelf-review__actions"><button type="button" className="outline-btn" disabled={busy} onClick={() => void suggest()}>LLM 후보 제안</button><select aria-label="유통기한 표의 연결 후보" value={target} onChange={(event) => { setTarget(event.target.value); setReason(""); }}><option value="">유통기한 표에서 직접 선택</option>{data.catalog.map((entry) => <option key={entry.name} value={entry.name}>{entry.name} · {entry.rawDays}일</option>)}</select></div>{reason && <p className="shelf-review__reason">{reason}</p>}{alternatives.length > 0 && <div className="shelf-review__alternatives"><strong>같은 중분류의 다른 참고 행도 비교해 보세요</strong>{alternatives.map((entry) => <button type="button" key={entry.name} onClick={() => setTarget(entry.name)}>{entry.name} · {entry.rawDays}일</button>)}</div>}{candidate && <div className="shelf-review__candidate"><strong>선택한 후보: {candidate.name} · 최소 {candidate.rawDays}일</strong>{candidate.rows.map((row) => <small key={row.excelRow}>엑셀 {row.excelRow}행 · {row.department} / {row.commodity} / {row.subcommodity} · {row.rawDays}일</small>)}<p>이 상품에 적용할 값과 원본 행을 확인한 뒤 승인해 주세요.</p><button type="button" className="primary-btn" disabled={busy} onClick={() => void approve()}>이 연결 승인</button></div>}</>}</> : <p>왼쪽에서 품목을 선택해 주세요.</p>}</div></div></>}
  </section>;
}
