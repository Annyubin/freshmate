import { useEffect, useMemo, useRef, useState } from "react";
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
import { DatasetContext, dateCaption, holidayLabel, type DatasetMode } from "./datasetMode";
import type { RecalculateInputs } from "./DiscountsPage";
import { isShort, orderStatus } from "./stockStatus";
import { OrderStockChart, DiscountStockChart } from "./StockCharts";
import OnboardingTour, { tourSteps } from "./OnboardingTour";

type Daily = { day: number; date: string; forecast: number | null; actual: number };
export type Policy = { elasticity: number; name: string; profit: number; profitOnCost?: number; waste: number; stockout: number; discount: number };
export type DynamicDiscount = { price?: number; cost_rate_assumption?: number; q_base: number; q_by_day: number[]; current_inventory: number; remaining_shelf_life: number; final_beta: number | null; beta_source: string; recommended_discount_rate: number | null; recommended_discount_percent: number | null; expected_value: number | null; gain_vs_no_discount: number | null; value_by_discount: Record<string, number>; sales_by_discount?: Record<string, number> | null; waste_by_discount?: Record<string, number> | null; inventory_path_no_discount?: number[] | null; inventory_path_sdp?: number[] | null; stockout_risk_percent: number | null; status: string; message: string };
export type Item = { id: string; category?: string; qBase: number; qByH?: number[]; quantiles?: { q50: number[]; q90: number[]; q95: number[] } | null; future?: { date: string; actual: number; holidayWindow: string }[] | null; decisionDate?: string; actualMean: number; sigma: number; wape: number | null; rmse: number; daily: Daily[]; policies: Policy[]; dynamicDiscount?: DynamicDiscount | null; discountEligible?: boolean; shelfLives?: number[]; simulation?: { initialStock: number; shelfLifeDays: number; shelfLifeSource: string; inventorySources: string[]; safetyStock: number; expectedDemand: number; baseInventoryPath: number[] | null; discountInventoryPath: number[] | null; discountedSales?: number | null; costRate: number; windowDays?: number; blockMean?: number; blockStd?: number; safetyK?: number; historyDays?: number; stockSource?: string; kSource?: string; stockBeforeCut?: number; cutRate?: number | null; planStock?: number; stockDate?: string; remainingShelfLife?: number } | null };
type Evaluation = { days: number; wape: number | null; baselineWape: number | null; lightgbmWape: number | null };
type DashboardData = { source: string; scope: string; items: Item[]; evaluation?: Evaluation | null };
type Page = "home" | "catalog" | "orders" | "discounts" | "product" | "accuracy" | "upload" | "chat";
type Message = { role: "user" | "assistant"; content: string };

const nav: [Page, string][] = [["home", "홈"], ["catalog", "전체 상품"], ["orders", "발주 상세"], ["discounts", "할인 상세"], ["product", "상품 상세"], ["accuracy", "예측 정확도"], ["upload", "내 데이터로 예측하기"]];
const number = (value?: number | null, digits = 0) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);
const dateLabel = (date?: string) => date ? date.slice(5).replace("-", ".") : "—";

function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) { return <section className={`spec-card ${className}`}>{children}</section>; }
function Heading({ title, action }: { title: string; action?: React.ReactNode }) { return <div className="spec-section-heading"><h2>{title}</h2>{action}</div>; }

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
    {[185, 115, 45].map((tick, index) => <text key={tick} x="33" y={tick + 3} textAnchor="end" fill="#687d6e" fontSize="9">{number(max * index / 2, 0)}</text>)}
    {past.map((row, index) => <g key={`p${row.date}`}>
      <text x={x(index)} y="205" textAnchor="middle" fill="#687d6e" fontSize="9">{dateLabel(row.date)}</text>
      <circle cx={x(index)} cy={y(row.actual)} r="3" fill="#d46d2e"><title>{`${dateLabel(row.date)} 실제 ${number(row.actual, 1)}개${row.forecast == null ? "" : ` · 예측 ${number(row.forecast, 1)}개`}`}</title></circle>
      <text x={x(index)} y={y(row.actual) - 7} textAnchor="middle" fill="#b5531b" fontSize="9">{number(row.actual, 0)}</text>
    </g>)}
    {future.map((value, index) => <g key={`f${index}`}>
      <text x={x(index + 7)} y="205" textAnchor="middle" fill="#687d6e" fontSize="9">{dateLabel(item?.future?.[index]?.date) || `${index + 1}일 뒤`}</text>
      <circle cx={x(index + 7)} cy={y(value)} r="3" fill="#177455"><title>{`${dateLabel(item?.future?.[index]?.date)} 예측 ${number(value, 1)}개${q95[index] != null ? ` · 넉넉히 ${number(q95[index], 1)}개` : ""}`}</title></circle>
      <text x={x(index + 7)} y={y(value) - 7} textAnchor="middle" fill="#0b6948" fontSize="9" fontWeight="700">{number(value, 1)}</text>
    </g>)}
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
  // Home chart picks: default to the top to-do item until the user clicks one.
  const [homeOrderId, setHomeOrderId] = useState("");
  const [tourOpen, setTourOpen] = useState(false);
  const [homeDiscountId, setHomeDiscountId] = useState("");
  const [notice, setNotice] = useState("");
  const [messages, setMessages] = useState<Message[]>([{ role: "assistant", content: userMode ? "어서 오시오. 나는 싱싱도사요. 사장님 매장 자료로 분석한 결과만 보고 답하겠소." : "어서 오시오. 나는 싱싱도사요. 화면의 예측과 할인 결과가 궁금하면 물어보시오." }]);
  const [question, setQuestion] = useState("");
  const [answering, setAnswering] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatScope, setChatScope] = useState<"pilot" | "upload" | "user">(userMode ? "user" : "pilot");
  const [today, setToday] = useState("");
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
    const response = await fetch("/data/forecast-dashboard.json", { cache: "no-cache" });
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
  useEffect(() => {
    let alive = true;
    const sync = () => { void fetch(`/api/time?t=${Date.now()}`).then((response) => response.ok ? response.json() : null)
      .then((value: { date?: string } | null) => { if (alive && value?.date) setToday(value.date); }).catch(() => undefined); };
    sync();
    const timer = window.setInterval(sync, 600_000);
    const onFocus = () => sync();
    window.addEventListener("focus", onFocus);
    return () => { alive = false; window.clearInterval(timer); window.removeEventListener("focus", onFocus); };
  }, []);
  const items = data?.items || [];
  const item = items.find((entry) => entry.id === selected) || items[0];
  const nextDate = item?.decisionDate || items[0]?.decisionDate;
  // Both modes show the forecast base date (예측 기준일): the selected date for the demo,
  // the last day of the uploaded sales for my store.
  const shownDate = nextDate || today;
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
  const recentForecast = recentSales.flatMap((row) => row.forecast == null ? [] : [row.forecast]);
  const recentPairs = recentSales.filter((row) => row.forecast != null);
  const recentActual = recentPairs.reduce((sum, row) => sum + row.actual, 0);
  const recentWape = recentPairs.length && recentActual > 0 ? 100 * recentPairs.reduce((sum, row) => sum + Math.abs((row.forecast ?? 0) - row.actual), 0) / recentActual : null;
  // My-store catalog: the same 전체 상품 page, built from the uploaded items.
  const ownCatalog = useMemo(() => ({ asOf: nextDate || "—", seriesCount: items.length, items: items.map((entry) => ({ id: entry.id, name: entry.id, path: entry.id, category: entry.category || "PRODUCE", commodity: entry.category || "PRODUCE", kind: "product" as const, productId: null, forecast: entry.qByH || [entry.qBase], recentWape: entry.wape, recentDays: 7 })) }), [items, nextDate]);
  const orderPriority = [...items].filter((entry) => entry.simulation).sort((a, b) => Number(isShort(b)) - Number(isShort(a)) || (b.qBase / Math.max(1, b.actualMean)) - (a.qBase / Math.max(1, a.actualMean))).slice(0, 5);
  const orderChartItem = orderPriority.find((entry) => entry.id === homeOrderId) || items.find((entry) => entry.id === homeOrderId && entry.simulation) || orderPriority[0];
  // Items with a recommended markdown first, then the shortest remaining shelf life.
  const discountPriority = [...items].filter((entry) => entry.dynamicDiscount?.status === "ok").sort((a, b) =>
    Number((b.dynamicDiscount?.recommended_discount_percent ?? 0) > 0) - Number((a.dynamicDiscount?.recommended_discount_percent ?? 0) > 0)
    || (a.dynamicDiscount?.remaining_shelf_life ?? 99) - (b.dynamicDiscount?.remaining_shelf_life ?? 99)).slice(0, 5);
  const discountChartItem = items.find((entry) => entry.id === homeDiscountId && entry.dynamicDiscount?.status === "ok") || discountPriority[0];
  async function recalculateDiscount(target: Item, inputs: RecalculateInputs): Promise<DynamicDiscount> {
    if (!uploadId) throw new Error("분석한 업로드 정보가 없어요. 데이터를 다시 올려 분석해 주세요.");
    const response = await fetch("/api/upload/discount", { method: "POST", headers: { ...await authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ uploadId, store: (target as Item & { store?: string }).store || "all", item: target.id,
        currentInventory: inputs.stock, remainingShelfLifeDays: inputs.life, price: inputs.price }) });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || "할인 계산에 실패했습니다.");
    return body.decision as DynamicDiscount;
  }
  // Onboarding guide: shown once per browser for each mode (demo / my store), and again from the ? button.
  const tourKey = `freshmate-tour-seen-${userMode ? "user" : "demo"}`;
  useEffect(() => {
    if (page !== "home" || !items.length || tourOpen) return;
    let seen = true;
    try { seen = window.localStorage.getItem(tourKey) === "1"; } catch { /* storage unavailable: don't auto-open */ }
    if (!seen) { const timer = window.setTimeout(() => setTourOpen(true), 600); return () => window.clearTimeout(timer); }
  }, [page, items.length, tourKey]); // eslint-disable-line react-hooks/exhaustive-deps
  function closeTour() { setTourOpen(false); try { window.localStorage.setItem(tourKey, "1"); } catch { /* ignore */ } }
  function startTour() { setChatOpen(false); go("home"); window.setTimeout(() => setTourOpen(true), 400); }
  function go(next: Page) { setPage(next); window.scrollTo({ top: 0, behavior: "smooth" }); }
  async function sendQuestion(text = question) {
    const content = text.trim(); if (!content || answering) return;
    const next: Message[] = [...messages, { role: "user", content }]; setMessages([...next, { role: "assistant", content: "" }]); setQuestion(""); setAnswering(true);
    try { const response = await fetch("/api/chat/stream", { method: "POST", headers: { "Content-Type": "application/json", ...(userMode ? await authHeaders() : {}) }, body: JSON.stringify({ messages: next, context: { item: page === "discounts" ? discountSelected : selected, discountItem: discountSelected, decisionDate: nextDate, page, scope: userMode ? "user" : page === "chat" ? chatScope : "pilot" } }) }); const answer = await readChatStream(response, (partial) => setMessages([...next, { role: "assistant", content: plainChatText(partial) }])); setMessages([...next, { role: "assistant", content: plainChatText(answer) }]); }
    catch (error) { setMessages([...next, { role: "assistant", content: error instanceof Error ? error.message : "답변을 가져오지 못했소." }]); }
    finally { setAnswering(false); }
  }

  return <DatasetContext.Provider value={{ mode, label: userMode ? "내 매장 업로드 자료" : "데모 과거 사례", today: shownDate }}><div className="spec-app"><header className="spec-top"><div className="spec-top__brand"><button className="spec-brand-logo" onClick={() => go("home")} aria-label="싱싱비책 홈으로"><span className="spec-brand-logo__crop"><img src="/logo.webp" alt="싱싱비책" /></span></button><span className="spec-date">{userMode ? `내 매장 · ${dateCaption(mode, shownDate)}` : `데모 · ${dateCaption(mode, shownDate)}`}</span>{userMode && <div className="spec-account-bar">{session?.user.email && <span className="spec-account">{session.user.email}</span>}<button onClick={onDemo}>데모</button><button onClick={onSignOut}>로그아웃</button></div>}</div><nav aria-label="주 메뉴">{nav.filter(([key]) => userMode || key !== "upload").map(([key, title]) => <button key={key} data-tour={`nav-${key}`} className={page === key ? "active" : ""} onClick={() => go(key)}>{userMode && key === "upload" ? "데이터 올리기" : title}</button>)}{!userMode && <button onClick={onLogin}>내 매장 로그인</button>}<button data-tour="help" className="spec-help-btn" onClick={startTour} aria-label="사용 안내 보기" title="사용 안내 보기">?</button></nav></header>
    {tourOpen && <OnboardingTour steps={tourSteps(userMode)} onClose={closeTour} />}
    <main className="spec-main">
      {userMode && items.length > 0 && page !== "upload" && page !== "chat" && <div className="spec-date-picker"><span>예측 기준일</span><button disabled aria-label="이전 예측 기준일">← 이전</button><select aria-label="예측 기준일" value={nextDate || ""} disabled><option value={nextDate || ""}>{nextDate || "—"}</option></select><button disabled aria-label="다음 예측 기준일">다음 →</button><small>업로드한 판매 자료의 마지막 날이에요. 새 자료를 올리면 바뀌어요.</small></div>}
      {!userMode && page !== "upload" && page !== "chat" && <div className="spec-date-picker"><span>예측 기준일</span><button disabled={dateLoading || dateIndex <= 0} onClick={() => void changeDate(availableDates[dateIndex - 1])} aria-label="이전 예측 기준일">← 이전</button><select aria-label="예측 기준일 선택" value={dateIndex >= 0 ? nextDate : ""} disabled={dateLoading || !availableDates.length} onChange={(event) => void changeDate(event.target.value)}>{dateIndex < 0 && <option value="">날짜 불러오는 중</option>}{availableDates.map((date) => <option key={date} value={date}>{date}</option>)}</select><button disabled={dateLoading || dateIndex < 0 || dateIndex >= availableDates.length - 1} onClick={() => void changeDate(availableDates[dateIndex + 1])} aria-label="다음 예측 기준일">다음 →</button>{(dateLoading || discountLoading) && <small>{dateLoading ? "해당 날짜의 예측·발주 결과 불러오는 중…" : "해당 날짜의 할인 결과 불러오는 중…"}</small>}</div>}
      {userMode && !items.length && page !== "upload" && page !== "chat" && <section className="spec-card spec-empty-analysis"><h2>아직 분석한 내 매장 자료가 없어요</h2><p>판매 파일을 올려 분석하면 이 화면이 내 매장 결과로 채워집니다.</p><button className="spec-solid" onClick={() => go("upload")}>데이터 올리기</button></section>}
      {page === "home" && (!userMode || items.length > 0) && <>
        <section className="spec-hero"><div><span>{userMode ? "MY STORE · 내 매장 분석" : "FRESH INSIGHTS · HISTORICAL PILOT"}</span><h1>안녕하세요, 사장님!<br /><em>오늘도 똑똑하게 준비해요.</em></h1><p>{userMode ? "올려 주신 판매 자료로 학습한 예측과 발주·할인 결과입니다." : "싱싱도사와 함께 수요예측부터 발주·할인 결과까지 살펴보세요."}</p></div><SingsingCharacter variant="main" className="spec-hero-character" /></section>
        <div className="home-todo">
          <Card className="home-todo__card home-todo__card--order"><Heading title="발주부터 확인할 상품" action={<button className="spec-link" onClick={() => go("orders")}>발주 상세 보기 →</button>} />
            <ul className="home-todo__list">{orderPriority.map((entry) => <li key={entry.id}><button className={`home-todo__row ${entry.id === orderChartItem?.id ? "is-selected" : ""}`} onClick={() => { setSelected(entry.id); setHomeOrderId(entry.id); }}><img className="home-todo__img" src={productPhoto(entry.id, entry.category)} alt="" /><span className="home-todo__copy"><strong>{entry.id}</strong><small>내일 예상 판매 {number(entry.qBase, 1)}개 · 평소 {number(entry.actualMean, 1)}개</small></span><span className={`home-todo__tag ${isShort(entry) ? "home-todo__tag--red" : ""}`}>오늘 발주량 {number(orderStatus(entry)?.shortage ?? 0)}개</span></button></li>)}</ul>
            {!orderPriority.length && <p className="spec-muted">이 날짜에 발주를 확인할 상품이 없습니다.</p>}<p className="spec-fineprint">재고가 빠듯한 상품을 먼저, 그다음 평소보다 판매가 많이 늘 것으로 예상되는 순서입니다. 오늘 발주량은 발주 상세와 같은 값(권장 재고 수준 − 현재 재고)이에요. 상품을 누르면 아래 재고 그래프가 바뀌어요.</p></Card>
          <Card className="home-todo__card home-todo__card--discount"><Heading title="할인부터 확인할 상품" action={<button className="spec-link" onClick={() => go("discounts")}>할인 상세 보기 →</button>} />
            <ul className="home-todo__list">{discountPriority.map((entry) => { const rate = entry.dynamicDiscount?.recommended_discount_percent ?? 0; return <li key={entry.id}><button className={`home-todo__row ${entry.id === discountChartItem?.id ? "is-selected" : ""}`} onClick={() => { setDiscountSelected(entry.id); setHomeDiscountId(entry.id); }}><img className="home-todo__img" src={productPhoto(entry.id, entry.category)} alt="" /><span className="home-todo__copy"><strong>{entry.id}</strong><small>남은 유통기한 {number(entry.dynamicDiscount?.remaining_shelf_life)}일 · 추천 할인율 {number(rate)}%</small></span><span className={`home-todo__tag ${rate > 0 ? "" : "home-todo__tag--muted"}`}>{rate > 0 ? `${number(rate)}% 할인` : "정가 유지"}</span></button></li>; })}</ul>
            {!discountPriority.length && <p className="spec-muted">이 날짜에 할인 결과가 있는 상품이 없습니다.</p>}<p className="spec-fineprint">할인을 추천한 상품을 먼저, 그다음 남은 유통기한이 짧은 순서로 보여줍니다. 상품을 누르면 아래 재고 그래프가 바뀌어요.</p></Card>
        </div>
        <div className="home-todo home-charts">
          <Card className="home-todo__card"><Heading title={`발주 재고 흐름 · ${orderChartItem?.id || "—"}`} action={<button className="spec-link" onClick={() => { if (orderChartItem) setSelected(orderChartItem.id); go("orders"); }}>발주 상세 보기 →</button>} /><OrderStockChart item={orderChartItem} /></Card>
          <Card className="home-todo__card"><Heading title={`할인 재고 흐름 · ${discountChartItem?.id || "—"}`} action={<button className="spec-link" onClick={() => { if (discountChartItem) setDiscountSelected(discountChartItem.id); go("discounts"); }}>할인 상세 보기 →</button>} /><DiscountStockChart item={discountChartItem} /></Card>
        </div>
      </>}
      {page === "orders" && (!userMode || items.length > 0) && <OrdersPage key={nextDate} items={items} selected={selected} onSelect={setSelected} onProduct={() => go("product")} />}
      {page === "catalog" && (!userMode || items.length > 0) && <ProductCatalog own={userMode ? ownCatalog : undefined} analysisNames={items.map((entry) => entry.id)} onOpenAnalysis={(name) => { setSelected(name); go("product"); }} />}
      {page === "discounts" && (!userMode || items.length > 0) && <DiscountsPage key={nextDate} items={items} selected={discountSelected} onSelect={setDiscountSelected} loading={discountLoading} onProduct={(id) => { setSelected(id); go("product"); }} onRecalculate={userMode ? recalculateDiscount : undefined} />}
      {page === "product" && (!userMode || items.length > 0) && <ProductDetail items={items} selected={selected} onSelect={setSelected} />}
      {page === "accuracy" && (!userMode || items.length > 0) && <><div className="spec-page-title"><small>{dateCaption(mode, shownDate)} · {userMode ? "내 매장 업로드 자료" : "데모 과거 사례"}</small><h1>예측 정확도</h1></div><h2 className="spec-subheading">최근 7일 정확도</h2><div className="spec-accuracy-metrics"><Card><small>최근 7일 예측량</small><strong>{recentForecast.length ? `${number(recentForecast.reduce((sum, value) => sum + value, 0), 1)}개` : "기록 없음"}</strong><p>선택 상품 · 기준일 포함 직전 7일 예측 합계</p></Card><Card><small>최근 7일 판매량</small><strong>{recentSales.length ? `${number(recentSales.reduce((sum, row) => sum + row.actual, 0))}개` : "기록 없음"}</strong><p>선택 상품 · 기준일 포함 직전 7일 실제 판매 합계</p></Card><Card><small>최근 7일 예측 오차율</small><strong>{recentWape == null ? "계산 불가" : `${number(recentWape, 1)}%`}</strong><p>선택 상품 · |예측−실제| 합 ÷ 실제 합. 작을수록 정확해요</p></Card></div><Card className="spec-accuracy-chart"><h2>예측과 실제 판매 · 선택 기간</h2><p><ProductIcon name={item?.id} /><select value={item?.id || ""} onChange={(event) => setSelected(event.target.value)}>{items.map((entry) => <option key={entry.id} value={entry.id}>{entry.id}</option>)}</select></p><AccuracyChart item={item} /><div className="spec-accuracy-bottom"><span>지난 7일</span><span>앞으로 {item?.qByH?.length || 0}일</span></div><div className="spec-chart-legend" aria-label="그래프 범례"><span><i className="spec-key spec-key--green" />예측 판매량</span><span><i className="spec-key spec-key--orange" />실제 판매량</span><span><i className="spec-key spec-key--pale" />높은 수요까지 고려한 준비 범위</span><span><i className="spec-key spec-key--today" />기준일</span></div></Card><Card className="spec-caution"><h3>조심할 날</h3><p>{futureHoliday ? `${dateLabel(futureHoliday.date)} ${holidayLabel(futureHoliday.holidayWindow)} 주의 표시가 있습니다.` : "앞으로 7일 안에는 공휴일 주의 표시가 없어요."}</p></Card></>}
      {page === "upload" && userMode && <><div className="spec-page-title"><h1>데이터 올리기</h1><p>판매 파일을 올려 분석하면 홈·발주·할인·상품 화면이 내 매장 결과로 채워집니다.</p></div><StorePreferences /><UploadAnalysis compact={items.length > 0} onOpenDashboard={() => go("home")} onComplete={() => { void refreshDashboard().then((value) => { setSelected(value.items.find((entry) => entry.simulation)?.id || value.items[0]?.id || ""); setDiscountSelected(value.items.find((entry) => entry.dynamicDiscount?.status === "ok")?.id || value.items[0]?.id || ""); }).catch((error: Error) => setNotice(error.message)); }} /></>}
      {page === "upload" && !userMode && <><div className="spec-page-title"><h1>내 데이터로 예측하기</h1><p>판매 데이터를 업로드해 분석 결과를 확인하세요.</p></div><UploadAnalysis /><details className="spec-card spec-utilities"><summary>기존 분석 도구와 결과 가져오기</summary><PilotPipelineTools onUpdated={async () => { await refreshDashboard(); }} /><SnapshotImport onImport={(value) => { setData(value); setSelected(value.items[0]?.id || "BANANAS"); setDiscountSelected(value.items.find((entry) => entry.dynamicDiscount)?.id || ""); go("home"); setNotice("JSON 스냅샷을 임시로 표시합니다."); }} /></details><button className="spec-chat-inline" onClick={() => { setChatScope("upload"); go("chat"); }}>싱싱도사에게 분석 결과 물어보기 →</button></>}
      {page === "chat" && <><button className="spec-chat-back" onClick={() => go("home")}>← 홈으로</button><ChatPage messages={messages} question={question} answering={answering} onQuestion={setQuestion} onSend={() => void sendQuestion()} onPrompt={(prompt) => void sendQuestion(prompt)} selected={selected} discountSelected={discountSelected} scope={chatScope} /></>}
    </main>{!chatOpen && page !== "chat" && <button className="spec-chat-launch" onClick={() => { setChatScope(userMode ? "user" : page === "upload" ? "upload" : "pilot"); setChatOpen(true); }} aria-label="싱싱도사에게 물어보기"><SingsingCharacter variant="main" /><span>싱싱도사에게 물어보세요</span></button>}{chatOpen && <FloatingChat messages={messages} question={question} answering={answering} onQuestionChange={setQuestion} onSend={() => void sendQuestion()} onClose={() => setChatOpen(false)} onOpenFull={() => { setChatScope(userMode ? "user" : page === "upload" ? "upload" : "pilot"); setChatOpen(false); go("chat"); }} />}{notice && <div className="spec-toast" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}</div></DatasetContext.Provider>;
}






