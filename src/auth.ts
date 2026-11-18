export type Session = { access_token: string; refresh_token: string; expires_at?: number; user: { id: string; email?: string } };
const rawUrl = import.meta.env.VITE_SUPABASE_URL?.trim();
const url = rawUrl?.replace(/\/(rest|auth|storage)\/v1\/?$/i, "").replace(/\/$/, "");
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
const storageKey = "freshmate-session";
export const authConfigured = Boolean(url && key);

async function authRequest(path: string, body: object, token?: string) {
  if (!authConfigured) throw new Error(".env에 Supabase URL과 공개 키를 입력해 주세요.");
  const response = await fetch(`${url}/auth/v1/${path}`, { method: "POST", headers: {
    apikey: key, "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }, body: JSON.stringify(body) });
  const result = await response.json();
  if (!response.ok) {
    if (result.code === "over_email_send_rate_limit" || result.msg === "email rate limit exceeded")
      throw new Error("Supabase의 확인 메일 발송 한도에 도달했습니다. 잠시 후 실제로 받을 수 있는 이메일로 다시 시도해 주세요.");
    throw new Error(result.msg || result.error_description || result.message || "인증 요청에 실패했습니다.");
  }
  return result;
}

export async function signIn(email: string, password: string): Promise<Session> {
  const session = await authRequest("token?grant_type=password", { email, password }) as Session & { expires_in?: number };
  session.expires_at = session.expires_at || Math.floor(Date.now() / 1000) + (session.expires_in || 3600);
  localStorage.setItem(storageKey, JSON.stringify(session));
  return session;
}

export async function signUp(email: string, password: string) {
  return authRequest("signup", { email, password });
}

export function signOut() { localStorage.removeItem(storageKey); }

export async function currentSession(): Promise<Session | null> {
  const saved = localStorage.getItem(storageKey);
  if (!saved || !authConfigured) return null;
  try {
    let session = JSON.parse(saved) as Session;
    if (session.expires_at && session.expires_at * 1000 < Date.now() + 60_000) {
      session = await authRequest("token?grant_type=refresh_token", { refresh_token: session.refresh_token }) as Session & { expires_in?: number };
      session.expires_at = session.expires_at || Math.floor(Date.now() / 1000) + ((session as Session & { expires_in?: number }).expires_in || 3600);
      localStorage.setItem(storageKey, JSON.stringify(session));
    }
    const response = await fetch(`${url}/auth/v1/user`, { headers: { apikey: key, Authorization: `Bearer ${session.access_token}` } });
    if (!response.ok) throw new Error("세션 만료");
    return session;
  } catch { signOut(); return null; }
}

export async function authHeaders(): Promise<Record<string, string>> {
  const session = await currentSession();
  if (!session) throw new Error("다시 로그인해 주세요.");
  return { Authorization: `Bearer ${session.access_token}` };
}
