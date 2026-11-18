import UploadAnalysis from "./UploadAnalysis";
import type { Session } from "./auth";

export default function UserDashboard({ session, onSignOut, onDemo }: {
  session: Session; onSignOut: () => void; onDemo: () => void;
}) {
  return <div className="spec-app"><header className="spec-top"><div className="spec-top__brand"><img className="user-brand" src="/logo.png" alt="싱싱비책" /><strong>내 매장 분석</strong></div><nav aria-label="계정 메뉴"><span>{session.user.email}</span><button onClick={onDemo}>dunnhumby 데모</button><button onClick={onSignOut}>로그아웃</button></nav></header><main className="spec-main"><section className="spec-hero"><div><span>MY STORE · UPLOAD ANALYSIS</span><h1>내 판매 데이터 분석</h1><p>업로드한 데이터로 수요예측, 초기재고, 가격탄력성, 할인 시나리오를 확인하세요.</p></div></section><UploadAnalysis /></main></div>;
}
