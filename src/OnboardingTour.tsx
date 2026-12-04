import { useEffect, useLayoutEffect, useState, type CSSProperties } from "react";

export type TourStep = { target?: string; title: string; body: string };

const PAD = 8;

/** Step-by-step guide: highlights one element at a time with 이전 / 다음 / 건너뛰기 / 종료. */
export default function OnboardingTour({ steps, onClose }: { steps: TourStep[]; onClose: () => void }) {
  // Only keep steps whose element is on screen right now (e.g. the date picker exists only in the demo).
  const [list] = useState(() => steps.filter((step) => !step.target || document.querySelector(step.target)));
  const [index, setIndex] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const step = list[index];

  useLayoutEffect(() => {
    if (!step?.target) { setRect(null); return; }
    const element = document.querySelector(step.target);
    if (!element) { setRect(null); return; }
    element.scrollIntoView({ block: "center", behavior: "smooth" });
    const measure = () => setRect(element.getBoundingClientRect());
    measure();
    const timer = window.setTimeout(measure, 350);
    window.addEventListener("resize", measure); window.addEventListener("scroll", measure, true);
    return () => { window.clearTimeout(timer); window.removeEventListener("resize", measure); window.removeEventListener("scroll", measure, true); };
  }, [step]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "ArrowRight") setIndex((value) => Math.min(value + 1, list.length - 1));
      if (event.key === "ArrowLeft") setIndex((value) => Math.max(value - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [list.length, onClose]);

  if (!step) return null;
  const last = index === list.length - 1;
  const width = Math.min(340, window.innerWidth - 24);
  let card: CSSProperties = { width, left: "50%", top: "50%", transform: "translate(-50%, -50%)" };
  if (rect) {
    const below = rect.bottom + PAD + 12;
    const fitsBelow = below + 190 < window.innerHeight;
    const left = Math.min(Math.max(12, rect.left + rect.width / 2 - width / 2), window.innerWidth - width - 12);
    card = fitsBelow ? { width, left, top: below } : { width, left, top: Math.max(12, rect.top - PAD - 12 - 190) };
  }
  return <div className="tour" role="dialog" aria-modal="true" aria-label="사용 안내">
    {rect ? <div className="tour__spot" style={{ left: rect.left - PAD, top: rect.top - PAD, width: rect.width + PAD * 2, height: rect.height + PAD * 2 }} /> : <div className="tour__dim" />}
    <div className="tour__card" style={card}>
      <div className="tour__head"><small>{index + 1} / {list.length}</small><button className="tour__x" onClick={onClose} aria-label="안내 종료">×</button></div>
      <h3>{step.title}</h3>
      <p>{step.body}</p>
      <div className="tour__actions">
        {!last ? <button className="tour__skip" onClick={onClose}>건너뛰기</button> : <span />}
        <div>
          {index > 0 && <button className="spec-outline" onClick={() => setIndex(index - 1)}>이전</button>}
          {last ? <button className="spec-solid" onClick={onClose}>종료</button> : <button className="spec-solid" onClick={() => setIndex(index + 1)}>다음</button>}
        </div>
      </div>
    </div>
  </div>;
}

export function tourSteps(userMode: boolean): TourStep[] {
  return [
    { title: "싱싱비책에 오신 걸 환영해요!", body: userMode ? "올려 주신 판매 자료로 수요를 예측하고, 발주량과 할인율을 추천해 드려요. 주요 기능을 차례로 안내할게요." : "dunnhumby 과거 판매 자료로 수요예측 → 발주 → 할인 추천이 어떻게 이어지는지 볼 수 있는 데모예요. 주요 기능을 차례로 안내할게요." },
    { target: ".spec-date-picker", title: "예측 기준일", body: "과거의 어느 날을 '오늘'로 볼지 고르면, 그날 기준의 예측·발주·할인 결과로 화면 전체가 바뀌어요." },
    { target: ".home-todo__card--order", title: "발주부터 확인할 상품", body: "재고가 빠듯한 상품이 먼저 나와요. 오른쪽 태그는 오늘 발주량(발주 상세와 같은 값)이고, 빨간색이면 품절 위험이 있다는 뜻이에요. 상품을 누르면 아래 그래프가 그 상품으로 바뀌어요." },
    { target: ".home-todo__card--discount", title: "할인부터 확인할 상품", body: "할인을 추천한 상품과 유통기한이 얼마 안 남은 상품이 먼저 나와요. 태그는 오늘 추천 할인율이에요." },
    { target: ".home-charts", title: "재고 흐름 그래프", body: "왼쪽은 앞으로 7일 재고와 발주·입고 시점, 오른쪽은 할인 안 할 때와 추천대로 할인할 때 마감일에 남는(버려지는) 양을 비교해요." },
    { target: '[data-tour="nav-orders"]', title: "발주 상세", body: "상품별 현재 재고, 권장 재고 수준, 품절 위험, 커버 일수 기준 필요 발주량을 자세히 볼 수 있어요." },
    { target: '[data-tour="nav-discounts"]', title: "할인 상세", body: "추천 할인율이 높은 순으로 보여주고, 할인율별 이익·판매량·폐기량을 나란히 비교해요." },
    { target: '[data-tour="nav-product"]', title: "상품 상세", body: "한 상품의 판매 기록, 앞으로의 예측, 조심할 날(명절 등)을 확인해요." },
    { target: '[data-tour="nav-accuracy"]', title: "예측 정확도", body: "최근 7일 예측과 실제 판매를 비교해 예측을 얼마나 믿을 수 있는지 보여줘요." },
    userMode
      ? { target: '[data-tour="nav-upload"]', title: "데이터 올리기", body: "판매 파일(엑셀·CSV)을 올리면 내 매장 자료로 예측과 추천을 다시 계산해요." }
      : { target: '[data-tour="nav-catalog"]', title: "전체 상품", body: "데모에 있는 상품을 분류별로 둘러볼 수 있어요." },
    { target: '[aria-label="싱싱도사에게 물어보기"]', title: "싱싱도사에게 물어보기", body: "화면의 숫자가 무슨 뜻인지, 왜 이 할인율인지 궁금하면 채팅으로 물어보세요." },
    { target: '[data-tour="help"]', title: "언제든 다시 보기", body: "이 안내는 화면 위 물음표(?) 버튼을 누르면 언제든 다시 볼 수 있어요." },
  ];
}
