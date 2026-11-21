import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import Dashboard from "./SpecDashboard";
import AuthScreen from "./AuthScreen";
import UserDashboard from "./UserDashboard";
import { currentSession, signOut, type Session } from "./auth";
import "./dashboard.css";
import "./spec-dashboard.css";
import "./product-detail.css";
import "./pilot-pipeline-tools.css";
import "./analysis-extensions.css";
import "./historical-evaluation.css";
import "./fresh-palette.css";
import "./product-catalog.css";
import "./product-catalog-page.css";
import "./auth.css";
import "./store-preferences.css";
import "./term-guide.css";
import "./discount-results.css";

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [view, setView] = useState<"loading" | "auth" | "demo" | "user">("loading");
  useEffect(() => { void currentSession().then((value) => { setSession(value); setView(value ? "user" : "auth"); }); }, []);
  if (view === "loading") return null;
  if (view === "user" && session) return <UserDashboard session={session} onSignOut={() => { signOut(); setSession(null); setView("auth"); }} onDemo={() => setView("demo")} />;
  if (view === "demo") return <Dashboard onLogin={() => setView(session ? "user" : "auth")} />;
  return <AuthScreen onLogin={(value) => { setSession(value); setView("user"); }} onDemo={() => setView("demo")} />;
}
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
