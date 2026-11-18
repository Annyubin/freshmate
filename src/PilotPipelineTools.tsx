import { useEffect, useState } from "react";
import ShelfLifeReview from "./ShelfLifeReview";

type Pipeline = { running: boolean; stage: string; error: string | null; log: string[]; completed: string | null };

export default function PilotPipelineTools({ onUpdated }: { onUpdated: () => Promise<void> }) {
  const [state, setState] = useState<Pipeline | null>(null);
  const [message, setMessage] = useState("");
  useEffect(() => { void fetch("/api/pipeline").then((response) => response.ok ? response.json() : null).then(setState).catch(() => setState(null)); }, []);
  useEffect(() => {
    if (!state?.running) return;
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch("/api/pipeline");
        if (!response.ok) throw new Error("분석 상태를 읽지 못했어요.");
        const next: Pipeline = await response.json();
        setState(next);
        if (!next.running && next.stage === "complete") {
          await onUpdated();
          setMessage("사례 분석이 완료되어 새 결과를 화면에 반영했어요.");
        }
      } catch (error) { setMessage(error instanceof Error ? error.message : "분석 서버에 연결하지 못했어요."); }
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [state]);

  async function run(mode: "simulate" | "retrain" | "preprocess") {
    setMessage("");
    try {
      const response = await fetch("/api/pipeline", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error || "분석을 시작하지 못했어요.");
      setState({ running: true, stage: "starting", error: null, log: [], completed: null });
    } catch (error) { setMessage(error instanceof Error ? error.message : "분석 서버에 연결하지 못했어요."); }
  }

  return <section className="spec-card spec-pipeline-tools"><h2>dunnhumby 사례 결과 갱신</h2><p>유통기한 매핑을 검토하거나 기존 예측과 할인 시뮬레이션을 다시 계산할 수 있습니다.</p><div className="spec-pipeline-tools__buttons"><button disabled={state?.running} onClick={() => void run("simulate")}>할인 시뮬레이션 다시 계산</button><button disabled={state?.running} onClick={() => void run("retrain")}>예측 모델부터 재학습</button><button disabled={state?.running} onClick={() => void run("preprocess")}>전처리부터 재생성</button></div>{state?.running && <p role="status">분석 중 · {state.stage}</p>}{state?.error && <p className="spec-pipeline-tools__error">{state.error}</p>}{message && <p role="status">{message}</p>}{Boolean(state?.log?.length) && <details><summary>실행 로그</summary><pre>{state?.log.slice(-20).join("\n")}</pre></details>}<ShelfLifeReview scope="demo" /></section>;
}
