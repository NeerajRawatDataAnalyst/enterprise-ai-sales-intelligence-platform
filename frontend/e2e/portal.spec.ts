import { expect, test, type Page } from "@playwright/test";

const SHOTS = process.env.SCREENSHOTS; // a folder; when set, real screenshots of the running app are saved there
const shot = async (page: Page, name: string) => {
  if (!SHOTS) return;
  await page.evaluate(() => { window.scrollTo(0, 0); (document.activeElement as HTMLElement | null)?.blur(); });
  await page.mouse.move(0, 0);
  await page.screenshot({ path: `${SHOTS}/${name}.png` });
};
const signIn = async (page: Page, name: RegExp) => { await page.goto("/"); await page.getByRole("button", { name }).click(); await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible(); };
const go = (page: Page, name: string) => page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }).click();

/** The README banner: the real executive dashboard, cropped below its first row of charts, under a title. */
async function cover(page: Page) {
  if (!SHOTS) return;
  await page.setViewportSize({ width: 1570, height: 900 });
  await page.waitForTimeout(500); // charts resize
  const box = (await page.getByRole("region", { name: "Revenue by market" }).first().boundingBox())!;
  const image = (await page.screenshot({ clip: { x: 0, y: 0, width: 1570, height: Math.ceil(box.y + box.height + 14) } })).toString("base64");
  const frame = await page.context().newPage();
  await frame.setViewportSize({ width: 1600, height: 800 });
  await frame.setContent(`<body style="margin:0;height:800px;background:linear-gradient(160deg,#10233f,#1c4a86);font-family:'Segoe UI',system-ui,sans-serif;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:26px">
    <div style="width:1400px"><div style="font-size:44px;font-weight:650;letter-spacing:-.01em">Enterprise AI Sales Intelligence Platform</div>
    <div style="font-size:22px;color:#c9d8ea;margin-top:6px">Dashboards, a data pipeline and governed AI agents for sales teams. Portfolio project with synthetic data.</div></div>
    <img src="data:image/png;base64,${image}" style="width:1400px;border-radius:12px;box-shadow:0 18px 50px #0008"></body>`);
  await frame.screenshot({ path: `${SHOTS}/dashboard-cover.png` });
  await frame.close();
  await page.setViewportSize({ width: 1600, height: 900 });
}

test("an administrator can use every area", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !m.text().includes("401")) errors.push(m.text()); });
  await page.goto("/");
  await expect(page.getByRole("button", { name: /Avery Admin/ })).toBeVisible();
  await shot(page, "09-sign-in");
  await signIn(page, /Avery Admin/);
  await expect(page.getByText("Total revenue")).toBeVisible();
  await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();
  await shot(page, "01-executive-overview");
  await cover(page);
  for (const [area, text, name] of [["Sales analytics", "Underperforming", "02-sales-analytics"], ["Account analytics", "Needs attention", "03-account-analytics"], ["Product analytics", "Unusual invoice prices", "04-product-analytics"]] as const) {
    await go(page, area);
    await expect(page.getByText(text).first()).toBeVisible();
    await expect(page.locator(".recharts-surface").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await shot(page, name);
  }
  await go(page, "Administration");
  await expect(page.getByRole("button", { name: "analyst@grdg.example" })).toBeVisible();
  await page.getByRole("tab", { name: "Roles" }).click();
  await expect(page.getByText("data:margin")).toBeVisible();
  await shot(page, "08-administration");
  await page.getByRole("tab", { name: "Audit log" }).click();
  await expect(page.getByText("auth.sign_in").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("filters change the figures, survive navigation and match the API", async ({ page }) => {
  await signIn(page, /Avery Admin/);
  const revenue = page.locator(".tile", { hasText: "Total revenue" }).locator("strong");
  const all = await revenue.textContent();
  await page.getByRole("combobox", { name: "Market" }).selectOption("DE");
  await expect(revenue).not.toHaveText(all!);
  await go(page, "Sales analytics");
  await expect(page.getByRole("combobox", { name: "Market" })).toHaveValue("DE");
  await expect(page.getByRole("region", { name: "Revenue by category" })).toBeVisible();
  const api = await (await page.request.get("/api/dashboards/sales?market=DE")).json();
  await expect(revenue).toHaveText(`$${(api.summary.revenue_usd / 1e6).toFixed(2)}M`);
  await go(page, "Product analytics");
  await page.getByRole("region", { name: "Units sold by month" }).getByRole("button", { name: "Show table" }).click();
  await expect(page.getByRole("table", { name: "Units and price by month" }).getByRole("row")).toHaveCount(13);
});

test("the assistant answers from data and writes a downloadable report", async ({ page }) => {
  await signIn(page, /Logan Leadership/);
  await go(page, "AI assistant");
  await page.getByRole("button", { name: "Which distributors are underperforming?" }).click();
  await expect(page.getByText(/figures match the data/).first()).toBeVisible({ timeout: 60_000 });
  await shot(page, "05-ai-assistant");
  await page.getByRole("tab", { name: "Automated Reporting Agent" }).click();
  await page.getByRole("button", { name: /Create report/ }).click();
  await expect(page.getByRole("heading", { name: "Headline figures" })).toBeVisible({ timeout: 60_000 });
  if (SHOTS) {
    await page.getByRole("region", { name: "Preview" }).evaluate((e) => e.scrollIntoView({ block: "start" }));
    await page.screenshot({ path: `${SHOTS}/10-weekly-report.png` });
  }
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: /as xlsx/ }).first().click();
  expect((await download).suggestedFilename()).toMatch(/^weekly-sales-.*\.xlsx$/);
});

test("an analyst uploads a file and sees it refused or loaded", async ({ page }) => {
  await signIn(page, /Ari Analyst/);
  await expect(page.getByRole("link", { name: "Administration" })).toHaveCount(0);
  await go(page, "Data upload");
  const file = `demo_sales_${Date.now()}.csv`; // unique, so results of earlier runs cannot satisfy the checks below
  const csv = "txn_id,txn_date,distributor_code,account_code,sku,qty,unit_price,discount_pct,currency\n" + `E2E${Date.now()},2026-11-30,D001,A0001,NO-SUCH-PRODUCT,1,2.50,0,USD\n`;
  await page.getByLabel("Choose files").setInputFiles([{ name: file, mimeType: "text/csv", buffer: Buffer.from(csv) }, { name: "wrong_layout.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n1,2\n") }]);
  await expect(page.getByRole("cell", { name: "Accepted", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Rejected", exact: true })).toBeVisible();
  await shot(page, "07-data-upload");
  await page.getByRole("button", { name: "Run the pipeline now" }).click();
  await expect(page.getByRole("region", { name: "Rejected rows" }).first()).toContainText(file, { timeout: 80_000 });
  await expect(page.getByRole("region", { name: "Validation results" }).first()).toContainText("Unknown product");
  await page.getByRole("region", { name: "Runs" }).first().getByRole("row").last().getByRole("button").click(); // the first load ever made
  await expect(page.getByRole("region", { name: "Validation results" }).first()).toContainText("Duplicate record");
  await shot(page, "06-pipeline-monitoring");
});

test("a sales manager sees only their markets, on a phone too", async ({ page }) => {
  await signIn(page, /Morgan Manager/);
  await expect(page.getByLabel("Market").locator("option")).toHaveText(["All my markets", "Germany", "United Kingdom"]);
  await page.goto("/admin");
  await expect(page.getByRole("alert")).toContainText("does not include this area");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/sales");
  await expect(page.getByText("Total revenue")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await shot(page, "11-mobile");
});
