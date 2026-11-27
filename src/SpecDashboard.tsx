import { useEffect, useRef, useState } from "react";
import OrdersPage from "./OrdersPage";
import DiscountsPage from "./DiscountsPage";
import ProductDetail from "./ProductDetail";
import UploadAnalysis from "./UploadAnalysis";
import PilotPipelineTools from "./PilotPipelineTools";
import SnapshotImport from "./SnapshotImport";
import ChatPage from "./ChatPage";
import FloatingChat from "./FloatingChat";
import SingsingCharacter from "./SingsingCharacter";
import ProductIcon from "./ProductIcon";
import ProductCatalog from "./ProductCatalog";
import { productPhoto } from "./productAssets";
import { plainChatText } from "./chatText";
import { readChatStream } from "./chatStream";
import StorePreferences from "./StorePreferences";
import { authHeaders, type Session } from "./auth";
import { DatasetContext, type DatasetMode } from "./datasetMode";
import type { RecalculateInputs } from "./DiscountsPage";

type Daily = { day: number; date: string; forecast: number | null; actual: number };
export type Policy = { elasticity: number; name: string; profit: number; profitOnCost?: number; waste: number; stockout: number; discount: number };
export type DynamicDiscount = { price?: number; cost_rate_assumption?: number; q_base: number; q_by_day: number[]; current_inventory: number; remaining_shelf_life: number; final_beta: number | null; beta_source: string; recommended_discount_rate: number | null; recommended_discount_percent: number | null; expected_value: number | null; gain_vs_no_discount: number | null; value_by_discount: Record<string, number>; stockout_risk_percent: number | null; status: string; message: string };
export type Item = { id: string; category?: string; qBase: number; qByH?: number[]; quantiles?: { q50: number[]; q90: number[]; q95: number[] } | null; future?: { date: string; actual: number; holidayWindow: string }[] | null; decisionDate?: string; actualMean: number; sigma: number; wape: number | null; rmse: number; daily: Daily[]; policies: Policy[]; dynamicDiscount?: DynamicDiscount | null; discountEligible?: boolean; shelfLives?: number[]; simulation?: { initialStock: number; shelfLifeDays: number; shelfLifeSource: string; inventorySources: string[]; safetyStock: number; expectedDemand: number; baseInventoryPath: number[] | null; discountInventoryPath: number[] | null; discountedSales?: number | null; costRate: number } | null };
type Evaluation = { days: number; wape: number | null; baselineWape: number | null; lightgbmWape: number | null };
type DashboardData = { source: string; scope: string; items: Item[]; evaluation?: Evaluation | null };
type Page = "home" | "catalog" | "orders" | "discounts" | "product" | "accuracy" | "upload" | "chat";
type Message = { role: "user" | "assistant"; content: string };

const nav: [Page, string][] = [["home", "홈"], ["catalog", "전체 상품"], ["orders", "발주 상세"], ["discounts", "할인 상세"], ["product", "상품 상세"], ["accuracy", "예측 정확도"], ["upload", "내 데이터로 예측하기"]];
const number = (value?: number | null, digits = 0) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const dateLabel = (date?: string) => date ? date.slice(5).replace("-", ".") : "—";

function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) { return <section className={`spec-card ${className}`}>{children}</section>; }
function Heading({ title, action }: { title: string; action?: React.ReactNode }) { return <div className="spec-section-heading"><h2>{title}</h2>{action}</div>; }

function HomeOrderChart({ item }: { item?: Item }) {
  const plan = item?.simulation;
  const base = plan?.baseInventoryPath?.slice(0, 8) || [];
  if (!plan || !base.length) return <p className="spec-muted">이 날짜에는 준비 재고를 계산할 자료가 부족합니다.</p>;
  const receiptDay = Math.min(2, base.length - 1);
  const receipt = Math.max(0, plan.initialStock - base[receiptDay]);
  const replenished = base.map((value, index) => index >= receiptDay ? Math.min(plan.initialStock, value + receipt) : value);
  const x = (index: number) => 45 + index * 590 / Math.max(1, base.length - 1);
  const y = (value: number) => 180 - value / Math.max(1, plan.initialStock) * 135;
  const points = (values: number[]) => values.map((value, index) => `${x(index)},${y(value)}`).join(" ");
  return <div className="spec-inventory-flow"><svg viewBox="0 0 680 220" role="img" aria-label="판매 증가 대비 준비 재고과 2일 후 보충 입고 예시">
    {[45, 90, 135, 180].map((value) => <line key={value} x1="45" x2="635" y1={value} y2={value} stroke="#e6ece7" />)}
    <line x1="45" x2="635" y1={y(plan.safetyStock)} y2={y(plan.safetyStock)} stroke="#61796b" strokeDasharray="5 5" />
    <polyline points={points(base)} fill="none" stroke="#d26843" strokeWidth="2.5" strokeDasharray="4 4" />
    <polyline points={points(replenished)} fill="none" stroke="#177455" strokeWidth="3" />
    <circle cx={x(receiptDay)} cy={y(replenished[receiptDay])} r="4" fill="#177455" />
    <text x={x(receiptDay)} y={y(replenished[receiptDay]) - 9} textAnchor="middle" fill="#177455" fontSize="10">모의 입고</text>
    {base.map((_, index) => <text key={index} x={x(index)} y="207" textAnchor="middle" fill="#718577" fontSize="10">{index ? `${index}일 뒤` : "기준일"}</text>)}
  </svg><div className="spec-inventory-flow__legend"><span><i className="spec-key spec-key--green" />모의 입고 후 재고</span><span><i className="spec-key spec-key--orange" />입고 없는 경우</span><span>┄ 권장 안전재고선 {number(plan.safetyStock, 1)}개</span></div><p>실제 입고 정보가 없어 2일 후 계획 재고까지 보충하는 예시입니다.</p></div>;
}

function AccuracyChart({ item }: { item?: Item }) {
  const past = item?.daily.filter((row) => !item.decisionDate || row.date <= item.decisionDate).slice(-7) || [];
  const future = item?.qByH || [];
  const q90 = item?.quantiles?.q90 || [];
  const q95 = item?.quantiles?.q95 || [];
  const values = [...past.flatMap((row) => row.forecast == null ? [row.actual] : [row.forecast, row.actual]), ...future, ...q95];
  const max = Math.max(1, ...values) * 1.12;
  const x = (index: number) => 45 + index * 45;
  const y = (value: number) => 185 - value / max * 140;
  const line = (values: number[], offset = 0) => values.map((value, index) => `${x(index + offset)},${y(value)}`).join(" ");
  const band = future.length && q90.length === future.length && q95.length === future.length ? `${line(q95, 7)} ${[...q90].reverse().map((value, index) => `${x(6 + future.length - index)},${y(value)}`).join(" ")}` : "";
  return <svg viewBox="0 0 680 220" role="img" aria-label="지난 7일 예측과 실제 판매, 앞으로 7일 예측 구간">
    {[45, 115, 185].map((value) => <line key={value} x1="38" x2="640" y1={value} y2={value} stroke="#e5ebe6" />)}
    {band && <polygon points={band} fill="#cde8d9" />}
    <polyline points={past.flatMap((row, index) => row.forecast == null ? [] : [`${x(index)},${y(row.forecast)}`]).join(" ")} fill="none" stroke="#177455" strokeWidth="3" />
    <polyline points={line(past.map((row) => row.actual))} fill="none" stroke="#d46d2e" strokeWidth="2" />
    <polyline points={line(future, 7)} fill="none" stroke="#177455" strokeWidth="3" />
    <line x1={x(6.5)} x2={x(6.5)} y1="27" y2="190" stroke="#17251f" strokeWidth="2" />
    <text x={x(6.5)} y="21" textAnchor="middle" fill="#17251f" fontSize="11">기준일 {dateLabel(item?.decisionDate)}</text>
  </svg>;
}

export default function SpecDashboard({ onLogin, mode = "demo", session, onSignOut, onDemo }: {
  onLogin?: () => void; mode?: DatasetMode; session?: Session; onSignOut?: () => void; onDemo?: () => void;
}) {
  const userMode = mode === "user";
  const [uploadId, setUploadId] = useState<string | null>(null);
  const [data, setData] = useState<DashboardData | null>(null);
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [dateLoading, setDateLoading] = useState(false);
  const [discountLoading, setDiscountLoading] = useState(false);
  const dateRequest = useRef(0);
  const baseSnapshot = useRef<DashboardData | null>(null);
  const [page, setPage] = useState<Page>(userMode ? "upload" : "home");
  const [selected, setSelected] = useState("BANANAS");
  const [discountSelected, setDiscountSelected] = useState("CARROTS MINI PEELED");
  const [notice, setNotice] = useState("");
  const [messages, setMessages] = useState<Message[]>([{ role: "assistant", content: userMode ? "어서 오시오. 나는 싱싱도사요. 사장님 매장 자료로 분석한 결과만 보고 답하겠소." : "어서 오시오. 나는 싱싱도사요. 화면의 예측과 할인 결과가 궁금하면 물어보시오." }]);
  const [question, setQuestion] = useState("");
  const [answering, setAnswering] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatScope, setChatScope] = useState<"pilot" | "upload" | "user">(userMode ? "user" : "pilot");
  const [productQuery, setProductQuery] = useState("");
  const [productCategory, setProductCategory] = useState("전체");
  async function refreshDashboard() {
    if (userMode) {
      const response = await fetch("/api/upload/status", { headers: await authHeaders() });
      const status = await response.json();
      if (!response.ok) throw new Error(status.error || "내 분석 결과를 불러오지 못했어요.");
      const value: DashboardData = status.result?.dashboard || { source: "my_store_upload", scope: "user", items: [] };
      setUploadId(status.result?.dashboard ? status.uploadId : null);
      if (status.result && !status.result.dashboard) setNotice("예전 방식으로 분석한 결과예요. 데이터 올리기에서 다시 분석하면 대시보드가 채워집니다.");
      baseSnapshot.current = value;
      setData(value);
      if (value.items.length) setPage((current) => current === "upload" ? "home" : current);
      return value;
    }
    const response = await fetch(`/data/forecast-dashboard.json?time=${Date.now()}`);
    if (!response.ok) throw new Error("분석 결과를 불러오지 못했어요.");
    const value: DashboardData = await response.json();
    if (!Array.isArray(value.items)) throw new Error("분석 결과 형식이 올바르지 않아요.");
    baseSnapshot.current = value;
    setData(value);
    return value;
  }
  useEffect(() => { void refreshDashboard().then((value) => { setSelected(value.items.find((entry) => entry.simulation)?.id || value.items[0]?.id || "BANANAS"); setDiscountSelected(value.items.find((entry) => entry.dynamicDiscount)?.id || ""); }).catch((error: Error) => setNotice(error.message)); }, []);
  useEffect(() => { if (userMode) return; void fetch("/api/pilot/dates").then(async (response) => {
    if (!response.ok) throw new Error("선택 가능한 예측 날짜를 불러오지 못했어요.");
    const value: { dates: string[] } = await response.json();
    setAvailableDates(value.dates);
  }).catch((error: Error) => setNotice(error.message)); }, []);
  useEffect(() => { void fetch("/api/version").then(async (response) => {
    const version = response.ok ? await response.json() : null;
    if (version?.chatPersona !== "singsing" || version?.chatVersion !== 3 || version?.pipelineVersion !== 3) {
      setNotice("분석 서버 버전을 확인해 주세요. 로컬에서는 npm run dev를 다시 실행해야 합니다.");
    } else if (version?.chatConfigured === false) {
      setNotice("챗봇 API 키가 설정되지 않았습니다. 배포 환경의 UPSTAGE_API_KEY를 확인해 주세요.");
    }
  }).catch(() => setNotice("분석 서버 연결을 확인해 주세요.")); }, []);
  const items = data?.items || [];
  const visibleItems = items.filter((entry) => (productCategory === "전체" || (productCategory === "할인 비교" ? entry.policies.length > 0 : Boolean(entry.simulation))) && entry.id.toLocaleLowerCase().includes(productQuery.trim().toLocaleLowerCase()));
  const item = items.find((entry) => entry.id === selected) || items[0];
  const policy = item?.dynamicDiscount;
  const discountEvidence = policy?.beta_source === "sub_direct" ? "이 상품의 과거 할인 기록" : policy?.beta_source === "empirical_bayes" ? "이 상품과 같은 분류의 할인 기록" : policy?.beta_source === "commodity" ? "같은 분류 상품의 할인 기록" : "과거 할인 기록";
  const nextDate = item?.decisionDate || items[0]?.decisionDate;
  const dateIndex = availableDates.indexOf(nextDate || "");
  async function changeDate(date: string) {
    if (!date || date === nextDate || dateLoading) return;
    const request = ++dateRequest.current;
    setDateLoading(true);
    setDiscountLoading(false);
    if (date === baseSnapshot.current?.items[0]?.decisionDate) {
      setData(baseSnapshot.current);
      setDateLoading(false);
      return;
    }
    try {
      const response = await fetch(`/api/pilot/date?date=${encodeURIComponent(date)}`);
      const value = await response.json();
      if (!response.ok) throw new Error(value.error || "선택한 날짜의 결과를 불러오지 못했어요.");
      if (request !== dateRequest.current) return;
      setData(value);
      if (!value.items.some((entry: Item) => entry.id === selected)) setSelected(value.items[0]?.id || "");
      setDateLoading(false);
      setDiscountLoading(true);
      const discountResponse = await fetch(`/api/pilot/discount?date=${encodeURIComponent(date)}`);
      const discountValue: { error?: string; items: { id: string; dynamicDiscount: DynamicDiscount }[] } = await discountResponse.json();
      if (!discountResponse.ok) throw new Error(discountValue.error || "이 날짜의 할인 결과를 계산하지 못했어요.");
      if (request !== dateRequest.current) return;
      const byId = new Map(discountValue.items.map((entry) => [entry.id, entry.dynamicDiscount]));
      setData((current) => current?.items[0]?.decisionDate === date ? { ...current, items: current.items.map((entry) => ({ ...entry, dynamicDiscount: byId.get(entry.id) || null })) } : current);
      if (!discountValue.items.some((entry) => entry.id === discountSelected && entry.dynamicDiscount.status === "ok"))
        setDiscountSelected(discountValue.items.find((entry) => entry.dynamicDiscount.status === "ok")?.id || "");
    } catch (error) { setNotice(error instanceof Error ? error.message : "날짜별 결과를 불러오지 못했어요."); }
    finally { if (request === dateRequest.current) { setDateLoading(false); setDiscountLoading(false); } }
  }
  const futureHoliday = item?.future?.find((day) => day.holidayWindow);
  const recentSales = item?.daily.filter((row) => !item.decisionDate || row.date <= item.decisionDate).slice(-7) || [];
  const nextBalance = item?.simulation?.baseInventoryPath?.[1];
  const orderPriority = [...items].filter((entry) => entry.simulation).sort((a, b) => (b.qBase / Math.max(1, b.actualMean)) - (a.qBase / Math.max(1, a.actualMean))).slice(0, 3);
  const discountPriority = [...items].filter((entry) => entry.dynamicDiscount?.status === "ok").sort((a, b) => (a.dynamicDiscount?.remaining_shelf_life ?? 99) - (b.dynamicDiscount?.remaining_shelf_life ?? 99)).slice(0, 3);
  async function recalculateDiscount(target: Item, inputs: RecalculateInputs): Promise<DynamicDiscount> {
    if (!uploadId) throw new Error("분석한 업로드 정보가 없어요. 데이터를 다시 올려 분석해 주세요.");
    const response = await fetch("/api/upload/discount", { method: "POST", headers: { ...await authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ uploadId, store: (target as Item & { store?: string }).store || "all", item: target.id,
        currentInventory: inputs.stock, remainingShelfLifeDays: inputs.life, price: inputs.price }) });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || "할인 계산에 실패했습니다.");
    return body.decision as DynamicDiscount;
  }
  function go(next: Page) { setPage(next); window.scrollTo({ top: 0, behavior: "smooth" }); }
  async function sendQuestion(text = question) {
    const content = text.trim(); if (!content || answering) return;
    const next: Message[] = [...messages, { role: "user", content }]; setMessages([...next, { role: "assistant", content: "" }]); setQuestion(""); setAnswering(true);
    try { const response = await fetch("/api/chat/stream", { method: "POST", headers: { "Content-Type": "application/json", ...(userMode ? await authHeaders() : {}) }, body: JSON.stringify({ messages: next, context: { item: page === "discounts" ? discountSelected : selected, discountItem: discountSelected, decisionDate: nextDate, page, scope: userMode ? "user" : page === "chat" ? chatScope : "pilot" } }) }); const answer = await readChatStream(response, (partial) => setMessages([...next, { role: "assistant", content: plainChatText(partial) }])); setMessages([...next, { role: "assistant", content: plainChatText(answer) }]); }
    catch (error) { setMessages([...next, { role: "assistant", content: error instanceof Error ? error.message : "답변을 가져오지 못했소." }]); }
    finally { setAnswering(false); }
  }

  return <DatasetContext.Provider value={{ mode, label: userMode ? "내 매장 업로드 자료" : "dunnhumby 과거 사례" }}><div className="spec-app"><header className="spec-top"><div className="spec-top__brand"><button className="spec-brand-logo" onClick={() => go("home")} aria-label="싱싱비책 홈으로"><span className="spec-brand-logo__crop"><img src="/logo.png" alt="싱싱비책" /></span></button><span className="spec-date">{userMode ? `내 매장 분석 · 기준일 ${nextDate || "—"}` : `dunnhumby 데모 · 예측 기준일 ${nextDate || "—"}`}</span>{userMode && <div className="spec-account-bar">{session?.user.email && <span className="spec-account">{session.user.email}</span>}<button onClick={onDemo}>dunnhumby 데모</button><button onClick={onSignOut}>로그아웃</button></div>}</div><nav aria-label="주 메뉴">{nav.filter(([key]) => userMode ? key !== "catalog" : key !== "upload").map(([key, title]) => <button key={key} className={page === key ? "active" : ""} onClick={() => go(key)}>{userMode && key === "upload" ? "데이터 올리기" : title}</button>)}{!userMode && <button onClick={onLogin}>내 매장 로그인</button>}</nav></header>
    <main className="spec-main">
      {!userMode && page !== "upload" && page !== "chat" && <div className="spec-date-picker"><span>예측 기준일</span><button disabled={dateLoading || dateIndex <= 0} onClick={() => void changeDate(availableDates[dateIndex - 1])} aria-label="이전 예측 기준일">← 이전</button><select aria-label="예측 기준일 선택" value={dateIndex >= 0 ? nextDate : ""} disabled={dateLoading || !availableDates.length} onChange={(event) => void changeDate(event.target.value)}>{dateIndex < 0 && <option value="">날짜 불러오는 중</option>}{availableDates.map((date) => <option key={date} value={date}>{date}</option>)}</select><button disabled={dateLoading || dateIndex < 0 || dateIndex >= availableDates.length - 1} onClick={() => void changeDate(availableDates[dateIndex + 1])} aria-label="다음 예측 기준일">다음 →</button><small>{dateLoading ? "해당 날짜의 예측·발주 결과 불러오는 중…" : discountLoading ? "해당 날짜의 할인 결과 불러오는 중…" : `선택한 날 기준 앞으로 ${item?.qByH?.length || 0}일 예측 · 관측 기간 끝에서는 기간이 짧아집니다.`}</small></div>}
      {userMode && !items.length && page !== "upload" && page !== "chat" && <section className="spec-card spec-empty-analysis"><h2>아직 분석한 내 매장 자료가 없어요</h2><p>판매 파일을 올려 분석하면 이 화면이 내 매장 결과로 채워집니다.</p><button className="spec-solid" onClick={() => go("upload")}>데이터 올리기</button></section>}
      {page === "home" && (!userMode || items.length > 0) && <>
        <section className="spec-hero"><div><span>{userMode ? "MY STORE · 내 매장 분석" : "FRESH INSIGHTS · HISTORICAL PILOT"}</span><h1>안녕하세요, 사장님!<br /><em>오늘도 똑똑하게 준비해요.</em></h1><p>{userMode ? "올려 주신 판매 자료로 학습한 예측과 발주·할인 결과입니다." : "싱싱도사와 함께 수요예측부터 발주·할인 결과까지 살펴보세요."}</p></div><SingsingCharacter variant="main" className="spec-hero-character" /></section>
        <div className="spec-home-bottom"><Card><Heading title="발주부터 확인할 상품" action={<button className="spec-link" onClick={() => go("orders")}>재고 입력하고 발주량 계산 →</button>} />{orderPriority.map((entry) => <button key={entry.id} className="spec-table-row" onClick={() => { setSelected(entry.id); go("orders"); }}><strong>{entry.id}</strong><span>내일 예상 판매 {number(entry.qBase)}개 · 평소 {number(entry.actualMean)}개</span></button>)}<p className="spec-fineprint">판매 증가폭이 큰 순서입니다. 실제 부족분은 보유 재고와 입고 예정량을 입력해야 알 수 있습니다.</p></Card><Card><Heading title="할인부터 확인할 상품" action={<button className="spec-link" onClick={() => go("discounts")}>할인 결과 보기 →</button>} />{discountPriority.map((entry) => <button key={entry.id} className="spec-table-row" onClick={() => { setDiscountSelected(entry.id); go("discounts"); }}><strong>{entry.id}</strong><span>남은 유통기한 {number(entry.dynamicDiscount?.remaining_shelf_life)}일 · 계산 할인율 {number(entry.dynamicDiscount?.recommended_discount_percent)}%</span></button>)}<p className="spec-fineprint">남은 유통기한이 짧은 순서입니다. 실제 재고를 반영한 할인 결정은 아닙니다.</p></Card></div>
        <div className="spec-catalog-tools"><div><strong>상품 둘러보기</strong><span>{items.length}개 {userMode ? "상품" : "상품 분류"} 중 검색하세요. 아래에는 주요 결과를 먼저 보여줍니다.</span></div><div className="spec-catalog-controls"><input type="search" value={productQuery} onChange={(event) => setProductQuery(event.target.value)} placeholder="상품명 검색" aria-label="상품명 검색" />{(userMode ? ["전체", "재고 계획"] : ["전체", "재고 계획", "할인 비교"]).map((category) => <button key={category} className={productCategory === category ? "active" : ""} onClick={() => setProductCategory(category)} aria-pressed={productCategory === category}>{category}</button>)}</div></div>
        <Card><Heading title="처음 준비할 재고 · 주요 상품" action={<button className="spec-link" onClick={() => go("orders")}>전체 보기 →</button>} /><div className="spec-tiles">{visibleItems.filter((entry) => entry.simulation).slice(0, 10).map((entry) => <button key={entry.id} className={`spec-tile ${entry.id === selected ? "selected" : ""}`} onClick={() => setSelected(entry.id)}><span className="spec-tile-icon" aria-hidden="true"><img src={productPhoto(entry.id, entry.category)} alt="" /></span><span className="spec-tile-copy"><strong>{entry.id}</strong><small>준비 목표 <b>{number(entry.simulation?.initialStock)}개</b> · 부족분 확인 필요</small></span></button>)}</div>{!visibleItems.length && <p className="spec-muted">검색 결과가 없습니다.</p>}</Card>
        <div className="spec-home-bottom"><Card><span className="spec-eyebrow">선택한 상품 · {item?.id}</span><Heading title="준비 재고 흐름" /><HomeOrderChart item={item} /></Card><Card className="spec-decision"><Heading title="발주 결정" /><div className="spec-badges"><span className="spec-badge spec-badge--blue">{item && item.qBase > item.actualMean ? "판매 증가 예상" : "판매 증가 대비 여유분"}</span></div><small className="spec-decision-label">처음 준비할 재고</small><strong className="spec-big">{number(item?.simulation?.initialStock)}<small>개</small></strong><div className="spec-soft-box"><small>내일 예상 재고량</small><strong>{number(nextBalance, 1)}개</strong></div><p>실제 발주량은 보유 재고와 입고 예정량을 입력해 계산합니다.</p><button className="spec-solid" onClick={() => go("orders")}>발주 상세에서 보기</button></Card></div>
        <div className="spec-home-bottom spec-home-bottom--discount"><Card><span className="spec-eyebrow">선택한 상품 · {item?.id || "—"}</span><Heading title="이 상품은 할인해야 할까요?" /><div className="spec-product-metrics"><div><small>내일 예상 판매</small><strong>{number(item?.qBase, 1)}개</strong><p>{userMode ? `기준일 ${dateLabel(nextDate)} 다음 날 예측` : "선택한 날짜의 예측"}</p></div><div><small>모의 준비 재고</small><strong>{number(item?.simulation?.initialStock)}개</strong><p>실제 매장 재고는 별도 확인 필요</p></div></div><p>{policy?.status === "ok" ? `${discountEvidence}을 참고해 할인율을 비교했습니다.` : "이 상품은 현재 날짜의 할인 결과가 없습니다. 할인 상세에서 계산해 볼 수 있습니다."}</p></Card><Card className="spec-decision"><Heading title="할인 추천" /><div className="spec-badges"><span className="spec-badge spec-badge--orange">남은 유통기한 {number(policy?.remaining_shelf_life)}일</span></div><small className="spec-decision-label">모의 추천 할인율</small><strong className="spec-big">{policy?.status === "ok" ? number(policy.recommended_discount_percent) : "—"}<small>{policy?.status === "ok" ? "%" : ""}</small></strong><p>{policy?.status === "ok" ? policy.recommended_discount_percent === 0 ? "현재 모의 재고와 예상 판매량에서는 정가 유지가 가장 유리합니다." : `현재 모의 재고와 예상 판매량에서는 ${number(policy.recommended_discount_percent)}% 할인이 가장 유리합니다.` : "선택한 날짜의 추천 결과를 할인 상세에서 확인해 주세요."}</p><button className="spec-solid" onClick={() => { if (item?.id) setDiscountSelected(item.id); go("discounts"); }}>이 상품 할인 상세 보기</button></Card></div>
      </>}
      {page === "orders" && (!userMode || items.length > 0) && <OrdersPage key={nextDate} items={items} selected={selected} onSelect={setSelected} onProduct={() => go("product")} />}
      {page === "catalog" && <ProductCatalog analysisNames={items.map((entry) => entry.id)} onOpenAnalysis={(name) => { setSelected(name); go("product"); }} />}
      {page === "discounts" && (!userMode || items.length > 0) && <DiscountsPage key={nextDate} items={items} selected={discountSelected} onSelect={setDiscountSelected} loading={discountLoading} onProduct={(id) => { setSelected(id); go("product"); }} onRecalculate={userMode ? recalculateDiscount : undefined} />}
      {page === "product" && (!userMode || items.length > 0) && <ProductDetail items={items} selected={selected} onSelect={setSelected} />}
      {page === "accuracy" && (!userMode || items.length > 0) && <><div className="spec-page-title"><small>{dateLabel(nextDate)}</small><h1>예측 정확도</h1></div><div className="spec-conclusion"><small>오늘 기준 한 줄 결론</small><strong>{futureHoliday ? `${dateLabel(futureHoliday.date)} ${futureHoliday.holidayWindow} 주간에는 예측 범위를 함께 확인해 준비하세요.` : item?.wape == null ? "과거 판매가 없어 정확도를 계산할 수 없습니다." : item.wape > 25 ? "과거 예측 오차가 커서 실제 재고와 판매 흐름을 함께 확인하세요." : "과거 오차를 확인하고 발주에 참고하세요."}</strong></div><h2 className="spec-subheading">전반적인 정확도</h2>{userMode && data?.evaluation && <Card className="spec-evaluation"><small>마지막 {data.evaluation.days}일 검증 · 내 매장 전체 상품</small><strong>예측 오차율 {number(data.evaluation.wape, 1)}%</strong><p>최근 7일 평균으로 예측했을 때 {number(data.evaluation.baselineWape, 1)}% · 내 매장 LightGBM {number(data.evaluation.lightgbmWape, 1)}%. 상품별로 검증 오차가 낮은 방법을 골라 예측했습니다. 오차율은 실제 판매 대비 예측이 빗나간 비율이며 미래 정확도를 보장하지 않습니다.</p></Card>}<div className="spec-accuracy-metrics"><Card><small>최근 7일 발주량</small><strong>기록 없음</strong><p>{userMode ? "올린 판매 자료에는 발주 기록이 없습니다." : "이 데모에는 실제 발주 기록이 포함되지 않았습니다."}</p></Card><Card><small>최근 7일 판매량</small><strong>{recentSales.length ? `${number(recentSales.reduce((sum, row) => sum + row.actual, 0))}개` : "기록 없음"}</strong><p>선택 상품 · 기준일 포함 직전 7일 실제 판매 합계</p></Card></div><Card className="spec-accuracy-chart"><h2>예측과 실제 판매 · 선택 기간</h2><p><ProductIcon name={item?.id} />매장 전체가 아닌 선택 상품 · 지난 7일은 실제 비교, 앞으로는 예측과 준비 범위 <select value={item?.id || ""} onChange={(event) => setSelected(event.target.value)}>{items.map((entry) => <option key={entry.id} value={entry.id}>{entry.id}</option>)}</select></p><AccuracyChart item={item} /><div className="spec-accuracy-bottom"><span>지난 7일</span><span>앞으로 {item?.qByH?.length || 0}일</span></div><div className="spec-chart-legend" aria-label="그래프 범례"><span><i className="spec-key spec-key--green" />예측 판매량</span><span><i className="spec-key spec-key--orange" />실제 판매량</span><span><i className="spec-key spec-key--pale" />높은 수요까지 고려한 준비 범위</span><span><i className="spec-key spec-key--today" />기준일</span></div></Card><Card className="spec-caution"><h3>조심할 날</h3><p>{futureHoliday ? `${dateLabel(futureHoliday.date)} ${futureHoliday.holidayWindow} 주의 표시가 있습니다.` : userMode ? "국내 공휴일 정보는 아직 연결되지 않아 공휴일 주의 표시를 하지 않습니다." : "이번 주에는 공휴일 주의 표시가 없어요."}</p></Card></>}
      {page === "upload" && userMode && <><div className="spec-page-title"><h1>데이터 올리기</h1><p>판매 파일을 올려 분석하면 홈·발주·할인·상품 화면이 내 매장 결과로 채워집니다.</p></div><StorePreferences /><UploadAnalysis compact={items.length > 0} onOpenDashboard={() => go("home")} onComplete={() => { void refreshDashboard().then((value) => { setSelected(value.items.find((entry) => entry.simulation)?.id || value.items[0]?.id || ""); setDiscountSelected(value.items.find((entry) => entry.dynamicDiscount?.status === "ok")?.id || value.items[0]?.id || ""); }).catch((error: Error) => setNotice(error.message)); }} /></>}
      {page === "upload" && !userMode && <><div className="spec-page-title"><h1>내 데이터로 예측하기</h1><p>판매 데이터를 업로드해 분석 결과를 확인하세요.</p></div><UploadAnalysis /><details className="spec-card spec-utilities"><summary>기존 분석 도구와 결과 가져오기</summary><PilotPipelineTools onUpdated={async () => { await refreshDashboard(); }} /><SnapshotImport onImport={(value) => { setData(value); setSelected(value.items[0]?.id || "BANANAS"); setDiscountSelected(value.items.find((entry) => entry.dynamicDiscount)?.id || ""); go("home"); setNotice("JSON 스냅샷을 임시로 표시합니다."); }} /></details><button className="spec-chat-inline" onClick={() => { setChatScope("upload"); go("chat"); }}>싱싱도사에게 분석 결과 물어보기 →</button></>}
      {page === "chat" && <><button className="spec-chat-back" onClick={() => go("home")}>← 홈으로</button><ChatPage messages={messages} question={question} answering={answering} onQuestion={setQuestion} onSend={() => void sendQuestion()} onPrompt={(prompt) => void sendQuestion(prompt)} selected={selected} discountSelected={discountSelected} scope={chatScope} /></>}
    </main>{!chatOpen && page !== "chat" && <button className="spec-chat-launch" onClick={() => { setChatScope(userMode ? "user" : page === "upload" ? "upload" : "pilot"); setChatOpen(true); }} aria-label="싱싱도사에게 물어보기"><SingsingCharacter variant="main" /><span>싱싱도사에게 물어보세요</span></button>}{chatOpen && <FloatingChat messages={messages} question={question} answering={answering} onQuestionChange={setQuestion} onSend={() => void sendQuestion()} onClose={() => setChatOpen(false)} onOpenFull={() => { setChatScope(userMode ? "user" : page === "upload" ? "upload" : "pilot"); setChatOpen(false); go("chat"); }} />}{notice && <div className="spec-toast" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}</div></DatasetContext.Provider>;
}






