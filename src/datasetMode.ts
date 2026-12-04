import { createContext, useContext } from "react";

// Which world a screen is showing: the dunnhumby demo or the signed-in store's own upload.
export type DatasetMode = "demo" | "user";
// today: the decision date shown on every page — the server's current date (Asia/Seoul) for a store upload,
// the selected base date (예측 기준일) for the demo.
export const DatasetContext = createContext<{ mode: DatasetMode; label: string; today: string }>({ mode: "demo", label: "데모 과거 사례", today: "" });
export const todayLabel = (today: string) => today ? `${Number(today.slice(5, 7))}.${Number(today.slice(8, 10))}` : "—";
/** Page caption: "오늘 12.4" for my store, "기준일 2018.2.21" for the demo. */
export const dateCaption = (mode: DatasetMode, today: string) => mode === "demo"
  ? `기준일 ${today ? `${today.slice(0, 4)}.${Number(today.slice(5, 7))}.${Number(today.slice(8, 10))}` : "—"}`
  : `오늘 ${todayLabel(today)}`;
/** Holiday window label: "Christmas T+1" → "Christmas D+1", "NewYear T+0" → "NewYear D-day". */
export const holidayLabel = (text?: string | null) => (text || "").replace(/\bT([+-]\d+)\b/g, (_match, offset: string) => Number(offset) === 0 ? "D-day" : `D${offset}`);
export const useDataset = () => useContext(DatasetContext);
