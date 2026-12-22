import { Fragment, lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Icon } from "./components/icons";
import { Page, Problem } from "./components/ui";
import { words } from "./format";
import Login from "./pages/Login";
import { SessionProvider, useSession } from "./session";
import type { Me } from "./types";

const AREAS = [
  { path: "/executive", title: "Executive dashboard", perm: "dashboard:executive", page: lazy(() => import("./pages/Executive")) },
  { path: "/sales", title: "Sales analytics", perm: "analytics:sales", page: lazy(() => import("./pages/Sales")) },
  { path: "/accounts", title: "Account analytics", perm: "analytics:accounts", page: lazy(() => import("./pages/Accounts")) },
  { path: "/products", title: "Product analytics", perm: "analytics:products", page: lazy(() => import("./pages/Products")) },
  { path: "/assistant", title: "AI assistant", perm: "ai:sales", page: lazy(() => import("./pages/Assistant")) },
  { path: "/upload", title: "Data upload", perm: "data:upload", page: lazy(() => import("./pages/Upload")) },
  { path: "/pipeline", title: "Pipeline monitoring", perm: "pipeline:view", page: lazy(() => import("./pages/Pipeline")) },
  { path: "/admin", title: "Administration", perm: "admin:manage", page: lazy(() => import("./pages/Admin")) },
];
const GROUPS: [string, string[]][] = [["Dashboards", ["/executive", "/sales", "/accounts", "/products"]], ["Assistant", ["/assistant"]], ["Operations", ["/upload", "/pipeline", "/admin"]]];
const DASHBOARDS = new Set(["/executive", "/sales", "/accounts", "/products"]);

/** Hides what the API would refuse. Convenience only: the API and the data layer enforce every permission. */
function Allowed({ me, perm, children }: { me: Me; perm: string; children: ReactNode }) {
  return me.permissions.includes(perm) ? children : <Page title="Not available"><Problem message="Your role does not include this area. Ask an administrator if you need it." /></Page>;
}

function Shell({ me }: { me: Me }) {
  const { signOut } = useSession();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const mine = AREAS.filter((a) => me.permissions.includes(a.perm));
  const title = AREAS.find((a) => a.path === pathname)?.title;
  useEffect(() => { document.title = title ? `${title} · Sales Intelligence` : "Sales Intelligence"; }, [title]);
  return (
    <div className="shell">
      <aside className={open ? "side open" : "side"}>
        <div className="brand"><img src="/icon.svg" alt="" width="32" /><span>Sales Intelligence<small>Global Retail Distribution</small></span>
          <button className="menu" aria-expanded={open} onClick={() => setOpen(!open)}>Menu</button></div>
        <nav aria-label="Main">
          {GROUPS.map(([group, paths]) => [group, mine.filter((a) => paths.includes(a.path))] as const).filter(([, items]) => items.length).map(([group, items]) => <Fragment key={group}><h3>{group}</h3>{items.map((a) => <NavLink key={a.path} to={{ pathname: a.path, search: DASHBOARDS.has(a.path) && DASHBOARDS.has(pathname) ? search : "" }} onClick={() => setOpen(false)}><Icon name={a.path} />{a.title}</NavLink>)}</Fragment>)}
        </nav>
        <div className="profile"><b>{me.name}</b><small>{me.email}</small><small>{words(me.role)} · {me.markets ? me.markets.join(", ") : "All markets"}</small>
          <button onClick={() => void signOut().finally(() => navigate("/login"))}>Sign out</button></div>
      </aside>
      <main>
        <Suspense fallback={<div className="loading" role="status"><span className="spinner" aria-hidden />Loading…</div>}>
          <Routes>
            {AREAS.map((a) => <Route key={a.path} path={a.path} element={<Allowed me={me} perm={a.perm}><a.page /></Allowed>} />)}
            <Route path="/login" element={<Navigate to="/" replace />} />
            <Route path="/" element={<Navigate to={mine[0]!.path} replace />} />
            <Route path="*" element={<Page title="Page not found"><p className="muted">Choose an area from the menu.</p></Page>} />
          </Routes>
        </Suspense>
        <p className="synthetic">Portfolio demonstration. Global Retail Distribution Group is fictional and all data is synthetic.</p>
      </main>
    </div>
  );
}

function Gate() {
  const { me, ready, error, refresh } = useSession();
  if (!ready) return <div className="loading" role="status"><span className="spinner" aria-hidden />Loading…</div>;
  if (error) return <div className="login"><Problem message={error} retry={() => void refresh()} /></div>;
  if (!me) return <Routes><Route path="/login" element={<Login />} /><Route path="*" element={<Navigate to="/login" replace />} /></Routes>;
  return <Shell me={me} />;
}

export default function App() {
  return <SessionProvider><Gate /></SessionProvider>;
}
