import { createContext, useContext } from "react";

// Which world a screen is showing: the dunnhumby demo or the signed-in store's own upload.
export type DatasetMode = "demo" | "user";
// today: the forecast base date (예측 기준일) shown on every page — the selected date for the demo,
// the last day of the uploaded sales for my store. Both modes use the same caption.
export const DatasetContext = createContext<{ mode: DatasetMode; label: string; today: string }>({ mode: "demo", label: "데모 과거 사례", today: "" });
export const todayLabel = (today: string) => today ? `${Number(today.slice(5, 7))}.${Number(today.slice(8, 10))}` : "—";
/** Page caption: "기준일 2018.2.21" (demo) / "기준일 2026.11.27" (my store). */
export const dateCaption = (_mode: DatasetMode, today: string) =>
  `기준일 ${today ? `${today.slice(0, 4)}.${Number(today.slice(5, 7))}.${Number(today.slice(8, 10))}` : "—"}`;
/** Holiday window label: "Christmas T+1" → "Christmas D+1", "NewYear T+0" → "NewYear D-day". */
export const holidayLabel = (text?: string | null) => (text || "").replace(/\bT([+-]\d+)\b/g, (_match, offset: string) => Number(offset) === 0 ? "D-day" : `D${offset}`);
export const useDataset = () => useContext(DatasetContext);
