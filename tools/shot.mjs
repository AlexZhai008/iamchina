// 无头 Chrome 截图/测试工具（内置浏览器面板无 WebGL 时使用）
// 用法: node tools/shot.mjs <out.png> [hash] [width] [height] [--eval "js"] [--wait ms]
import puppeteer from "puppeteer-core";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const flag = (k, d) => { const i = args.indexOf(k); if (i < 0) return d; const v = args[i + 1]; args.splice(i, 2); return v; };
const evalJs = flag("--eval", null);
const wait = +flag("--wait", 3500);
const base = flag("--base", "http://127.0.0.1:8766/");
const [out = "shot.png", hash = "", w = "1440", h = "900"] = args;
const exe = process.env.CHROME || path.join(os.homedir(), "AppData/Local/Google/Chrome/Application/chrome.exe");

const browser = await puppeteer.launch({
  executablePath: exe, headless: "new",
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-first-run", "--hide-scrollbars", ...(process.env.CHROME_ARGS ? process.env.CHROME_ARGS.split("|") : [])],
});
const page = await browser.newPage();
const mobile = +w < 720;
await page.setViewport({ width: +w, height: +h, deviceScaleFactor: mobile ? 2 : 1, isMobile: mobile, hasTouch: mobile });
const logs = [];
page.on("console", async (m) => { if (["error", "warning"].includes(m.type())) { let t = m.text(); if (t.includes("JSHandle")) { try { t = (await Promise.all(m.args().map((a) => a.evaluate((x) => (x instanceof Error ? x.stack : typeof x === "object" ? JSON.stringify(x)?.slice(0, 300) : String(x)))))).join(" "); } catch {} } logs.push(`[${m.type()}] ${t}`); } });
page.on("pageerror", (e) => logs.push(`[pageerror] ${e.message}`));
page.on("requestfailed", (r) => logs.push(`[reqfail] ${r.url()}`));
page.on("response", (r) => { if (r.status() >= 400) logs.push(`[${r.status()}] ${r.url()}`); });
const t0 = Date.now();
await page.goto(base + (hash ? "#" + hash : ""), { waitUntil: "load", timeout: 90000 });
await page.waitForFunction(() => !document.getElementById("loading"), { timeout: +(process.env.LOADTO||90000) }).catch(() => logs.push("[timeout] loading screen"));
const tLoad = Date.now() - t0;
await new Promise((r) => setTimeout(r, wait));
let evalOut;
if (evalJs) {
  evalOut = await page.evaluate(evalJs);
  await new Promise((r) => setTimeout(r, wait));
}
await page.screenshot({ path: out });
console.log(JSON.stringify({ out, tLoad, evalOut, logs: logs.slice(0, 40) }, null, 1));
await browser.close();
