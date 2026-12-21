#!/usr/bin/env node
/*
 * Checks the configuration editor in a browser (Playwright, Chromium):
 *
 * - the editor of one file on the documentation pages of apps.json,
 *   rooms.json and netdrives.json, English and German, at 1280 and 390
 *   pixels width: the page reads text first, then the example with the
 *   editor; nothing is wider than the window; "Edit this example" puts the
 *   example in the form, which writes it back unchanged and downloads it;
 *   a change shows the problems with exactly the installer's messages
 *   (goldfish_config.py, in the page's language), and the printer address
 *   is built from a Bonjour name; an opened file (button) is checked the
 *   same way; netdrives.json as the bare list of before "version" opens
 *   and is written with "version" and "services";
 * - the page of classroom.json, English and German: "Generate key" in its
 *   editor writes a school key the installer accepts, and the page shows
 *   the fingerprint the installer's checks compute (Device setup shows it);
 * - the page of server.json, English and German: "Generate key" in its
 *   editor writes a pairing key the installer accepts;
 * - the page of desktop.json, English and German: the choices of
 *   "appearance" (style, accent colour, a wallpaper of the selection) are
 *   written as the installer accepts them, and "Default" leaves the key out;
 * - the editor with all files, installer/stick/config-editor.html, opened as a file
 *   with every request blocked (as on the stick): it shows all nine files
 *   and fills them from the examples.
 *
 *     node build/check-site-editor.js [SCREENSHOT_DIR]
 *
 * Needs the npm package playwright or playwright-core in NODE_PATH, a
 * Chromium (Playwright's, or CHROME_PATH=/path/to/chrome) and python3. The
 * site is served from site/ on a local port.
 */
"use strict";

const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");
let playwright;
try {
  playwright = require("playwright");
} catch (e) {
  playwright = require("playwright-core");
}

const REPO = path.resolve(__dirname, "..");
const SITE = path.join(REPO, "site");
const EXAMPLES = path.join(REPO, "installer/stick/examples");
const shots = process.argv[2] || null;
const problems = [];
let checks = 0;

function fail(message) { problems.push(message); }
function ok(condition, message) { checks++; if (!condition) fail(message); }

// The installer's problems of TEXT as TOPIC.json, in LANG.
function installerProblems(topic, text, lang) {
  const code = [
    "import sys",
    "sys.path.insert(0, sys.argv[1])",
    "import goldfish_config as gc",
    "topic, german = sys.argv[2], sys.argv[3] == 'de'",
    "raw = sys.stdin.buffer.read()",
    "try:",
    "    doc = gc.parse(topic + '.json', raw)",
    "    found = gc.check_document(topic, doc)",
    "except gc.ConfigError as error:",
    "    found = error.problems",
    "print('\\n'.join(p.text(german) for p in found))",
  ].join("\n");
  const run = spawnSync("python3", ["-I", "-c", code, path.join(REPO, "system/usr/lib/goldfish"), topic, lang],
    { input: text, encoding: "utf8" });
  if (run.status !== 0) throw new Error(run.stderr);
  return run.stdout.split("\n").filter(Boolean);
}

const TYPES = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
  ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg" };
function serve() {
  const server = http.createServer((req, res) => {
    let file = path.join(SITE, decodeURIComponent(req.url.split(/[?#]/)[0]));
    if (!file.startsWith(SITE)) { res.writeHead(403); res.end(); return; }
    if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, "index.html");
    if (!fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

// What the page writes for its file: the lines of the preview.
async function written(page) {
  return (await page.locator(".gf-editor .topic pre.file span").allTextContents()).join("\n") + "\n";
}
async function shownProblems(page) {
  return page.locator(".gf-editor .topic .problems li").allTextContents();
}

const TEXT = {
  en: { edit: "Edit this example in the form", address: "Address", add: "Add" },
  de: { edit: "Dieses Beispiel im Formular bearbeiten", address: "Adresse", add: "Hinzufügen" },
};

async function checkPage(browser, base, lang, topic, width) {
  const where = `${lang} ${topic}.json at ${width}px`;
  const context = await browser.newContext({ viewport: { width, height: 900 }, acceptDownloads: true,
    locale: lang === "de" ? "de-DE" : "en-US" });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.addInitScript((l) => { try { localStorage.setItem("goldfish-lang", l); } catch (e) { /* none */ } }, lang);
  await page.goto(`${base}/${lang === "de" ? "de/" : ""}config/${topic}/`);
  await page.waitForSelector(`.gf-editor[data-editor="${topic}"] .topic`);
  const example = fs.readFileSync(path.join(EXAMPLES, topic + ".json"), "utf8");

  // Text first, then the example, then the editor.
  const order = await page.evaluate(() => {
    const top = (sel) => { const e = document.querySelector(sel); return e ? e.getBoundingClientRect().top + scrollY : -1; };
    return [top("#purpose"), top("pre[data-example]"), top("#editor"), top(".gf-editor[data-editor]"), top("#mistakes")];
  });
  ok(order.every((v) => v >= 0) && order.every((v, i) => i === 0 || v > order[i - 1]),
    `${where}: the page is not purpose, example, editor, mistakes in this order (${order})`);
  ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    `${where}: the page is wider than the window`);

  // The example in the form, written back unchanged, downloaded.
  await page.getByRole("button", { name: TEXT[lang].edit }).first().click();
  ok(await page.locator(".gf-editor .topic.is-written").count() === 1, `${where}: the example is not in the form`);
  ok(await written(page) === example, `${where}: the example is not written back unchanged:\n${await written(page)}`);
  ok((await shownProblems(page)).length === 0, `${where}: the example shows problems: ${await shownProblems(page)}`);
  ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    `${where}: the form is wider than the window`);
  if (shots && width === 1280 && lang === "de") {
    await page.locator("#editor").scrollIntoViewIfNeeded();
    await page.evaluate(() => scrollBy(0, document.querySelector("pre[data-example] + .ge-load").getBoundingClientRect().top - 120));
    await page.screenshot({ path: path.join(shots, `page-${topic}-${lang}-${width}.png`) });
  }
  if (shots && width === 390) {
    await page.evaluate(() => scrollBy(0, document.querySelector("#editor").getBoundingClientRect().top - 10));
    await page.screenshot({ path: path.join(shots, `page-${topic}-${lang}-${width}.png`) });
  }
  const [download] = await Promise.all([page.waitForEvent("download"),
    page.locator(".gf-editor .topic button.download").click()]);
  ok(download.suggestedFilename() === topic + ".json", `${where}: the download is named ${download.suggestedFilename()}`);
  ok(fs.readFileSync(await download.path(), "utf8") === example, `${where}: the downloaded file differs from the example`);

  // A change: the problems as the installer words them.
  const editor = page.locator(".gf-editor[data-editor]");
  if (topic === "apps") {
    await editor.getByLabel(TEXT[lang].add, { exact: true }).fill("org.gnome.Characters\nGIMP");
  } else if (topic === "rooms") {
    const address = editor.getByLabel(TEXT[lang].address, { exact: true }).first();
    await address.fill("hp-lehrerzimmer");
    ok((await written(page)).includes('"uri": "ipp://hp-lehrerzimmer.local/ipp/print"'),
      `${where}: a Bonjour name does not become ipp://hp-lehrerzimmer.local/ipp/print`);
    ok((await shownProblems(page)).length === 0, `${where}: the Bonjour name shows problems`);
    await address.fill("http://192.168.10.25");
  } else {
    await editor.getByLabel(TEXT[lang].address, { exact: true }).first().fill("smb://server.school.example/{user}$ x");
  }
  const after = await written(page);
  const expected = installerProblems(topic, after, lang);
  const shown = await shownProblems(page);
  ok(expected.length > 0 && JSON.stringify(shown) === JSON.stringify(expected),
    `${where}: after a change the page shows ${JSON.stringify(shown)}, the installer ${JSON.stringify(expected)}`);
  ok(await page.locator(".gf-editor .topic button.download").isDisabled(), `${where}: a file with problems can be downloaded`);

  // An opened file is checked the same way.
  const broken = example.replace(/\n}\n$/, ",\n}\n");
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "goldfish-editor-"));
  fs.writeFileSync(path.join(tmp, topic + ".json"), broken);
  await page.locator('.gf-editor[data-editor] input[type="file"]').setInputFiles(path.join(tmp, topic + ".json"));
  await page.waitForTimeout(300);
  const report = await page.locator(".gf-editor .report li li").allTextContents();
  const refused = installerProblems(topic, broken, lang);
  ok(JSON.stringify(report) === JSON.stringify(refused),
    `${where}: an opened broken file shows ${JSON.stringify(report)}, the installer ${JSON.stringify(refused)}`);
  if (topic === "netdrives") {
    const old = JSON.stringify(JSON.parse(example).services, null, 2) + "\n";
    fs.writeFileSync(path.join(tmp, topic + ".json"), old);
    await page.locator('.gf-editor[data-editor] input[type="file"]').setInputFiles(path.join(tmp, topic + ".json"));
    await page.waitForTimeout(300);
    ok(await written(page) === example, `${where}: the bare list of services is not written as {version, services}:\n${await written(page)}`);
    ok((await shownProblems(page)).length === 0, `${where}: the bare list of services shows problems`);
    // The personal drive: at most one; marking another moves the mark.
    const marks = page.locator(".gf-editor[data-editor]").getByLabel(/^(Personal drive|Persönliches Laufwerk)/);
    ok(await marks.count() === 3, `${where}: not one "personal drive" box per drive (${await marks.count()})`);
    await marks.nth(1).check();
    const moved = JSON.parse(await written(page)).services[0].drives;
    ok(moved[0].personal === undefined && moved[1].personal === true, `${where}: the personal mark did not move: ${JSON.stringify(moved)}`);
    ok((await shownProblems(page)).length === 0, `${where}: the moved personal mark shows problems`);
    if (shots && width === 1280) {
      await marks.nth(1).scrollIntoViewIfNeeded();
      await page.evaluate(() => scrollBy(0, 150));
      await page.screenshot({ path: path.join(shots, `page-netdrives-personal-${lang}-${width}.png`) });
    }
    await marks.nth(1).uncheck();
    ok(!(await written(page)).includes('"personal"'), `${where}: unmarking does not remove "personal"`);
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  ok(errors.length === 0, `${where}: errors in the browser: ${errors.join("; ")}`);
  await context.close();
}

// The page of classroom.json: the key generator of its editor.
async function checkClassroomPage(browser, base, lang) {
  const where = `${lang} classroom.json`;
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, acceptDownloads: true,
    locale: lang === "de" ? "de-DE" : "en-US" });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.addInitScript((l) => { try { localStorage.setItem("goldfish-lang", l); } catch (e) { /* none */ } }, lang);
  await page.goto(`${base}/${lang === "de" ? "de/" : ""}config/classroom/`);
  await page.waitForSelector('.gf-editor[data-editor="classroom"] .topic');
  await page.getByRole("button", { name: lang === "de" ? "Schlüssel erzeugen" : "Generate key" }).click();
  await page.waitForFunction(() => /BEGIN OPENSSH PRIVATE KEY/.test(document.querySelector(".gf-editor .topic pre.file").textContent));
  const file = await written(page);
  ok((await shownProblems(page)).length === 0, `${where}: a generated key shows problems: ${await shownProblems(page)}`);
  ok(installerProblems("classroom", file, lang).length === 0,
    `${where}: the installer refuses the generated key: ${installerProblems("classroom", file, lang)}`);
  const run = spawnSync("python3", ["-I", "-c", [
    "import json, sys",
    "sys.path.insert(0, sys.argv[1])",
    "import goldfish_config as gc",
    "print(gc.school_key_fingerprint(json.load(sys.stdin)['private_key']))"].join("\n"),
  path.join(REPO, "system/usr/lib/goldfish")], { input: file, encoding: "utf8" });
  const fingerprint = run.stdout.trim();
  await page.waitForTimeout(300);
  const shownPrint = await page.locator(".gf-editor .topic").textContent();
  ok(run.status === 0 && fingerprint.startsWith("SHA256:") && shownPrint.includes(fingerprint),
    `${where}: the page does not show the fingerprint ${fingerprint} ${run.stderr}`);
  ok(await page.locator(".gf-editor .topic button.download").isEnabled(), `${where}: the generated key cannot be downloaded`);
  if (shots) await page.screenshot({ path: path.join(shots, `page-classroom-${lang}-1280.png`), fullPage: true });
  ok(errors.length === 0, `${where}: errors in the browser: ${errors.join("; ")}`);
  await context.close();
}

// The page of server.json: the pairing key generator and the server's name.
async function checkServerPage(browser, base, lang) {
  const where = `${lang} server.json`;
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, acceptDownloads: true,
    locale: lang === "de" ? "de-DE" : "en-US" });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.addInitScript((l) => { try { localStorage.setItem("goldfish-lang", l); } catch (e) { /* none */ } }, lang);
  await page.goto(`${base}/${lang === "de" ? "de/" : ""}config/server/`);
  await page.waitForSelector('.gf-editor[data-editor="server"] .topic');
  await page.getByRole("button", { name: lang === "de" ? "Schlüssel erzeugen" : "Generate key" }).click();
  await page.waitForFunction(() => /"key": "[A-Za-z0-9+\/]{43}="/.test(document.querySelector(".gf-editor .topic pre.file").textContent));
  const name = page.locator(".gf-editor .topic input").nth(1);
  await name.fill("r12-01");
  const file = await written(page);
  ok(JSON.parse(file).server === "r12-01", `${where}: the server's name is not written:\n${file}`);
  ok((await shownProblems(page)).length === 0, `${where}: a generated key shows problems: ${await shownProblems(page)}`);
  ok(installerProblems("server", file, lang).length === 0,
    `${where}: the installer refuses the generated key: ${installerProblems("server", file, lang)}`);
  ok(await page.locator(".gf-editor .topic button.download").isEnabled(), `${where}: the generated key cannot be downloaded`);
  if (shots) {
    await page.locator("#editor").scrollIntoViewIfNeeded();
    await page.evaluate(() => scrollBy(0, document.querySelector("#editor").getBoundingClientRect().top - 20));
    await page.screenshot({ path: path.join(shots, `page-server-${lang}-1280.png`) });
  }
  ok(errors.length === 0, `${where}: errors in the browser: ${errors.join("; ")}`);
  await context.close();
}

// The page of desktop.json: the three choices of "appearance".
async function checkDesktopPage(browser, base, lang) {
  const where = `${lang} desktop.json`;
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: lang === "de" ? "de-DE" : "en-US" });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.addInitScript((l) => { try { localStorage.setItem("goldfish-lang", l); } catch (e) { /* none */ } }, lang);
  await page.goto(`${base}/${lang === "de" ? "de/" : ""}config/desktop/`);
  await page.waitForSelector('.gf-editor[data-editor="desktop"] .topic');
  const editor = page.locator(".gf-editor[data-editor]");
  const names = lang === "de" ? ["Stil", "Akzentfarbe", "Hintergrundbild der Auswahl"] : ["Style", "Accent colour", "Wallpaper of the selection"];
  await editor.getByLabel(names[0], { exact: true }).selectOption("dark");
  await editor.getByLabel(names[1], { exact: true }).selectOption("teal");
  await editor.getByLabel(names[2], { exact: true }).selectOption("mountains-sunset");
  let file = await written(page);
  ok(JSON.stringify(JSON.parse(file).appearance) === JSON.stringify({ style: "dark", accent: "teal", wallpaper: "mountains-sunset" }),
    `${where}: the choices are not written as "appearance":\n${file}`);
  ok((await shownProblems(page)).length === 0 && installerProblems("desktop", file, lang).length === 0,
    `${where}: the choices show problems: ${await shownProblems(page)} ${installerProblems("desktop", file, lang)}`);
  if (shots) {
    await editor.getByLabel(names[0], { exact: true }).scrollIntoViewIfNeeded();
    await page.evaluate(() => scrollBy(0, 200));
    await page.screenshot({ path: path.join(shots, `page-desktop-appearance-${lang}-1280.png`) });
  }
  for (const name of names) await editor.getByLabel(name, { exact: true }).selectOption("");
  file = await written(page);
  ok(!("appearance" in JSON.parse(file)), `${where}: "Default" everywhere does not leave "appearance" out:\n${file}`);
  ok(errors.length === 0, `${where}: errors in the browser: ${errors.join("; ")}`);
  await context.close();
}

async function checkStandalone(browser) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  const errors = [], requests = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await context.route("**/*", (route) => {
    const url = route.request().url();
    if (url.startsWith("file:")) return route.continue();
    requests.push(url);
    return route.abort();
  });
  await page.goto("file://" + path.join(REPO, "installer/stick/config-editor.html") + "#de");
  await page.waitForSelector(".topic");
  ok(await page.locator(".topic").count() === 9, "editor.html: it does not show the nine files");
  const files = fs.readdirSync(EXAMPLES).filter((n) => n.endsWith(".json")).map((n) => path.join(EXAMPLES, n));
  await page.locator("#picker").setInputFiles(files);
  await page.waitForTimeout(500);
  ok(await page.locator(".topic.is-written").count() === files.length, "editor.html: the examples are not all opened");
  ok(await page.locator("#zipstate").textContent().then((t) => t.startsWith("Erst die Fehler beheben: admin.json")),
    "editor.html: the example admin.json (change-me) does not block the ZIP");
  ok(requests.length === 0, `editor.html: the page made requests: ${requests.join(", ")}`);
  ok(errors.length === 0, `editor.html: errors in the browser: ${errors.join("; ")}`);
  if (shots) await page.screenshot({ path: path.join(shots, "editor-all-de-1280.png") });
  await context.close();
}

(async () => {
  if (shots) fs.mkdirSync(shots, { recursive: true });
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await playwright.chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
  try {
    for (const lang of ["en", "de"]) {
      for (const topic of ["apps", "rooms", "netdrives"]) {
        for (const width of [1280, 390]) {
          await checkPage(browser, base, lang, topic, width);
        }
      }
    }
    for (const lang of ["en", "de"]) {
      await checkClassroomPage(browser, base, lang);
      await checkServerPage(browser, base, lang);
      await checkDesktopPage(browser, base, lang);
    }
    await checkStandalone(browser);
  } finally {
    await browser.close();
    server.close();
  }
  if (problems.length) {
    console.log("The configuration editor in the browser:\n");
    problems.forEach((p) => console.log("- " + p));
    process.exit(1);
  }
  console.log(`Configuration editor in the browser: ${checks} checks passed (apps, rooms, netdrives, the keys of classroom and server, the appearance of desktop.json; English and German; 1280 and 390 px; the editor with all files offline).`);
})().catch((e) => { console.error(e); process.exit(1); });
