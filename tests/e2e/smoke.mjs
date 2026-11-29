// Click-through smoke test of the workbench in Chrome. Expectations come from the API, so it runs on any engagement.
// Never submits an accusation and never starts a run.
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE_URL ?? "http://localhost:8000";
const CHROME = process.env.CHROME_PATH ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const results = [];
const check = (name, ok, detail = "") => results.push(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const api = async (path) => (await fetch(BASE + path)).json();

const cases = await api("/api/cases");
const runs = await api("/api/runs");
const casePath = (c) => `/cases/${c.person_id}/${c.scheme}`;

const browser = await puppeteer.launch({ executablePath: CHROME, headless: "new", defaultViewport: { width: 1440, height: 900 } });
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
const text = () => page.evaluate(() => document.body.innerText);
const clickText = async (selector, label) => {
  for (const h of await page.$$(selector)) if ((await h.evaluate((el) => el.textContent.trim())).startsWith(label)) { await h.click(); return true; }
  return false;
};

// Overview
await page.goto(BASE + "/", { waitUntil: "networkidle0" });
check("overview loads", (await text()).includes("Cases to review"));

if (cases.length) {
  // Case file: tabs, accusation state, keyboard
  const [first, second] = cases;
  await page.goto(BASE + casePath(first), { waitUntil: "networkidle0" });
  check("case opens", (await text()).includes(first.name));
  await clickText(".tabs button", "Ledger entries");
  await sleep(300);
  check("ledger tab lists entries", (await page.$$(".table tbody tr")).length > 0);
  await clickText(".tabs button", "People involved");
  await sleep(300);
  check("people involved tab", (await page.$$(".table tbody tr")).length > 0);
  await clickText(".tabs button", "Accusation");
  await sleep(300);
  const expected = first.accusation ? "Accused on" : "Review accusation";
  check("accusation tab shows the right state", (await text()).includes(expected), expected);
  if (second) {
    await page.keyboard.press("j");
    await sleep(800);
    check("j moves to the next case", page.url().endsWith(casePath(second)), page.url());
  }

  // Documents open in a drawer and close with Escape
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

  // Citation markers in the summary open documents (the template shows first while Gemini writes)
  await page.waitForSelector(".cite button", { timeout: 90000 }).catch(() => null);
  const cite = await page.$(".cite button");
  if (cite) { await cite.click(); await sleep(500); check("citation opens drawer", !!(await page.$(".drawer"))); await page.keyboard.press("Escape"); }
  else check("citation markers present", false);

  // Search filters the list
  const term = first.name.split(" ")[0].toLowerCase();
  await page.type('input[aria-label="Search cases"]', term);
  await sleep(300);
  const found = await page.$$eval(".master-item", (items) => items.map((i) => i.textContent.toLowerCase()));
  check("case search filters", found.length > 0 && found.every((t) => t.includes(term)), `${found.length} results`);
}

// Runs: a replay streams events, and switching runs never shows an empty frame
await page.goto(BASE + "/runs", { waitUntil: "domcontentloaded" });
await sleep(2500);
if (runs.length) {
  check("runs page shows summary", (await text()).includes("Summary"));
  await clickText(".segmented button", "25x");
  await sleep(300);
  const midway = await page.$eval(".panel-head .tertiary", (el) => el.textContent).catch(() => "");
  await sleep(5000);
  const later = await page.$eval(".panel-head .tertiary", (el) => el.textContent).catch(() => "");
  check("replay streams events", midway !== later, `${midway} -> ${later}`);
  await clickText(".group > button", "Leads from the ledger");
  await sleep(300);
  check("activity group expands", (await page.$$(".group-items .activity")).length > 0);
  const items = await page.$$(".master-item");
  if (items.length > 1) {
    await items[1].click();
    const firstFrame = await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() =>
      resolve([...document.querySelectorAll(".step strong")].map((x) => x.textContent).join("/")))));
    check("switching runs renders complete at once", !/^(0\/)*0$/.test(firstFrame), firstFrame);
  }
}

// Start-run dialog opens and cancels without starting
await clickText(".page-head .btn", "Start a run");
await sleep(300);
check("start run dialog opens", !!(await page.$(".modal")));
await page.keyboard.press("Escape");
await sleep(300);
check("dialog closes", !(await page.$(".modal")));

// People filters and the old /cleared link
await page.goto(BASE + "/cleared", { waitUntil: "networkidle0" });
check("/cleared redirects to people", page.url().includes("/people?status=cleared"), page.url());
await clickText(".segmented button", "Cases");
await sleep(300);
const expectedCases = (await api("/api/people")).filter((p) => p.status === "case").length;
const shownCases = (await page.$$(".table tbody tr.clickable")).length;
check("cases filter", shownCases === expectedCases, `${shownCases} of ${expectedCases}`);

// Ask the ledger opens with its suggested questions, or says what it needs (no question is sent)
await page.goto(BASE + "/ask", { waitUntil: "networkidle0" });
check("ask the ledger opens", (await page.$$(".ask-examples .link-button")).length > 0 || (await text()).includes("not set up"));

// The product name goes home
await page.click(".sidebar .product");
await sleep(500);
check("product name navigates to overview", new URL(page.url()).pathname === "/", page.url());

// Keyboard: Ctrl+K opens the command menu, typing filters, Enter opens, Escape closes; G then C goes to Cases
const chord = async (key) => { await page.keyboard.down("Control"); await page.keyboard.press(key); await page.keyboard.up("Control"); };
await chord("k");
await sleep(300);
check("command menu opens with Ctrl+K", !!(await page.$(".command")));
await page.keyboard.press("Escape");
await sleep(200);
check("escape closes the command menu", !(await page.$(".command")));
if (cases.length) {
  await chord("k");
  await sleep(300);
  await page.keyboard.type(cases[0].name);
  await sleep(300);
  await page.keyboard.press("Enter");
  await sleep(800);
  check("command menu opens a case", page.url().endsWith(casePath(cases[0])), page.url());
}
await page.goto(BASE + "/", { waitUntil: "networkidle0" });
await page.keyboard.press("g");
await page.keyboard.press("c");
await sleep(600);
check("G then C goes to Cases", new URL(page.url()).pathname.startsWith("/cases"), page.url());

// No layout shift on first load or refresh (CLS above 0.05 fails)
const stable = await browser.newPage();
await stable.setViewport({ width: 1440, height: 900 });
await stable.evaluateOnNewDocument(() => {
  window.__cls = 0;
  new PerformanceObserver((l) => l.getEntries().forEach((e) => { if (!e.hadRecentInput) window.__cls += e.value; })).observe({ type: "layout-shift", buffered: true });
});
for (const path of ["/", ...(cases.length ? [casePath(cases[0])] : []), "/runs", "/people"]) {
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
