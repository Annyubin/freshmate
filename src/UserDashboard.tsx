import UploadAnalysis from "./UploadAnalysis";
import StorePreferences from "./StorePreferences";
import TermGuide from "./TermGuide";
import type { Session } from "./auth";

export default function UserDashboard({ session, onSignOut, onDemo }: {
  session: Session; onSignOut: () => void; onDemo: () => void;
}) {
  return <div className="spec-app"><header className="spec-top"><div className="spec-top__brand"><img className="user-brand" src="/logo.png" alt="싱싱비책" /><strong>내 매장 분석</strong></div><nav aria-label="계정 메뉴"><span>{session.user.email}</span><TermGuide /><button onClick={onDemo}>dunnhumby 데모</button><button onClick={onSignOut}>로그아웃</button></nav></header><main className="spec-main"><section className="spec-hero"><div><span>MY STORE · UPLOAD ANALYSIS</span><h1>내 판매 데이터 분석</h1><p>판매 자료를 올리면 앞으로의 판매량과 필요한 재고, 할인 시나리오를 살펴볼 수 있습니다.</p></div></section><StorePreferences /><UploadAnalysis /></main></div>;
}
