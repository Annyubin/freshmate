import { useEffect, useMemo, useState } from "react";
import { productPhoto } from "./productAssets";

export type CatalogItem = { id: string; name: string; path: string; category: string; commodity: string; kind: "group" | "product"; productId: string | null; forecast: (number | null)[]; recentWape: number | null; recentDays: number; variants?: string[] };
export type Catalog = { asOf: string; seriesCount: number; items: CatalogItem[] };
const categories: Record<string, { label: string; image: string }> = {
  PRODUCE: { label: "과일·채소", image: "/category-photos/produce.webp" },
  DAIRY: { label: "우유·유제품", image: "/category-photos/dairy.webp" },
  EGGS: { label: "달걀", image: "/category-photos/eggs.webp" },
  DELI: { label: "치즈·델리", image: "/category-photos/deli.webp" },
};
const fmt = (value: number | null) => value == null ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 1 }).format(value);

// own: the signed-in store's items (my-store mode); without it the dunnhumby demo catalog is loaded.
export default function ProductCatalog({ analysisNames, onOpenAnalysis, own }: { analysisNames: string[]; onOpenAnalysis: (name: string) => void; own?: Catalog }) {
  const [data, setData] = useState<Catalog | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("전체");
  const [limit, setLimit] = useState(24);
  const [selected, setSelected] = useState<CatalogItem | null>(null);
  useEffect(() => { if (own) { setData(own); return; } void fetch("/data/product-catalog.json").then((response) => {
    if (!response.ok) throw new Error("상품 목록을 불러오지 못했습니다.");
    return response.json() as Promise<Catalog>;
  }).then(setData).catch((cause: Error) => setError(cause.message)); }, [own]);
  const filtered = useMemo(() => (data?.items || []).filter((item) => {
    const term = query.trim().toLocaleLowerCase();
    return (category === "전체" || item.category === category) && (!term || `${item.name} ${item.path} ${item.id} ${item.productId || ""} ${categories[item.category]?.label || ""}`.toLocaleLowerCase().includes(term));
  }), [data, category, query]);
  const active = selected && filtered.some((item) => item.id === selected.id) ? selected : filtered[0];
  return <><div className="spec-page-title"><small>{own ? "내 매장 업로드 자료" : "dunnhumby 과거 자료"} · 기준일 {data?.asOf || "—"}</small><h1>전체 상품 둘러보기</h1><p>상품 {data?.items.length ?? "—"}개를 살펴보세요. {own ? "" : `이름과 유형이 같은 시계열(${data?.seriesCount ?? "—"}개 중 중복)은 최근 판매가 가장 많은 대표 하나로 보여줍니다. `}아래 이미지는 실제 상품 사진이 아닌 상품·분류별 예시 일러스트입니다.</p></div>
    <div className="catalog-toolbar"><input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(24); }} placeholder="상품명·분류·상품 ID 검색" aria-label="전체 상품 검색" /><div className="catalog-filters">{["전체", ...Object.keys(categories)].map((key) => <button key={key} className={category === key ? "active" : ""} onClick={() => { setCategory(key); setLimit(24); }}>{key === "전체" ? "전체" : categories[key].label}</button>)}</div><span>{filtered.length}개 표시</span></div>
    {error && <p role="alert">{error}</p>}{!data && !error && <p>상품 목록을 불러오는 중입니다…</p>}
    {data && <div className="catalog-layout"><div><div className="catalog-grid">{filtered.slice(0, limit).map((item) => <button key={item.id} className={`catalog-card ${active?.id === item.id ? "selected" : ""}`} onClick={() => setSelected(item)}><span className="catalog-card__media"><img src={productPhoto(item.name, item.category)} alt="" loading="lazy" /><span className="catalog-card__image-note">예시 일러스트</span></span><div className="catalog-card__body"><small>{categories[item.category]?.label || item.category} · {item.kind === "group" ? "묶음 상품" : "개별 상품"}</small><strong>{item.name}</strong><span>내일 예상 판매 {fmt(item.forecast[0])}개</span></div></button>)}</div>{!filtered.length && <p className="spec-empty-state">검색 결과가 없습니다.</p>}{filtered.length > limit && <button className="catalog-more" onClick={() => setLimit((value) => value + 24)}>상품 더 보기 ({filtered.length - limit}개 남음)</button>}</div>
      <aside className="spec-card catalog-detail">{active ? <><img src={productPhoto(active.name, active.category)} alt="" /><small>생성한 예시 일러스트 · 실제 판매 상품 사진 아님</small><h2>{active.name}</h2><p>{categories[active.category]?.label || active.category} / {active.commodity}</p><p className="catalog-detail__path">원본 분류: {active.path}</p>{active.variants?.length ? <p className="spec-fineprint">같은 이름의 다른 시계열 {active.variants.length}개는 목록에서 합치지 않고 숨겼습니다. 이 카드는 최근 30일 판매가 가장 많은 시계열의 예측입니다.</p> : null}<div className="catalog-detail__metric"><span>내일 예상 판매량</span><strong>{fmt(active.forecast[0])}개</strong></div><h3>앞으로 7일 예상 판매</h3><div className="catalog-week">{active.forecast.map((value, index) => <div key={index}><small>{index + 1}일 뒤</small><strong>{fmt(value)}개</strong></div>)}</div><p className="spec-fineprint">최근 {active.recentDays}일의 예측 오차: {active.recentWape == null ? "계산 불가" : `${fmt(active.recentWape)}%`}. 작을수록 과거 예측이 실제 판매에 가까웠습니다.</p>{analysisNames.includes(active.name) && <button className="spec-solid" onClick={() => onOpenAnalysis(active.name)}>{own ? "이 상품의 상세 분석 보기" : "이 상품 분류의 상세 분석 보기"}</button>}{!own && <p className="spec-fineprint">준비 재고는 160개 상품 분류에서, 할인 정책 비교는 그중 102개에서 확인할 수 있습니다. 이 화면의 값은 개별 시계열이며 상세 분석은 같은 이름의 상품을 합친 결과입니다.</p>}</> : <p>상품을 선택해 주세요.</p>}</aside></div>}</>;
}


