const { chromium } = require("playwright-core");
const { AxeBuilder } = require("@axe-core/playwright");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { mkdtempSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { resolve, join } = require("node:path");

const root = resolve(__dirname, "../..");
const python = process.env.READING_QA_PYTHON || "python3.12";

async function start(folder, name, seed = false) {
  const args = ["-m", "tracker", "--db", join(folder, name + ".sqlite3")];
  if (seed) {
    const process = spawn(python, [...args, "seed"], { cwd: root, stdio: "ignore" });
    assert.equal((await once(process, "exit"))[0], 0, "Seed failed");
  }
  const process = spawn(python, [...args, "serve", "--port", "0"], { cwd: root, stdio: ["ignore", "pipe", "inherit"] });
  async function attempt() {
    let output = "";
    for await (const chunk of process.stdout) {
      output += chunk;
      const match = output.match(/http:\/\/127\.0\.0\.1:\d+\//);
      if (match) return { url: match[0], process };
    }
    throw new Error("Tracker did not print a local URL");
  }
  return Promise.race([
    attempt(),
    once(process, "exit").then(([code]) => { throw new Error("Tracker exited with code " + code); }),
  ]);
}

async function stop(server) {
  if (!server || server.process.exitCode !== null || server.process.signalCode !== null) return;
  const exited = once(server.process, "exit");
  server.process.kill("SIGINT");
  await exited;
}

async function audit(page, label) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  assert.deepEqual(violations.map(({id, nodes}) => [id, nodes.map(node => node.target)]), [], label);
  console.log(label + " axe audit passed");
}

(async () => {
  const directory = mkdtempSync(join(tmpdir(), "reading-room-qa-"));
  let browser, seed, qa;
  try {
    seed = await start(directory, "seed", true);
    qa = await start(directory, "qa");
    browser = await chromium.launch({ channel: "chrome", executablePath: process.env.READING_QA_CHROME });
    const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.goto(seed.url);
    await page.getByRole("heading", { name: "Your reading room" }).waitFor();
    await audit(page, "Seeded desktop");
    if (process.env.READING_QA_CAPTURE) await page.screenshot({ path: join(root, "docs", "overview.png"), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await audit(page, "Seeded mobile");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    if (process.env.READING_QA_CAPTURE) await page.screenshot({ path: join(directory, "mobile.png"), fullPage: true });
    await page.goto(qa.url);
    await page.getByText("Books marked Reading appear here.").waitFor();
    await page.getByRole("link", { name: "Tags" }).click();
    await page.getByRole("button", { name: "Add tag" }).click();
    await page.getByLabel("Tag name").fill("Nature");
    await audit(page, "Tag editor");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.getByRole("heading", { name: "Nature" }).waitFor();
    await page.getByRole("button", { name: "Rename Nature" }).click();
    await page.getByLabel("Tag name").fill("Field notes");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.getByRole("heading", { name: "Field notes" }).waitFor();
    await page.getByRole("link", { name: "Library" }).click();
    await page.getByRole("button", { name: "Add book" }).click();
    await page.getByLabel("Title", { exact: true }).fill("  ");
    await page.getByLabel("Author", { exact: true }).fill("Fictional Author");
    await page.getByLabel("Page count").fill("200");
    await page.getByLabel("Status", { exact: true }).selectOption("reading");
    await page.getByLabel("Field notes").check();
    await audit(page, "Book editor");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.getByRole("alert").getByText(/Enter a title/).waitFor();
    await page.getByLabel("Title", { exact: true }).fill("A Fictional Book");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.getByRole("heading", { name: "A Fictional Book" }).waitFor();
    await audit(page, "Library");
    async function log(date, pages) {
      await page.getByRole("button", { name: "Log session for A Fictional Book" }).click();
      await page.getByLabel("Reading date").fill(date);
      await page.getByLabel("Pages read").fill(String(pages));
      await page.getByRole("button", { name: "Save", exact: true }).click();
    }
    await log("2026-10-31", 20);
    await page.getByRole("dialog").waitFor({state: "hidden"});
    await page.getByText("20 of 200 pages logged").waitFor();
    await log("2026-10-31", 20);
    await page.getByRole("alert").getByText(/already exists/).waitFor();
    await page.getByLabel("Reading date").fill("2026-11-01");
    await page.getByLabel("Pages read").fill("24");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.getByText("44 of 200 pages logged").waitFor();
    await page.getByRole("button", { name: "Edit A Fictional Book" }).click();
    await page.getByLabel("Status", { exact: true }).selectOption("completed");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.locator(".state").getByText("Completed").waitFor();
    await page.getByRole("button", { name: "Completed", exact: true }).click();
    await page.getByRole("heading", { name: "A Fictional Book" }).waitFor();
    await page.getByRole("link", { name: "History" }).click();
    await page.getByRole("table", { name: "Monthly totals" }).getByRole("row", { name: "November 2026 1 24" }).waitFor();
    await page.getByRole("table", { name: "Monthly totals" }).getByRole("row", { name: "October 2026 1 20" }).waitFor();
    await audit(page, "History");
    await page.route("**/api/journal", route => route.abort());
    await page.reload();
    await page.getByText(/Could not load/).waitFor();
    await page.unroute("**/api/journal");
    await page.getByRole("button", { name: "Reload journal" }).click();
    await page.getByRole("table", { name: "Reading sessions" }).getByRole("row", { name: "2026-11-01 A Fictional Book 24" }).waitFor();
    await stop(qa);
    qa = await start(directory, "qa");
    await page.goto(qa.url + "#history");
    await page.getByRole("table", { name: "Reading sessions" }).getByRole("row", { name: "2026-11-01 A Fictional Book 24" }).waitFor();
    assert.deepEqual(errors, []);
    console.log("Browser workflow passed: blank title, duplicate recovery, month boundary, status, tag creation and renaming, reload recovery and server restart.");
  } finally {
    await browser?.close();
    await Promise.all([stop(seed), stop(qa)]);
    rmSync(directory, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
