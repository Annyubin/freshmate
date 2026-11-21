import { useEffect, useRef, useState } from "react";
import SingsingCharacter from "./SingsingCharacter";
import ShelfLifeReview from "./ShelfLifeReview";
import ProductIcon from "./ProductIcon";
import UploadDiscountDecisions from "./UploadDiscountDecisions";
import { authHeaders } from "./auth";

type Field = "date" | "item" | "store" | "quantity" | "price" | "discount" | "traffic" | "path" | "commodity";
type Preview = { uploadId: string; filename: string; columns: string[]; sample: Record<string, string>[]; mapping: Partial<Record<Field, string>>; unit: string; llmUsed: boolean; llmError: string | null; requiredMissing: string[] };
type Forecast = { store: string; item: string; targetDate: string; h: number; forecast: number };
type Analysis = { source: string; unit: string; nSeries: number; model?: { historyRows: number; trainingScope: string; forecastMethods?: { store: string; item: string; h: number; method: string }[] }; evaluation?: { days: number; rows: number; wape: number | null; baselineWape?: number | null; lightgbmWape?: number | null }; forecasts: Forecast[]; inventoryPlans?: { item: string; initialStock: number; expectedDemand: number; safetyStock: number; shelfLifeDays: number; shelfLifeSource: string }[]; warnings: string[]; discount: null | { assumption: string; betaTable: { commodity: string; sub_commodity: string; final_beta: number | null; beta_source: string; n_obs?: number; n_discount?: number }[]; betaItems: { store: string; item: string; commodity: string; sub_commodity: string }[]; decisions: { store_id: string; product_id: string; current_inventory: number; remaining_shelf_life: number; q_base: number; final_beta: number | null; beta_source: string; recommended_discount_percent: number | null; expected_value: number | null; gain_vs_no_discount: number | null; stockout_risk_percent: number | null; value_by_discount: Record<string, number>; status: string; message: string }[] } };
type Job = { running: boolean; stage: string; error: string | null; log: string[]; result: Analysis | null; uploadId?: string };
const fields: [Field, string][] = [["date", "날짜 *"], ["item", "품목 ID *"], ["store", "매장 ID"], ["quantity", "판매값 *"], ["price", "개당 가격"], ["discount", "할인"], ["traffic", "방문량"], ["path", "분류 경로"], ["commodity", "품목 분류"]];
const uploadLimitMb = import.meta.env.VITE_APP_HOSTED === "1" ? 5 : 250;

export default function UploadAnalysis() {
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
  return <section className="panel new-upload"><div className="panel-title"><div><span className="overline">UPLOAD EXPERIMENT · LIGHTGBM</span><h2>내 데이터로 예측 시험하기</h2></div></div><p className="new-upload__intro">컬럼 이름이 달라도 싱싱도사가 Upstage 매핑을 제안하고, 직접 확인한 다음 산종설 모델의 25개 특징으로 변환합니다. 컬럼 제안에는 헤더와 자료형만 전달합니다. 유통기한 후보 제안을 누르면 선택한 상품명과 참고표의 품목·유통기한 정보만 LLM에 전달하며 판매 이력 행은 보내지 않습니다. 확인한 판매 이력은 이 계정의 이전 업로드와 합쳐집니다. 개인 모델은 이 계정의 매장 데이터만으로 학습하며, 다른 가게 자료나 dunnhumby 판매 이력은 학습에 섞이지 않습니다. 현재 한 계정은 한 매장 ID만 지원합니다.</p>
    <div className="drop-zone" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); void inspect(event.dataTransfer.files[0]); }}><SingsingCharacter variant="thinking" /><strong>CSV · XLSX · Parquet 파일을 놓으세요</strong><p>최대 {uploadLimitMb} MB · 최소 36일 이력 · 현재 한 번에 판매량 상위 5개 품목/매장 시계열을 분석해요.</p><input ref={fileInput} type="file" accept=".csv,.xlsx,.parquet" hidden onChange={(event) => void inspect(event.target.files?.[0])} /><button className="outline-btn" onClick={() => fileInput.current?.click()} disabled={loading || job?.running}>파일 선택</button></div>
    {loading && <p className="new-upload__loading">파일·컬럼을 확인하고 있어요…</p>}{error && <p className="new-upload__error" role="alert">{error}</p>}
    {preview && <div className="mapping-review"><div className="mapping-review__header"><div><span className="overline">REVIEW MAPPING</span><h3>{preview.filename}</h3><p>{preview.llmUsed ? "Upstage 제안과 규칙 매핑을 합쳤어요." : "규칙 기반으로 매핑했어요."} 실행 전에 직접 확인해 주세요.</p>{preview.llmError && <p className="new-upload__error">LLM 연결 오류: {preview.llmError}. 규칙 매핑을 표시합니다.</p>}</div><span className="mapping-review__count">{preview.columns.length}개 컬럼</span></div><div className="mapping-grid">{fields.map(([field, label]) => <label key={field}>{label}<select value={mapping[field] || ""} onChange={(event) => setMapping({ ...mapping, [field]: event.target.value || undefined })}><option value="">선택하지 않음</option>{preview.columns.map((column) => <option key={column} value={column}>{column}</option>)}</select></label>)}</div><div className="mapping-options"><label>판매값 단위<select value={unit} onChange={(event) => setUnit(event.target.value)}><option value="unknown">확인 필요</option><option value="quantity">실제 판매 개수</option><option value="normalized">정규화된 값</option><option value="revenue">매출액</option></select></label><label>품목 카테고리<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="PRODUCE">신선식품 · PRODUCE</option><option value="DAIRY">유제품 · DAIRY</option><option value="DAIRY DELI">유제품/델리 · DAIRY DELI</option></select></label>{unit === "normalized" && <label>원래 개수로 복원할 배율<input type="number" min="0.000001" step="any" value={scale} onChange={(event) => setScale(event.target.value)} placeholder="예: 100" /></label>}{mapping.discount && <label>할인 컬럼 뜻<select value={discountMode} onChange={(event) => setDiscountMode(event.target.value)}><option value="rate">0~1 할인율</option><option value="percent">0~100 할인 퍼센트</option><option value="multiplier">1이 정가인 가격 배수</option></select></label>}</div><label className="spec-fallback-life">유통기한이 매핑되지 않은 상품의 임시 유통기한 (선택)<input type="number" min="1" max="90" step="1" value={fallbackShelfLifeDays} onChange={(event) => setFallbackShelfLifeDays(event.target.value)} placeholder="예: 5일" /></label><label className="mapping-check"><input type="checkbox" checked={fillMissing} onChange={(event) => setFillMissing(event.target.checked)} /> 비어 있는 날짜를 판매 0일로 채우기</label><p className="footnote">정규화 배율을 모르면 실제 개수를 복원할 수 없어 예측·할인 분석을 시작하지 않습니다. 모델이 처음 본 카테고리나 매장 데이터에서는 정확도가 검증되지 않았습니다. 할인 실험은 상품 세부 분류 이름으로 유통기한 표를 찾고, 같은 이름의 값이 여러 개면 가장 짧은 유통기한을 사용합니다. 매칭되지 않으면 임시 유통기한을 입력한 경우에만 95% 초기재고·할인 실험을 계산하고, 입력하지 않으면 수요예측만 제공합니다.</p><ShelfLifeReview key={`${preview.uploadId}:${mapping.item || ""}`} scope="upload" uploadId={preview.uploadId} itemColumn={mapping.item} /><button className="primary-btn" onClick={() => void run()} disabled={loading || job?.running}>이 매핑으로 예측 시험하기 ↗</button></div>}
    {job && <div className="new-job"><SingsingCharacter variant={job.stage === "complete" ? "done" : "thinking"} /><div><span className="overline">ANALYSIS STATUS</span><h3>{job.stage === "preprocessing" ? "입력 특징 생성 중" : job.stage === "forecast" ? "산종설 모델 예측 중" : job.stage === "simulation" ? "SDP 시나리오 평가 중" : job.stage === "complete" ? "분석 완료" : job.stage === "error" ? "분석 오류" : "준비 중"}</h3><p>이 계정의 누적 판매 이력으로 개인 모델을 학습합니다. 여러 예측 기간을 계산하므로 몇 분 걸릴 수 있어요.</p>{job.error && <p className="new-upload__error">{job.error}</p>}</div></div>}
    {job?.result && <div className="new-result"><h3>업로드 데이터 예측 결과</h3><p>{job.result.nSeries}개 매장·상품 조합 · 1~7일 뒤 · {job.result.unit} · 내 계정 누적 이력 {job.result.model?.historyRows ?? "—"}행</p>{job.result.evaluation && <p className="footnote">마지막 {job.result.evaluation.days}일 검증 오차율: {job.result.evaluation.wape == null ? "계산 불가" : `${job.result.evaluation.wape}%`} · 최근 7일 평균 {job.result.evaluation.baselineWape ?? "—"}% · 개인 LightGBM {job.result.evaluation.lightgbmWape ?? "—"}%. 상품별로 앞선 검증에서 오차가 낮은 방법을 선택했습니다. 미래 정확도를 보장하는 수치는 아닙니다.</p>}<div className="table-scroll"><table><thead><tr><th>매장 / 품목</th><th>내일 날짜</th><th>예측 수요</th></tr></thead><tbody>{h1.map((row) => <tr key={`${row.store}-${row.item}`}><td><ProductIcon name={row.item} />{row.store} / {row.item}</td><td>{row.targetDate}</td><td><strong>{row.forecast.toLocaleString("ko-KR", { maximumFractionDigits: 2 })} {job.result?.unit}</strong></td></tr>)}</tbody></table></div>{Boolean(job.result.inventoryPlans?.length) && <><h3>95% 기준 준비 재고</h3><div className="table-scroll"><table><thead><tr><th>상품</th><th>유통기한</th><th>예상 수요</th><th>안전재고</th><th>초기재고</th></tr></thead><tbody>{job.result.inventoryPlans?.map((plan) => <tr key={plan.item}><td><ProductIcon name={plan.item} />{plan.item}</td><td>{plan.shelfLifeDays}일 · {plan.shelfLifeSource === "user_fallback_assumption" ? "임시 입력" : plan.shelfLifeSource === "owner_entered_days" ? "직접 입력" : "표 매핑"}</td><td>{plan.expectedDemand.toFixed(1)}개</td><td>{plan.safetyStock.toFixed(1)}개</td><td><strong>{plan.initialStock}개</strong></td></tr>)}</tbody></table></div></>}{job.result.warnings.map((warning) => <p className="footnote" key={warning}>• {warning}</p>)}<UploadDiscountDecisions uploadId={job.uploadId || preview?.uploadId || ""} analysis={job.result} /></div>}
    {Boolean(job?.log.length) && <details className="new-upload__log"><summary>실행 로그 보기</summary><pre>{job?.log.slice(-20).join("\n")}</pre></details>}
  </section>;
}
