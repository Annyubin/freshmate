import { createContext, useContext } from "react";

// Which world a screen is showing: the dunnhumby demo or the signed-in store's own upload.
export type DatasetMode = "demo" | "user";
export const DatasetContext = createContext<{ mode: DatasetMode; label: string }>({ mode: "demo", label: "dunnhumby 과거 사례" });
export const useDataset = () => useContext(DatasetContext);
