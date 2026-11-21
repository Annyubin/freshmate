import { useState } from "react";

const terms = [
  ["예상 판매량", "지금까지의 판매 흐름을 바탕으로 앞으로 팔릴 것으로 계산한 개수입니다. 실제 판매량과 다를 수 있습니다."],
  ["준비 재고 (95% 기준)", "예상 판매량에 여유분을 더한 시작 재고입니다. 지금 바로 발주할 개수는 현재 재고와 입고 예정량을 뺀 뒤 계산합니다."],
  ["할인 반응도 (β)", "가격을 내렸을 때 판매량이 얼마나 늘어났는지 과거 자료에서 추정한 값입니다. 자료가 부족하면 할인 추천을 표시하지 않습니다."],
  ["할인 계산 (SDP)", "남은 유통기한과 재고, 예상 판매량을 놓고 여러 할인율을 비교해 보는 계산입니다. 실제 매장 상황을 입력하면 결과가 달라질 수 있습니다."],
  ["할인 전 예상 판매량 (q_base)", "할인을 하지 않는다고 가정했을 때의 하루 예상 판매 개수입니다."],
  ["예측 오차율 (WAPE)", "과거의 예상 판매량과 실제 판매량이 얼마나 달랐는지 비율로 나타낸 값입니다. 낮을수록 가까웠습니다."],
  ["평균 오차 (RMSE)", "과거 예측과 실제 판매의 차이를 개수로 나타낸 값입니다. 큰 실수에 더 민감합니다."],
  ["여유 준비 범위 (q90·q95)", "판매가 예상보다 많을 때를 대비해 참고하는 수량입니다. 확정 발주량이나 보장 확률은 아닙니다."],
  ["비교용 이익 점수", "할인 방법끼리 비교하기 위한 계산값입니다. 원화 매출이나 실제 순이익이 아닙니다."],
  ["폐기 처리비", "팔지 못해 버리는 상품 한 개당 드는 추가 처리비입니다. 내 매장에서는 정가의 몇 %인지 선택합니다. 매입 원가와는 별개입니다."],
  ["판매량 단위 확인", "업로드 값이 개수인지, 매출액인지, 크기를 바꾼 수치인지 선택하는 단계입니다. 원래 개수를 알 수 없으면 재고·할인 계산은 시작하지 않습니다."],
];

export default function TermGuide() {
  const [open, setOpen] = useState(false);
  return <><button className="term-guide-trigger" onClick={() => setOpen(true)}>용어 쉽게 보기</button>{open && <div className="term-guide-backdrop" onClick={() => setOpen(false)}><section className="term-guide" role="dialog" aria-modal="true" aria-label="분석 용어 설명" onClick={(event) => event.stopPropagation()}><div className="term-guide__header"><div><small>쉬운 말 안내</small><h2>화면에 나온 말이 궁금할 때</h2></div><button onClick={() => setOpen(false)} aria-label="닫기">×</button></div><dl>{terms.map(([name, meaning]) => <div key={name}><dt>{name}</dt><dd>{meaning}</dd></div>)}</dl></section></div>}</>;
}
