import { useState } from "react";
import { authConfigured, signIn, signUp, type Session } from "./auth";

export default function AuthScreen({ onLogin, onDemo }: { onLogin: (session: Session) => void; onDemo: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [signup, setSignup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      if (signup) { await signUp(email, password); setMessage("가입 요청이 완료됐습니다. 이메일 확인이 설정돼 있다면 메일을 확인해 주세요."); }
      else onLogin(await signIn(email, password));
    } catch (error) { setMessage(error instanceof Error ? error.message : "로그인에 실패했습니다."); }
    finally { setBusy(false); }
  }
  return <main className="auth-screen"><div className="auth-card"><img src="/logo.png" alt="싱싱비책" /><h1>내 매장 분석 시작하기</h1><p>로그인하면 판매량 예측, 발주 준비량, 할인 계산을 볼 수 있습니다. 처음 로그인한 뒤 폐기 처리비를 정가 대비 비율로 선택할 수 있습니다.</p>
    {authConfigured ? <form onSubmit={(event) => void submit(event)}><label>이메일<input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label><label>비밀번호<input type="password" required minLength={6} value={password} onChange={(event) => setPassword(event.target.value)} /></label><button className="spec-solid" disabled={busy}>{busy ? "처리 중…" : signup ? "회원가입" : "로그인"}</button></form> : <p role="alert">Supabase 설정 전입니다. .env에 프로젝트 URL과 공개 키를 입력해 주세요.</p>}
    {message && <p role="status">{message}</p>}{authConfigured && <button className="auth-link" onClick={() => { setSignup(!signup); setMessage(""); }}>{signup ? "로그인으로 돌아가기" : "계정 만들기"}</button>}<button className="auth-link" onClick={onDemo}>dunnhumby 데모 보기 →</button></div></main>;
}
