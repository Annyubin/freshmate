import type { Item } from "./SpecDashboard";
import HistoricalEvaluation from "./HistoricalEvaluation";

const number = (value?: number | null, digits = 1) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

export default function AccuracyDetails({ items, selected, onSelect }: { items: Item[]; selected: string; onSelect: (id: string) => void }) {
  const item = items.find((entry) => entry.id === selected) || items[0];
  return <><section className="spec-card spec-accuracy-table"><h2>품목별 과거 예측 평가</h2><div className="spec-accuracy-table__scroll"><table><thead><tr><th>품목</th><th>하루 평균 실제</th><th>예측 오차율</th><th>평균 오차</th><th>다음 날 예측</th></tr></thead><tbody>{items.map((entry) => <tr key={entry.id} className={entry.id === item?.id ? "selected" : ""} onClick={() => onSelect(entry.id)}><td>{entry.id}</td><td>{number(entry.actualMean)}개</td><td>{entry.wape == null ? "계산 불가" : `${number(entry.wape)}%`}</td><td>{number(entry.rmse, 2)}개</td><td>{number(entry.qBase)}개</td></tr>)}</tbody></table></div><p className="spec-fineprint">예측 오차율은 낮을수록 좋고, 평균 오차는 실제 판매 개수와의 차이입니다. 과거 140일을 비교했습니다. 이 표는 같은 이름의 시계열을 합친 상품 분류별 오차입니다. 원본 결과 파일의 전체 분류 합산 WAPE는 35.8%입니다. 반면 모델 보고서의 핵심 단품 시계열 WAPE는 약 71.6%입니다. 두 값은 집계 단위가 달라 직접 비교할 수 없습니다. 핵심 단품의 7일 이동평균 기준선은 약 78.6%입니다. 해당 기간 실제 판매가 0개인 분류는 비율을 계산할 수 없습니다. 행을 선택하면 아래 그래프가 바뀝니다.</p></section><HistoricalEvaluation item={item} /></>;
}




