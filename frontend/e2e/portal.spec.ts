import { expect, test, type Page } from "@playwright/test";

const SHOTS = process.env.SCREENSHOTS; // a folder; when set, real screenshots of the running app are saved there
const shot = async (page: Page, name: string, fullPage = false) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage }); };
const signIn = async (page: Page, name: RegExp) => { await page.goto("/"); await page.getByRole("button", { name }).click(); await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible(); };
const go = (page: Page, name: string) => page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }).click();

test("an administrator can use every area", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !m.text().includes("401")) errors.push(m.text()); });
  await page.goto("/");
  await expect(page.getByRole("button", { name: /Avery Admin/ })).toBeVisible();
  await shot(page, "login");
  await signIn(page, /Avery Admin/);
  await expect(page.getByText("Total revenue")).toBeVisible();
  await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();
  await shot(page, "executive-dashboard");
  for (const [area, text, name] of [["Sales analytics", "Underperforming", "sales-analytics"], ["Account analytics", "Needs attention", "account-analytics"], ["Product analytics", "Unusual invoice prices", "product-analytics"]] as const) {
    await go(page, area);
    await expect(page.getByText(text).first()).toBeVisible();
    await expect(page.locator(".recharts-surface").first()).toBeVisible();
    await shot(page, name, true);
  }
  await go(page, "Administration");
  await expect(page.getByRole("button", { name: "analyst@grdg.example" })).toBeVisible();
  await page.getByRole("tab", { name: "Roles" }).click();
  await expect(page.getByText("data:margin")).toBeVisible();
  await shot(page, "administration-roles");
  await page.getByRole("tab", { name: "Audit log" }).click();
  await expect(page.getByText("auth.sign_in").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("the assistant answers from data and writes a downloadable report", async ({ page }) => {
  await signIn(page, /Logan Leadership/);
  await go(page, "AI assistant");
  await page.getByRole("button", { name: "Which distributors are underperforming?" }).click();
  await expect(page.getByText(/figures match the data/).first()).toBeVisible({ timeout: 60_000 });
  await shot(page, "ai-assistant");
  await page.getByRole("tab", { name: "Automated Reporting Agent" }).click();
  await page.getByRole("button", { name: /Create report/ }).click();
  await expect(page.getByRole("heading", { name: "Headline figures" })).toBeVisible({ timeout: 60_000 });
  await shot(page, "weekly-report", true);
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
  await shot(page, "data-upload");
  await page.getByRole("button", { name: "Run the pipeline now" }).click();
  await expect(page.getByRole("region", { name: "Rejected rows" }).first()).toContainText(file, { timeout: 80_000 });
  await expect(page.getByRole("region", { name: "Validation results" }).first()).toContainText("Unknown product");
  await page.getByRole("region", { name: "Runs" }).first().getByRole("row").last().getByRole("button").click(); // the first load ever made
  await expect(page.getByRole("region", { name: "Validation results" }).first()).toContainText("Duplicate record");
  await shot(page, "pipeline-monitoring");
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
  await shot(page, "mobile-sales");
});
