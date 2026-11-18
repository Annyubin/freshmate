import { useState } from "react";
import type { Item } from "./SpecDashboard";

export type Snapshot = { source: string; scope: string; items: Item[] };

export default function SnapshotImport({ onImport }: { onImport: (value: Snapshot) => void }) {
  const [error, setError] = useState("");
  async function load(file?: File) {
    if (!file) return;
    try {
      const value: Snapshot = JSON.parse(await file.text());
      if (!Array.isArray(value.items) || !value.items.length || !value.items.every((item) => typeof item.id === "string" && Array.isArray(item.daily) && Array.isArray(item.policies))) throw new Error("대시보드 결과 JSON 형식이 아닙니다.");
      setError(""); onImport(value);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "파일을 읽지 못했습니다."); }
  }
  return <section className="spec-card spec-snapshot-import"><h2>결과 스냅샷 임시로 보기</h2><p>기존 화면의 JSON 가져오기 기능입니다. 파일을 선택하면 현재 브라우저 화면에만 적용되고 새로고침하면 저장된 사례 결과로 돌아갑니다.</p><label className="spec-outline">대시보드 JSON 선택<input type="file" accept="application/json,.json" onChange={(event) => void load(event.target.files?.[0])} /></label>{error && <p role="alert">{error}</p>}</section>;
}
