import { createContext, use, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError } from "./api";
import type { Me } from "./types";

interface Session { me: Me | null; ready: boolean; error: string; refresh: () => Promise<void>; signOut: () => Promise<void> }
const Ctx = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try { setMe(await api<Me>("/me")); setError(""); }
    catch (e) { setMe(null); setError(e instanceof ApiError && e.status !== 401 ? e.message : ""); }
    finally { setReady(true); }
  }, []);
  const signOut = useCallback(async () => {
    try { await api("/auth/logout", { method: "POST" }); } finally { setMe(null); }
  }, []);

  useEffect(() => {
    void refresh();
    const ended = () => setMe(null);
    window.addEventListener("session-ended", ended);
    return () => window.removeEventListener("session-ended", ended);
  }, [refresh]);

  return <Ctx value={useMemo(() => ({ me, ready, error, refresh, signOut }), [me, ready, error, refresh, signOut])}>{children}</Ctx>;
}

export function useSession(): Session {
  const s = use(Ctx);
  if (!s) throw new Error("useSession needs SessionProvider");
  return s;
}
