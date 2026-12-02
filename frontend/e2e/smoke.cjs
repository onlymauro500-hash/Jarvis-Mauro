// End-to-end smoke test against the real stack: API + worker + scheduler + PostgreSQL + built SPA.
// Starts the three processes on a throwaway database, drives Chromium, then shuts everything down.
const { chromium } = require("playwright");
const { spawn, execSync } = require("child_process");
const path = require("path");
const assert = require("assert");

const root = path.join(__dirname, "..", "..");
const backend = path.join(root, "backend");
const DB = process.env.JARVIS_E2E_DATABASE_URL || "postgresql://jarvis:jarvis@127.0.0.1:5432/jarvis_e2e";
const PORT = 8765;
const BASE = `http://127.0.0.1:${PORT}`;
const SHOTS = process.env.JARVIS_E2E_SHOTS; // optional dir for screenshots

const env = { ...process.env, JARVIS_DATABASE_URL: DB, JARVIS_SCHEDULER_TICK: "1", JARVIS_ENV: "development" };
const py = path.join(backend, ".venv", "bin", "python");

function start(args) {
  const p = spawn(py, args, { cwd: backend, env, stdio: ["ignore", "ignore", "pipe"] });
  p.stderr.on("data", (d) => { if (process.env.E2E_VERBOSE) process.stderr.write(d); });
  return p;
}

async function waitHealthy() {
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(`${BASE}/api/v1/health`)).ok) return; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error("API did not become healthy");
}

(async () => {
  execSync(`psql "${DB}" -qc "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"`);
  const procs = [start(["-m", "uvicorn", "--factory", "jarvis.api.app:app_factory", "--port", String(PORT)])];
  let browser;
  try {
    await waitHealthy();
    procs.push(start(["-m", "jarvis.worker"]), start(["-m", "jarvis.scheduler"]));
    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: SHOTS ? 2 : 1, timezoneId: "Europe/Madrid" });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });

    // 1. owner setup
    await page.goto(BASE);
    await page.getByText("Configura JARVIS").waitFor();
    await page.getByLabel("Tu nombre").fill("Mauro");
    await page.getByLabel("Email").fill("mauro@example.com");
    await page.getByLabel("Contraseña").fill("una-clave-segura-123");
    await page.getByRole("button", { name: "Crear cuenta" }).click();
    await page.getByText(/, Mauro\./).waitFor();
    console.log("✓ owner account created, dashboard visible");

    // 2. quick-add task from Home appears in the Tasks page
    await page.getByLabel("Añadir tarea rápida").fill("Revisar el presupuesto");
    await page.getByRole("button", { name: "Añadir" }).click();
    await page.getByRole("link", { name: "Tasks" }).click();
    await page.getByText("Revisar el presupuesto").waitFor();
    assert.strictEqual(new URL(page.url()).pathname, "/tasks");
    console.log("✓ quick-add task persisted");

    // 3. reminder due now -> scheduler enqueues -> worker delivers -> notification (browser not involved)
    const now = new Date(Date.now() - 60000);
    const pad = (n) => String(n).padStart(2, "0");
    const local = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
    await page.getByLabel("Texto del recordatorio").fill("Llamar a Manu");
    await page.getByLabel("Cuándo").fill(local);
    await page.getByRole("button", { name: "Programar" }).click();
    await page.getByRole("link", { name: "Home" }).click();
    await page.locator(".list li.unread", { hasText: "Llamar a Manu" }).waitFor({ timeout: 30000 });
    console.log("✓ reminder delivered by cloud worker as notification");

    // 4. History shows the job with its log
    await page.getByRole("link", { name: "History" }).click();
    await page.locator(".job-list .s-succeeded").first().waitFor();
    await page.locator(".job-list .row-button").first().click();
    await page.locator(".events li", { hasText: "succeeded" }).waitFor();
    console.log("✓ job history and event log visible");

    // 5. reload keeps the session and the URL; pending modules are labelled honestly
    await page.goto(`${BASE}/research`);
    await page.getByText(/En construcción · Fase 11/).waitFor();
    console.log("✓ deep link + session survive reload; pending module labelled");

    if (SHOTS) {
      await page.getByRole("link", { name: "Home" }).click();
      await page.waitForTimeout(1200);
      await page.screenshot({ path: path.join(SHOTS, "home-desktop.png") });
      const m = await browser.newContext({ ...require("playwright").devices["iPhone 13"], timezoneId: "Europe/Madrid", storageState: await ctx.storageState() });
      const mp = await m.newPage();
      await mp.goto(BASE);
      await mp.getByText(/, Mauro\./).waitFor();
      await mp.waitForTimeout(1200);
      await mp.screenshot({ path: path.join(SHOTS, "home-mobile.png") });
    }

    // 6. PWA basics
    const manifest = await (await fetch(`${BASE}/manifest.webmanifest`)).json();
    assert.strictEqual(manifest.display, "standalone");
    assert.ok((await fetch(`${BASE}/icon-512.png`)).ok && (await fetch(`${BASE}/sw.js`)).ok);
    console.log("✓ PWA manifest, icons and service worker served");

    assert.deepStrictEqual(errors, [], `browser errors: ${errors.join("; ")}`);
    console.log("E2E OK");
  } finally {
    if (browser) await browser.close();
    procs.forEach((p) => p.kill("SIGTERM"));
  }
})().catch((e) => { console.error("E2E FAILED:", e); process.exit(1); });
