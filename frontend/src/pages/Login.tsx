import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, useApi } from "../api";
import { Data, Problem } from "../components/ui";
import { words } from "../format";
import { useSession } from "../session";

const ERRORS: Record<string, string> = {
  domain: "Use your company Google Workspace account.", not_registered: "Your account is not registered for this portal. Ask an administrator for access.",
  expired: "The sign-in took too long. Please try again.", cancelled: "Sign-in was cancelled.", google_unavailable: "Google could not complete the sign-in. Please try again.",
};
interface Config { mode: "dev" | "google"; demo_users: { email: string; name: string; role: string }[] }

export default function Login() {
  const config = useApi<Config>("/auth/config");
  const { refresh } = useSession();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState("");
  const code = params.get("error");

  async function devLogin(email: string) {
    try { await api("/auth/dev-login", { method: "POST", json: { email } }); await refresh(); navigate("/"); }
    catch (e) { setError((e as Error).message); }
  }
  const message = error || (code ? ERRORS[code] ?? "Sign-in failed. Please try again." : "");
  return (
    <div className="login"><div className="card">
      <img src="/icon.svg" alt="" /><h1>Sales Intelligence</h1><p className="muted">Global Retail Distribution Group</p>
      {message && <Problem message={message} />}
      <Data of={config}>{(c) => c.mode === "google" ? <a className="button primary" href="/api/auth/login" style={{ display: "block" }}>Sign in with Google</a> : (
        <div style={{ display: "grid", gap: 8 }}>
          <p>Local development sign-in. Choose a demo user:</p>
          {c.demo_users.map((u) => <button key={u.email} onClick={() => void devLogin(u.email)}>{u.name}<small>{words(u.role)}</small></button>)}
        </div>)}</Data>
      <p className="muted" style={{ fontSize: 12 }}>Portfolio demonstration with synthetic data. The company is fictional.</p>
    </div></div>
  );
}
