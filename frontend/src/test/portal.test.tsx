import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { executive, filters, me, mockApi, open, Status } from "./helpers";

const base = { "/filters": filters, "/dashboards/executive": executive };

describe("sign-in", () => {
  it("signs a demo user in and lands on their first page", async () => {
    let signedIn = false;
    const calls = mockApi({ ...base, "/me": () => (signedIn ? me("administrator") : new Status(401, "Sign in")), "/auth/config": { mode: "dev", demo_users: [{ email: "a@grdg.example", name: "Avery", role: "administrator" }] }, "/auth/dev-login": () => { signedIn = true; return { ok: true }; } });
    open("/executive");
    await userEvent.click(await screen.findByRole("button", { name: /Avery/ }));
    expect(await screen.findByRole("heading", { name: "Executive dashboard" })).toBeInTheDocument();
    expect(new Headers(calls.find((c) => c.url === "/api/auth/dev-login")!.init.headers).get("X-Requested-With")).toBe("sales-portal");
  });
  it("offers Google only, and explains a refused account", async () => {
    mockApi({ "/me": new Status(401, ""), "/auth/config": { mode: "google", demo_users: [] } });
    open("/login?error=not_registered");
    expect(await screen.findByRole("link", { name: "Sign in with Google" })).toHaveAttribute("href", "/api/auth/login");
    expect(screen.getByRole("alert")).toHaveTextContent("not registered");
  });
  it("signs out", async () => {
    const calls = mockApi({ ...base, "/me": me("administrator"), "/auth/logout": { ok: true }, "/auth/config": { mode: "google", demo_users: [] } });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
    expect(calls.some((c) => c.url === "/api/auth/logout" && c.init.method === "POST")).toBe(true);
  });
  it("returns to sign-in when the session ends", async () => {
    mockApi({ "/me": me("administrator"), "/filters": filters, "/dashboards/executive": new Status(401, "Sign in to continue."), "/auth/config": { mode: "google", demo_users: [] } });
    open("/executive");
    expect(await screen.findByRole("link", { name: "Sign in with Google" })).toBeInTheDocument();
  });
});

describe("navigation", () => {
  it("shows only the areas a role may use", async () => {
    mockApi({ "/me": me("analyst"), "/filters": filters });
    open("/admin");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["Sales analytics", "Product analytics", "AI assistant", "Data upload", "Pipeline monitoring"]);
    expect(await screen.findByRole("alert")).toHaveTextContent("does not include this area");
  });
  it("handles an unknown address", async () => {
    mockApi({ "/me": me("analyst") });
    open("/nowhere");
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });
});

describe("executive dashboard", () => {
  it("renders figures from the API and hides margin when it is not sent", async () => {
    mockApi({ ...base, "/me": me("administrator") });
    open("/executive");
    expect((await screen.findAllByText("$1.24M")).length).toBeGreaterThan(0);
    expect(screen.getByText("95.4%")).toBeInTheDocument();
    expect(screen.getByText("Falling Foods")).toBeInTheDocument();
    expect(screen.queryByText("Gross margin")).not.toBeInTheDocument();
  });
  it("shows the first rows of a long table and the rest on request", async () => {
    const top = Array.from({ length: 8 }, (_, i) => ({ ...executive.attention[0], account_id: `A${i}`, account_name: `Account ${i}`, reasons: undefined }));
    mockApi({ "/filters": filters, "/me": me("administrator"), "/dashboards/accounts": { summary: executive.summary, top: [], declining: top, growing: [], attention: [] } });
    open("/accounts");
    const card = within((await screen.findAllByRole("region", { name: "Largest declines" }))[0]!);
    expect(card.queryByText("Account 7")).not.toBeInTheDocument();
    await userEvent.click(card.getByRole("button", { name: "Show all 8" }));
    expect(card.getByText("Account 7")).toBeInTheDocument();
  });
  it("offers every chart as a table", async () => {
    mockApi({ ...base, "/me": me("administrator") });
    open("/executive");
    await userEvent.click(within(await screen.findByRole("region", { name: "Monthly revenue" })).getByRole("button", { name: "Show table" }));
    expect(screen.getByRole("table", { name: "Monthly revenue" })).toHaveTextContent("Nov 26");
  });
  it("sends filters to the API", async () => {
    const calls = mockApi({ ...base, "/me": me("administrator") });
    open("/executive");
    await userEvent.selectOptions(await screen.findByLabelText("Market"), "GB");
    await userEvent.selectOptions(screen.getByLabelText("Period"), "quarter");
    await waitFor(() => expect(calls.at(-1)!.url).toBe("/api/dashboards/executive?start=2026-07-01&end=2026-09-30&market=GB"));
  });
  it("shows an error and recovers on retry", async () => {
    let fail = true;
    mockApi({ ...base, "/me": me("administrator"), "/dashboards/executive": () => (fail ? new Status(504, "The query took too long. Narrow the filters.") : executive) });
    open("/executive");
    expect(await screen.findByRole("alert")).toHaveTextContent("took too long");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Falling Foods")).toBeInTheDocument();
  });
});

describe("assistant", () => {
  const agents = { mode: "offline", agents: [{ key: "sales", title: "Sales Intelligence Agent", description: "d", examples: ["Which markets lead?"], tools: ["get_sales_summary"] }] };
  it("labels offline mode, shows evidence and warns about unsupported figures", async () => {
    mockApi({ "/me": me("analyst"), "/agents": agents, "/agents/sales/ask": { text: "**US** led with $9.9M", mode: "offline", model: "", grounding: { checked: 1, unsupported: ["$9.9M"], ok: false }, calls: [{ tool: "get_market_performance", args: {}, ms: 3, is_error: false, data: {} }] } });
    open("/assistant");
    expect(await screen.findByText("Offline mode.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Which markets lead?" }));
    expect(await screen.findByText(/Not found in the data: \$9.9M/)).toBeInTheDocument();
    expect(screen.getByText("get_market_performance")).toBeInTheDocument();
  });
  it("does not run HTML, load images or follow links from an answer", async () => {
    mockApi({ "/me": me("analyst"), "/agents": agents, "/agents/sales/ask": { text: "<img src=x onerror=alert(1)> [x](javascript:alert(1)) ![pixel](https://evil.example/?q=secret) [click](https://evil.example)", mode: "claude", model: "m", grounding: { checked: 0, unsupported: [], ok: true }, calls: [] } });
    const { container } = open("/assistant");
    await userEvent.type(await screen.findByLabelText("Your question"), "hi{Enter}");
    await screen.findByText("No figures to check");
    expect(container.querySelector(".md img")).toBeNull();
    expect(container.querySelector(".md a")).toBeNull();
  });
  it("keeps the question when the request fails", async () => {
    mockApi({ "/me": me("analyst"), "/agents": agents, "/agents/sales/ask": new Status(429, "Too many AI requests.") });
    open("/assistant");
    await userEvent.type(await screen.findByLabelText("Your question"), "hello there{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many");
    expect(screen.getByLabelText("Your question")).toHaveValue("hello there");
  });
});

describe("upload", () => {
  it("reports each file and starts the pipeline", async () => {
    const calls = mockApi({ "/me": me("analyst"), "/uploads/formats": [], "/uploads": { files: [{ file: "a.csv", accepted: true, layout: "retail_transactions", rows: 5 }, { file: "b.csv", accepted: false, error: "missing columns: currency" }] }, "/pipeline/run": { status: "started" }, "/pipeline/runs": { running: true, runs: [] } });
    open("/upload");
    await userEvent.upload(await screen.findByLabelText("Choose files"), [new File(["x"], "a.csv"), new File(["y"], "b.csv")]);
    expect(await screen.findByText("5 rows, recognised as Retail transactions")).toBeInTheDocument();
    expect(screen.getByText("missing columns: currency")).toBeInTheDocument();
    expect((calls.find((c) => c.url === "/api/uploads")!.init.body as FormData).getAll("files")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Run the pipeline now" }));
    expect(await screen.findByText(/A run is in progress/)).toBeInTheDocument();
  });
});
