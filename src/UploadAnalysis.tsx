import { useEffect, useRef, useState } from "react";
import SingsingCharacter from "./SingsingCharacter";
import ShelfLifeReview from "./ShelfLifeReview";
import ProductIcon from "./ProductIcon";
import UploadDiscountDecisions from "./UploadDiscountDecisions";
import { authHeaders } from "./auth";

type Field = "date" | "item" | "store" | "quantity" | "price" | "discount" | "traffic" | "path" | "commodity" | "stock" | "remaining_shelf_life";
type Preview = { uploadId: string; filename: string; columns: string[]; sample: Record<string, string>[]; mapping: Partial<Record<Field, string>>; unit: string; llmUsed: boolean; llmError: string | null; requiredMissing: string[] };
type Forecast = { store: string; item: string; displayItem?: string; targetDate: string; h: number; forecast: number };
type Analysis = { source: string; unit: string; nSeries: number; model?: { historyRows: number; trainingScope: string; forecastMethods?: { store: string; item: string; h: number; method: string }[] }; evaluation?: { days: number; rows: number; wape: number | null; baselineWape?: number | null; lightgbmWape?: number | null }; forecasts: Forecast[]; inventoryPlans?: { item: string; displayItem?: string; initialStock: number; expectedDemand: number; safetyStock: number; shelfLifeDays: number; shelfLifeSource: string; stockSource?: string; stockDate?: string; planStock?: number }[]; warnings: string[]; discount: null | { assumption: string; betaTable: { commodity: string; sub_commodity: string; final_beta: number | null; beta_source: string; n_obs?: number; n_discount?: number }[]; betaItems: { store: string; item: string; displayItem?: string; commodity: string; sub_commodity: string }[]; decisions: { store_id: string; product_id: string; displayItem?: string; current_inventory: number; remaining_shelf_life: number; q_base: number; final_beta: number | null; beta_source: string; recommended_discount_percent: number | null; expected_value: number | null; gain_vs_no_discount: number | null; stockout_risk_percent: number | null; value_by_discount: Record<string, number>; status: string; message: string }[] } };
type Job = { running: boolean; stage: string; error: string | null; log: string[]; result: Analysis | null; uploadId?: string };
const fields: [Field, string][] = [["date", "날짜 *"], ["item", "품목 ID *"], ["store", "매장 ID"], ["quantity", "판매값 *"], ["price", "개당 가격"], ["discount", "할인"], ["traffic", "방문량"], ["path", "분류 경로"], ["commodity", "품목 분류"], ["stock", "현재 재고"], ["remaining_shelf_life", "남은 유통기한(일)"]];
const uploadLimitMb = import.meta.env.VITE_APP_HOSTED === "1" ? 5 : 250;

export default function UploadAnalysis({ onComplete, compact = false, onOpenDashboard }: { onComplete?: () => void; compact?: boolean; onOpenDashboard?: () => void } = {}) {
  const wasRunning = useRef(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Partial<Record<Field, string>>>({});
  const [unit, setUnit] = useState("unknown");
  const [category, setCategory] = useState("PRODUCE");
  const [scale, setScale] = useState("");
  const [discountMode, setDiscountMode] = useState("rate");
  const [fillMissing, setFillMissing] = useState(false);
  const [fallbackShelfLifeDays, setFallbackShelfLifeDays] = useState("");
  const [loading, setLoading] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");

  useEffect(() => { void authHeaders().then((headers) => fetch("/api/upload/status", { headers }))
    .then(async (response) => { if (response.ok) setJob(await response.json()); }).catch(() => undefined); }, []);

  useEffect(() => {
    // Tell the dashboard to reload once a run this page started finishes.
    if (job?.running) wasRunning.current = true;
    else if (wasRunning.current && job?.stage === "complete") { wasRunning.current = false; onComplete?.(); }
  }, [job, onComplete]);

  useEffect(() => {
    if (!job?.running) return;
    const timer = setTimeout(async () => {
      try { const response = await fetch("/api/upload/status", { headers: await authHeaders() }); if (response.ok) setJob(await response.json()); }
      catch { setError("분석 서버 연결이 끊겼어요."); }
    }, 1800);
    return () => clearTimeout(timer);
  }, [job]);

  async function inspect(file?: File) {
    if (!file) return;
    if (file.size > uploadLimitMb * 1024 * 1024) { setError(`한 파일은 ${uploadLimitMb} MB 이하여야 합니다.`); return; }
    setError(""); setLoading(true); setPreview(null); setJob(null);
    try {
      const response = await fetch("/api/upload/preview", { method: "POST", headers: { ...await authHeaders(), "X-File-Name": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" }, body: file });
      const value = await response.json();
      if (!response.ok) throw new Error(value.error || "파일을 분석하지 못했어요.");
      const next = value as Preview;
      setPreview(next); setMapping(next.mapping); setUnit(next.unit);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "파일을 분석하지 못했어요."); }
    finally { setLoading(false); }
  }

  async function run() {
    if (!preview) return;
    setError("");
    if (!mapping.date || !mapping.item || !mapping.quantity) return setError("날짜·품목·판매값 컬럼을 확인해 주세요.");
    if (unit === "unknown") return setError("판매값의 단위를 확인해 주세요.");
    if (unit === "normalized" && !(Number(scale) > 0)) return setError("정규화 값을 원래 개수로 되돌릴 배율이 필요해요.");
    if (unit === "revenue" && !mapping.price) return setError("매출액을 수량으로 바꾸려면 개당 가격 컬럼이 필요해요.");
    setLoading(true);
    try {
      const response = await fetch("/api/upload/run", { method: "POST", headers: { ...await authHeaders(), "Content-Type": "application/json" }, body: JSON.stringify({ uploadId: preview.uploadId, mapping, unit, inverseScale: scale, category, discountMode, fillMissingDays: fillMissing, fallbackShelfLifeDays: fallbackShelfLifeDays ? Number(fallbackShelfLifeDays) : null }) });
      const value = await response.json();
      if (!response.ok) throw new Error(value.error || "분석을 시작하지 못했어요.");
      setJob({ running: true, stage: "starting", error: null, log: [], result: null, uploadId: preview.uploadId });
    } catch (cause) { setError(cause instanceof Error ? cause.message : "분석을 시작하지 못했어요."); }
    finally { setLoading(false); }
  }

  const h1 = job?.result?.forecasts.filter((row) => row.h === 1) || [];
  return <section className="panel new-upload"><div className="panel-title"><div><span className="overline">내 매장 판매 자료</span><h2>판매 파일로 발주·할인 살펴보기</h2></div></div><p className="new-upload__intro">판매 파일을 올리고 날짜·상품·판매량 열을 확인하세요. 이 매장의 판매 기록을 바탕으로 예상 판매량과 준비할 재고를 계산합니다. 상품명과 유통기한이 맞지 않으면 직접 확인할 수 있습니다.</p>
    <div className="drop-zone" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); void inspect(event.dataTransfer.files[0]); }}><SingsingCharacter variant="thinking" /><strong>판매 파일을 여기에 놓으세요 (CSV·엑셀·Parquet)</strong><p>최대 {uploadLimitMb} MB · 판매 기록 36일 이상 필요 · 한 번에 판매량 상위 15개 상품을 확인합니다.</p><input ref={fileInput} type="file" accept=".csv,.xlsx,.parquet" hidden onChange={(event) => void inspect(event.target.files?.[0])} /><button className="outline-btn" onClick={() => fileInput.current?.click()} disabled={loading || job?.running}>파일 선택</button></div>
    {loading && <p className="new-upload__loading">파일·컬럼을 확인하고 있어요…</p>}{error && <p className="new-upload__error" role="alert">{error}</p>}
    {preview && <div className="mapping-review"><div className="mapping-review__header"><div><span className="overline">파일 열 확인</span><h3>{preview.filename}</h3><p>{preview.llmUsed ? "파일 열을 자동으로 연결했어요." : "파일 열을 자동으로 연결했어요."} 실행 전에 직접 확인해 주세요.</p>{preview.llmError && <p className="new-upload__error">자동 연결 오류: {preview.llmError}. 규칙 매핑을 표시합니다.</p>}</div><span className="mapping-review__count">{preview.columns.length}개 컬럼</span></div><div className="mapping-grid">{fields.map(([field, label]) => <label key={field}>{label}<select value={mapping[field] || ""} onChange={(event) => setMapping({ ...mapping, [field]: event.target.value || undefined })}><option value="">선택하지 않음</option>{preview.columns.map((column) => <option key={column} value={column}>{column}</option>)}</select></label>)}</div><div className="mapping-options"><label>판매값은 무엇인가요?<select value={unit} onChange={(event) => setUnit(event.target.value)}><option value="unknown">확인 필요</option><option value="quantity">실제 판매 개수</option><option value="normalized">정규화된 값</option><option value="revenue">매출액</option></select></label><label>상품 종류<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="PRODUCE">신선식품</option><option value="DAIRY">유제품</option><option value="DAIRY DELI">유제품·델리</option></select></label>{unit === "normalized" && <label>원래 개수로 복원할 배율<input type="number" min="0.000001" step="any" value={scale} onChange={(event) => setScale(event.target.value)} placeholder="예: 100" /></label>}{mapping.discount && <label>할인 컬럼 뜻<select value={discountMode} onChange={(event) => setDiscountMode(event.target.value)}><option value="rate">0~1 할인율</option><option value="percent">0~100 할인 퍼센트</option><option value="multiplier">1이 정가인 가격 배수</option></select></label>}</div><label className="spec-fallback-life">유통기한을 찾지 못한 상품에 적용할 임시 일수 (선택)<input type="number" min="1" max="90" step="1" value={fallbackShelfLifeDays} onChange={(event) => setFallbackShelfLifeDays(event.target.value)} placeholder="예: 5일" /></label><label className="mapping-check"><input type="checkbox" checked={fillMissing} onChange={(event) => setFillMissing(event.target.checked)} /> 비어 있는 날짜를 판매 0일로 채우기</label><p className="footnote">임시 유통기한을 입력하지 않으면 해당 상품은 예상 판매량만 보여줍니다. 재고와 할인 계산에는 실제 상품 표시·납품 정보를 확인한 유통기한을 쓰세요.</p><ShelfLifeReview key={`${preview.uploadId}:${mapping.item || ""}`} scope="upload" uploadId={preview.uploadId} itemColumn={mapping.item} /><button className="primary-btn" onClick={() => void run()} disabled={loading || job?.running}>이 내용으로 분석 시작 ↗</button></div>}
    {job && <div className="new-job"><SingsingCharacter variant={job.stage === "complete" ? "done" : "thinking"} /><div><span className="overline">분석 진행 상황</span><h3>{job.stage === "preprocessing" ? "판매 기록 정리 중" : job.stage === "forecast" ? "앞으로의 판매량 계산 중" : job.stage === "simulation" ? "재고와 할인 방법 비교 중" : job.stage === "complete" ? "분석 완료" : job.stage === "error" ? "분석 오류" : "준비 중"}</h3><p>이 계정의 누적 판매 이력으로 개인 모델을 학습합니다. 여러 예측 기간을 계산하므로 몇 분 걸릴 수 있어요.</p>{job.error && <p className="new-upload__error">{job.error}</p>}</div></div>}
    {job?.result && compact && <div className="new-result new-result--compact"><h3>분석 완료</h3><p>{job.result.nSeries}개 상품의 1~7일 예측, 준비 재고, 할인 결과를 만들었습니다. 결과는 홈·발주 상세·할인 상세·상품 상세·예측 정확도 메뉴에서 확인할 수 있어요.</p>{onOpenDashboard && <button className="spec-solid" onClick={onOpenDashboard}>내 매장 대시보드 보기</button>}</div>}{job?.result && !compact && <div className="new-result"><h3>업로드 데이터 예측 결과</h3><p>{job.result.nSeries}개 매장·상품 조합 · 1~7일 뒤 · {job.result.unit} · 내 계정 누적 이력 {job.result.model?.historyRows ?? "—"}행</p>{job.result.evaluation && <p className="footnote">마지막 {job.result.evaluation.days}일 검증 오차율: {job.result.evaluation.wape == null ? "계산 불가" : `${job.result.evaluation.wape}%`} · 최근 7일 평균 {job.result.evaluation.baselineWape ?? "—"}% · 개인 LightGBM {job.result.evaluation.lightgbmWape ?? "—"}%. 상품별로 앞선 검증에서 오차가 낮은 방법을 선택했습니다. 미래 정확도를 보장하는 수치는 아닙니다.</p>}<div className="table-scroll"><table><thead><tr><th>매장 / 품목</th><th>내일 날짜</th><th>예상 판매</th></tr></thead><tbody>{h1.map((row) => <tr key={`${row.store}-${row.item}`}><td><ProductIcon name={row.displayItem || row.item} />{row.store} / {row.displayItem || row.item}</td><td>{row.targetDate}</td><td><strong>{row.forecast.toLocaleString("ko-KR", { maximumFractionDigits: 2 })} {job.result?.unit}</strong></td></tr>)}</tbody></table></div>{Boolean(job.result.inventoryPlans?.length) && <><h3>판매 증가에 대비할 시작 재고</h3><div className="table-scroll"><table><thead><tr><th>상품</th><th>유통기한</th><th>예상 수요</th><th>여유분</th><th>현재 재고</th></tr></thead><tbody>{job.result.inventoryPlans?.map((plan) => <tr key={plan.item}><td><ProductIcon name={plan.displayItem || plan.item} />{plan.displayItem || plan.item}</td><td>{plan.shelfLifeDays}일 · {plan.shelfLifeSource === "user_fallback_assumption" ? "임시 입력" : plan.shelfLifeSource === "owner_entered_days" ? "직접 입력" : "표 매핑"}</td><td>{plan.expectedDemand.toFixed(1)}개</td><td>{plan.safetyStock.toFixed(1)}개</td><td><strong>{plan.initialStock}개</strong>{plan.stockSource === "uploaded_stock" ? <small> 업로드({plan.stockDate}) · 준비 목표 {plan.planStock}개</small> : <small> 준비 목표(재고 열 없음)</small>}</td></tr>)}</tbody></table></div></>}{job.result.warnings.map((warning) => <p className="footnote" key={warning}>• {warning}</p>)}<UploadDiscountDecisions uploadId={job.uploadId || preview?.uploadId || ""} analysis={job.result} /></div>}
    {Boolean(job?.log.length) && <details className="new-upload__log"><summary>실행 로그 보기</summary><pre>{job?.log.filter((line) => !/Warning|mlefit|llf =/.test(line)).slice(-20).join("\n")}</pre></details>}
  </section>;
}
