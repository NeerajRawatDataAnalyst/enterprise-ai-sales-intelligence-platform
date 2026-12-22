import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

/** Every call goes to the same origin with the session cookie. The header lets the API reject cross-site posts. */
export async function api<T>(path: string, init: { method?: string; json?: unknown; body?: BodyInit; signal?: AbortSignal } = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "sales-portal" };
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method: init.method ?? "GET", headers, body: init.json !== undefined ? JSON.stringify(init.json) : init.body, signal: init.signal, credentials: "same-origin" });
  } catch (e) {
    if (init.signal?.aborted) throw e;
    throw new ApiError(0, "The server could not be reached. Check your connection and try again.");
  }
  if (!res.ok) {
    if (res.status === 401 && path !== "/me") window.dispatchEvent(new Event("session-ended"));
    let message = res.status >= 502 ? "The service is not available right now. Try again in a moment." : "Something went wrong. Try again.";
    try {
      const { detail } = (await res.json()) as { detail?: unknown };
      if (typeof detail === "string") message = detail;
      else if (Array.isArray(detail)) message = "Some of the values are not valid.";
    } catch { /* not JSON, for example a proxy error page */ }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

export interface Loaded<T> { data: T | null; error: string; loading: boolean; reload: () => void }

/** Loads a path and reloads when it changes. The last result stays available meanwhile, so charts dim instead of blanking. */
export function useApi<T>(path: string | null): Loaded<T> {
  const [state, setState] = useState<{ data: T | null; error: string; loading: boolean }>({ data: null, error: "", loading: path !== null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (path === null) return;
    const abort = new AbortController();
    setState((s) => ({ ...s, loading: true, error: "" }));
    api<T>(path, { signal: abort.signal })
      .then((data) => setState({ data, error: "", loading: false }))
      .catch((e: Error) => { if (!abort.signal.aborted) setState({ data: null, error: e.message, loading: false }); });
    return () => abort.abort();
  }, [path, tick]);
  return { ...state, reload: useCallback(() => setTick((t) => t + 1), []) };
}
