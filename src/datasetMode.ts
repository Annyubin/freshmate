import { createContext, useContext } from "react";

// Which world a screen is showing: the dunnhumby demo or the signed-in store's own upload.
export type DatasetMode = "demo" | "user";
// today: the server's current date (Asia/Seoul, YYYY-MM-DD) shown as the decision date on every page.
export const DatasetContext = createContext<{ mode: DatasetMode; label: string; today: string }>({ mode: "demo", label: "데모 과거 사례", today: "" });
export const todayLabel = (today: string) => today ? `${Number(today.slice(5, 7))}.${Number(today.slice(8, 10))}` : "—";
export const useDataset = () => useContext(DatasetContext);
