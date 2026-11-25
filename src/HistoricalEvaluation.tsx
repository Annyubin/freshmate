import type { Item } from "./SpecDashboard";
import { useDataset } from "./datasetMode";

const number = (value?: number | null, digits = 1) => value == null || !Number.isFinite(value) ? "—" : new Intl.NumberFormat("ko-KR", { maximumFractionDigits: digits }).format(value);

export default function HistoricalEvaluation({ item }: { item?: Item }) {
  const { label } = useDataset();
  if (!item) return null;
  const rows = item.daily.slice(-30);
  const max = Math.max(1, ...rows.flatMap((row) => row.forecast == null ? [row.actual] : [row.forecast, row.actual])) * 1.15;
  const x = (index: number) => 42 + index * 600 / Math.max(1, rows.length - 1);
  const y = (value: number) => 184 - value / max * 145;
  const line = (key: "forecast" | "actual") => rows.flatMap((row, index) => row[key] == null ? [] : [`${x(index)},${y(row[key] as number)}`]).join(" ");
  return <section className="spec-card spec-historical"><div className="spec-section-heading"><div><h2>최근 30일 예측과 실제 판매</h2><small>{item.id} · {label}</small></div></div><div className="spec-historical__metrics"><span>하루 평균 실제 판매 <strong>{number(item.actualMean)}개</strong></span><span>예측 오차율 <strong>{item.wape == null ? "계산 불가" : `${number(item.wape)}%`}</strong></span><span>큰 오차를 반영한 평균 오차 <strong>{number(item.rmse, 2)}개</strong></span></div><svg viewBox="0 0 680 220" role="img" aria-label="최근 30일 예측과 실제 판매 비교">{[0, 1, 2, 3].map((index) => <line key={index} x1="38" x2="645" y1={40 + index * 48} y2={40 + index * 48} stroke="#e8ede9" />)}<polyline points={line("forecast")} fill="none" stroke="#177455" strokeWidth="2.6" strokeLinejoin="round" /><polyline points={line("actual")} fill="none" stroke="#d16c35" strokeWidth="2.3" strokeLinejoin="round" />{rows.filter((_, index) => index % 7 === 0).map((row, index) => <text key={row.date} x={x(index * 7)} y="213" textAnchor="middle" fill="#718473" fontSize="10">{row.date.slice(5).replace("-", ".")}</text>)}</svg><div className="spec-chart-legend"><span><i className="spec-key spec-key--green" />예측</span><span><i className="spec-key spec-key--orange" />실제 판매</span></div><p className="spec-fineprint">과거 140일 평가 자료 중 마지막 30일입니다. 실제 판매는 예측 이후 관측된 값입니다.</p></section>;
}

