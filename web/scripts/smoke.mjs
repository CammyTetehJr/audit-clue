// Click-through smoke test: npm run smoke (needs the API and dev server running). Never submits an accusation.
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const results = [];
const check = (name, ok, detail = "") => results.push(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: "new", defaultViewport: { width: 1440, height: 900 } });
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
const text = () => page.evaluate(() => document.body.innerText);
const clickText = async (selector, label) => {
  const handles = await page.$$(selector);
  for (const h of handles) if ((await h.evaluate((el) => el.textContent.trim())).startsWith(label)) { await h.click(); return true; }
  return false;
};

// Overview
await page.goto(BASE + "/", { waitUntil: "networkidle0" });
check("overview loads", (await text()).includes("Cases to review"));

// Cases: list, tabs, keyboard
await page.goto(BASE + "/cases/p-00019/supplier_payments_redirected", { waitUntil: "networkidle0" });
check("case opens", (await text()).includes("Callum E. Northwood"));
check("proof shows evidenced", (await text()).includes("Evidenced"));
await clickText(".tabs button", "Ledger entries");
await sleep(300);
check("ledger tab", (await page.$$(".table tbody tr")).length > 10);
await clickText(".tabs button", "People involved");
await sleep(300);
check("people involved tab", (await text()).includes("No document ties them"));
await clickText(".tabs button", "Accusation");
await sleep(300);
check("accusation tab shows status for accused case", (await text()).includes("Accused on"));
await page.keyboard.press("j");
await sleep(800);
check("j moves to next case", page.url().includes("p-00343"), page.url());

// Document drawer from a proof link, closed with Escape
await clickText(".tabs button", "Summary");
await sleep(500);
const opened = await clickText(".evidence-links button", "");
await page.waitForSelector(".drawer", { timeout: 5000 }).catch(() => null);
check("evidence link opens drawer", opened && !!(await page.$(".drawer")));
await sleep(1500);
check("drawer shows a document", !!(await page.$(".drawer iframe, .drawer img, .drawer table")));
await page.keyboard.press("Escape");
await sleep(300);
check("escape closes drawer", !(await page.$(".drawer")));

// Citation markers open documents. While Gemini is still writing, the template shows first: wait for the final summary.
await page.waitForSelector(".cite button", { timeout: 90000 }).catch(() => null);
const cite = await page.$(".cite button");
if (cite) { await cite.click(); await sleep(500); check("citation opens drawer", !!(await page.$(".drawer"))); await page.keyboard.press("Escape"); }
else check("citation markers present", false);

// Search filters the list
await page.type('input[aria-label="Search cases"]', "nora");
await sleep(300);
const found = await page.$$eval(".master-item", (items) => items.map((i) => i.textContent.toLowerCase()));
check("case search filters", found.length > 0 && found.every((t) => t.includes("nora")), `${found.length} results`);

// Runs: replay streams events
await page.goto(BASE + "/runs", { waitUntil: "domcontentloaded" });
await sleep(2500);
check("runs page shows summary", (await text()).includes("Summary"));
await clickText(".segmented button", "25x");
await sleep(1200);
const midway = await page.$eval(".panel-head .tertiary", (el) => el.textContent).catch(() => "");
await sleep(5000);
const later = await page.$eval(".panel-head .tertiary", (el) => el.textContent).catch(() => "");
check("replay streams events", midway !== later || later.includes("56"), `${midway} -> ${later}`);
await clickText(".group > button", "Leads from the ledger");
await sleep(300);
check("activity group expands", (await page.$$(".group-items .activity")).length > 5);

// Switching to another finished run shows it complete in the first frame, never an empty one
const runItems = await page.$$(".master-item");
if (runItems.length > 1) {
  await runItems[1].click();
  const firstFrame = await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() =>
    resolve([...document.querySelectorAll(".step strong")].map((x) => x.textContent).join("/")))));
  check("switching runs renders complete at once", !/^(0\/)*0$/.test(firstFrame), firstFrame);
}

// Start-run modal opens and cancels without starting
await clickText(".page-head .btn", "Start a run");
await sleep(300);
check("start run modal opens", !!(await page.$(".modal")));
await page.keyboard.press("Escape");
await sleep(300);
check("modal closes", !(await page.$(".modal")));

// People filters and the old /cleared link
await page.goto(BASE + "/cleared", { waitUntil: "networkidle0" });
check("/cleared redirects to people", page.url().includes("/people?status=cleared"), page.url());
check("cleared filter shows suppliers", (await text()).includes("Suppliers cleared"));
await clickText(".segmented button", "Cases");
await sleep(300);
const expectedCases = (await (await fetch(BASE + "/api/people")).json()).filter((p) => p.status === "case").length;
const shownCases = (await page.$$(".table tbody tr.clickable")).length;
check("cases filter", shownCases === expectedCases, `${shownCases} of ${expectedCases}`);

// The product name in the sidebar goes home
await page.click(".sidebar .product");
await sleep(500);
check("product name navigates to overview", new URL(page.url()).pathname === "/" && (await text()).includes("Cases to review"), page.url());

// Smoothness: no layout shift on first load or refresh (CLS above 0.05 fails)
const stable = await browser.newPage();
await stable.setViewport({ width: 1440, height: 900 });
await stable.evaluateOnNewDocument(() => {
  window.__cls = 0;
  new PerformanceObserver((l) => l.getEntries().forEach((e) => { if (!e.hadRecentInput) window.__cls += e.value; })).observe({ type: "layout-shift", buffered: true });
});
for (const path of ["/", "/cases/p-00105/fake_deliveries", "/runs", "/people"]) {
  for (const step of ["load", "refresh"]) {
    if (step === "load") await stable.goto(BASE + path, { waitUntil: "networkidle0" });
    else await stable.reload({ waitUntil: "networkidle0" });
    await sleep(1200);
    const cls = await stable.evaluate(() => window.__cls);
    check(`no layout shift on ${step} of ${path}`, cls < 0.05, `CLS ${cls.toFixed(3)}`);
  }
}

check("no browser errors", errors.length === 0, errors.slice(0, 3).join(" | "));
console.log(results.join("\n"));
await browser.close();
if (results.some((r) => r.startsWith("FAIL"))) process.exit(1);
