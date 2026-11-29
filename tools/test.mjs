// 端到端交互测试：node tools/test.mjs [baseUrl]
// 用本机 Chrome（SwiftShader 软件 WebGL）驱动页面，检查搜索、点击、排行、图层、着色、URL 状态和手机布局。
import puppeteer from "puppeteer-core";
import os from "node:os";
import path from "node:path";

const base = process.argv[2] || "http://127.0.0.1:8766/";
const exe = process.env.CHROME || path.join(os.homedir(), "AppData/Local/Google/Chrome/Application/chrome.exe");
const browser = await puppeteer.launch({ executablePath: exe, headless: "new", args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const results = [];
const ok = (name, cond, info = "") => { results.push([cond ? "PASS" : "FAIL", name, info]); console.log(`${cond ? "PASS" : "FAIL"}  ${name}${info ? "  — " + info : ""}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function open(w, h, hash = "") {
  const page = await browser.newPage();
  const mobile = w < 720;
  await page.setViewport({ width: w, height: h, deviceScaleFactor: 1, isMobile: mobile, hasTouch: mobile });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/404|Failed to load resource|AJAXError|ERR_ABORTED/.test(m.text())) errors.push(m.text()); });
  const t0 = Date.now();
  await page.goto(base + (hash ? "#" + hash : ""), { waitUntil: "load" });
  await page.waitForFunction(() => !document.getElementById("loading"), { timeout: 120000 });
  return { page, errors, tLoad: Date.now() - t0 };
}

// ---------- 桌面 ----------
{
  const { page, errors, tLoad } = await open(1440, 900);
  ok("desktop loads", true, `${tLoad} ms (software WebGL)`);
  await page.waitForFunction(() => window.__map.loaded(), { timeout: 60000 }).catch(() => {});

  // 搜索
  await page.focus("#search-input");
  await page.keyboard.type("杭州");
  await sleep(300);
  const items = await page.$$eval("#search-results li", (l) => l.map((x) => x.textContent));
  ok("search shows results", items.length > 0 && items[0].includes("杭州"), items.slice(0, 3).join(" | "));
  await page.keyboard.press("Enter");
  await sleep(2500);
  ok("search → detail panel", await page.$eval("#detail .d-title", (e) => e.textContent).catch(() => "") === "杭州市");
  ok("URL hash has selection", (await page.evaluate(() => location.hash)).includes("s=city:330100"));

  // IATA 搜索
  await page.click("#search-input", { clickCount: 3 });
  await page.keyboard.type("PVG");
  await sleep(300);
  const pvg = await page.$$eval("#search-results li", (l) => l.map((x) => x.textContent));
  ok("search by IATA code", pvg[0]?.includes("浦东"), pvg[0]);
  await page.keyboard.press("Escape");

  // 点击地图（广东省中心）
  await page.evaluate(() => window.__map.jumpTo({ center: [104.5, 34], zoom: 3.6 }));
  await sleep(2500);
  const pt = await page.evaluate(() => { const p = window.__map.project([112.3, 24.9]); return [p.x, p.y]; });
  await page.mouse.move(pt[0], pt[1]);
  await sleep(400);
  const tip = await page.$eval("#tooltip", (e) => (e.hidden ? "" : e.textContent));
  ok("hover tooltip", tip.includes("广东"), tip);
  await page.mouse.click(pt[0], pt[1]);
  await sleep(800);
  ok("click province → detail", (await page.$eval("#detail .d-title", (e) => e.textContent)) === "广东省");
  const rows = await page.$$eval("#detail .kv .row", (r) => r.length);
  ok("detail has metric rows with year/rank", rows >= 10, `${rows} rows`);
  const srcLinks = await page.$$eval("#detail a[data-src]", (a) => a.length);
  ok("detail cites sources", srcLinks > 0, `${srcLinks} links`);

  // 着色
  await page.evaluate(() => window.__ui.setMetric("gdp_pc"));
  await sleep(1200);
  ok("choropleth legend visible", await page.$eval("#legend", (e) => !e.hidden && e.textContent.includes("人均")));

  // 排行
  await page.keyboard.press("Escape");
  await page.click("#btn-rank");
  await sleep(500);
  const r1 = await page.$$eval("#rank-list li", (l) => l.map((x) => x.textContent));
  ok("ranking lists provinces", r1.length >= 30, r1[0]);
  await page.click('#rank-level button[data-level="airport"]');
  await sleep(300);
  const r2 = await page.$$eval("#rank-list li", (l) => l.map((x) => x.textContent));
  ok("airport ranking", r2.length > 10 && /浦东|白云|首都|大兴/.test(r2[0]), r2[0]);
  await page.click('#rank-level button[data-level="city"]');
  await sleep(300);
  const r3 = await page.$$eval("#rank-list li", (l) => l.length);
  ok("city ranking", r3 > 50, `${r3}`);
  await (await page.$("#rank-list li")).click();
  await sleep(2500);
  ok("ranking click selects", !(await page.$eval("#detail", (e) => e.hidden)));

  // 图层开关
  await page.click("#btn-layers");
  await sleep(300);
  const n = await page.$$eval("#layer-toggles .tg", (t) => t.length);
  await page.click('#layer-toggles .tg[data-t="airport"]'); // 机场
  await sleep(300);
  const vis = await page.evaluate(() => window.__map.getLayoutProperty("poi-airport", "visibility"));
  ok("layer toggle hides airports", vis === "none", `${n} toggles`);
  ok("URL hash records hidden layers", (await page.evaluate(() => location.hash)).includes("off=airport"));
  // 全选：关闭 → 全部隐藏；再打开 → 全部显示
  await page.click("#layer-toggles .tg-all"); await sleep(300);
  const allOn1 = await page.$$eval("#layer-toggles .tg[data-t]", (t) => t.every((x) => x.getAttribute("aria-checked") === "true"));
  await page.click("#layer-toggles .tg-all"); await sleep(300);
  const allOff = await page.$$eval("#layer-toggles .tg[data-t]", (t) => t.every((x) => x.getAttribute("aria-checked") === "false"));
  ok("select-all switch toggles every layer", allOn1 && allOff);
  await page.click("#layer-toggles .tg-all"); await sleep(300); // 恢复全部显示

  // 点击面板外空白处关闭面板（且不触发地图选择）
  {
    const sel0 = await page.evaluate(() => JSON.stringify(window.__ui.state.sel));
    await page.mouse.click(700, 450);
    await sleep(400);
    ok("click outside closes layers panel", await page.$eval("#layers-panel", (e) => e.hidden));
    ok("closing click does not select", (await page.evaluate(() => JSON.stringify(window.__ui.state.sel))) === sel0);
    await page.click("#btn-rank"); await sleep(300);
    await page.mouse.click(700, 450); await sleep(400);
    ok("click outside closes ranking panel", await page.$eval("#rank-panel", (e) => e.hidden));
  }

  // 铁路/公路：悬停显示名称，点击显示线路信息
  {
    await page.keyboard.press("Escape");
    await page.evaluate(() => new Promise((r) => { const m = window.__map; m.once("idle", r); m.jumpTo({ center: [117.3, 34.3], zoom: 7 }); setTimeout(r, 30000); }));
    await sleep(500);
    const pt = await page.evaluate(() => {
      const m = window.__map; const fs = m.queryRenderedFeatures({ layers: ["hit-hsr"] }).filter((f) => f.properties.name);
      for (const f of fs) { const g = f.geometry.type === "LineString" ? f.geometry.coordinates : f.geometry.coordinates[0];
        for (const c of g) { const p = m.project(c); if (p.x > 450 && p.x < 1300 && p.y > 120 && p.y < 800) {
          const hit = m.queryRenderedFeatures([[p.x - 3, p.y - 3], [p.x + 3, p.y + 3]]);
          if (!hit.some((h) => h.layer.id.startsWith("poi-"))) return [p.x, p.y, f.properties.name]; } } }
      return null; });
    if (pt) {
      await page.mouse.move(pt[0], pt[1]); await sleep(400);
      const t = await page.$eval("#tooltip", (e) => (e.hidden ? "" : e.textContent));
      ok("hover railway shows name", /铁路/.test(t), t.slice(0, 60));
      await page.mouse.click(pt[0], pt[1]); await sleep(600);
      const k = await page.$eval("#detail .d-kicker", (e) => e.textContent).catch(() => "");
      const rows = await page.$$eval("#detail .kv .row", (r) => r.map((x) => x.textContent.replace(/ +/g, " ")).join(" | "));
      ok("click railway → line detail", /铁路/.test(k) && /长度|全长/.test(rows), rows.slice(0, 120));
      const blank = await page.evaluate(() => { const m = window.__map;
        for (let y = 150; y < 800; y += 37) for (let x = 450; x < 1300; x += 41) {
          const hit = m.queryRenderedFeatures([[x - 8, y - 8], [x + 8, y + 8]]).filter((h) => h.layer.id.startsWith("hit-mw") || h.layer.id === "hit-hsr" || h.layer.id.startsWith("poi-"));
          if (!hit.length) return [x, y]; } return null; });
      await page.mouse.click(blank[0], blank[1]); await sleep(600);
      const closed = await page.evaluate(() => document.getElementById("detail").hidden && window.__ui.state.sel === null &&
        JSON.stringify(window.__map.getFilter("hl-hsr")).includes("__none__"));
      ok("click blank after line → deselect", closed);
    } else ok("found a railway to test", false);
  }

  // 来源
  await page.keyboard.press("Escape");
  await page.keyboard.press("d");
  await sleep(300);
  const srcs = await page.$$eval(".alm-src", (s) => s.length);
  ok("almanac lists sources", srcs >= 10, `${srcs} sources`);
  await page.keyboard.press("Escape");

  // 导航线
  await page.evaluate(() => { const u = window.__ui; u.select({ type: "city", ad: 110000 }); });
  await sleep(300);
  await page.evaluate(() => document.querySelector('#detail [data-act="wp"]').click());
  await page.evaluate(() => window.__ui.select({ type: "city", ad: 440100 }));
  await sleep(300);
  await page.evaluate(() => document.querySelector('#detail [data-act="wp"]').click());
  await sleep(500);
  const toast = await page.$eval("#toast", (e) => e.textContent);
  ok("GPS route between two places", /km/.test(toast), toast.slice(0, 60));

  // 帧率（粗略，软件渲染下偏低）
  const fps = await page.evaluate(async () => {
    const m = window.__map; let frames = 0; const on = () => frames++; m.on("render", on);
    m.easeTo({ center: [116.4, 39.9], zoom: 6, duration: 2000 }); await new Promise((r) => setTimeout(r, 2100)); m.off("render", on); return frames / 2.1;
  });
  ok("animation renders frames", fps > 0.3, `${fps.toFixed(1)} fps (software WebGL; GPU much faster)`);
  ok("no JS errors (desktop)", errors.length === 0, errors.slice(0, 3).join(" | "));
  await page.close();
}

// ---------- 手机 ----------
{
  const { page, errors } = await open(390, 844, "s=province:510000");
  await sleep(2000);
  const box = await page.$eval("#detail", (e) => { const r = e.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, w: r.width }; });
  ok("mobile: detail is a bottom sheet", box.bottom >= 840 && box.w >= 385 && box.top > 300, JSON.stringify(box));
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  ok("mobile: no horizontal overflow", !overflow);
  await page.click("#detail .x");
  await page.click("#btn-rank");
  await sleep(400);
  ok("mobile: ranking opens", !(await page.$eval("#rank-panel", (e) => e.hidden)));
  ok("no JS errors (mobile)", errors.length === 0, errors.slice(0, 3).join(" | "));
  await page.close();
}

// ---------- 平板 ----------
{
  const { page, errors } = await open(820, 1180);
  await sleep(1500);
  const vis = await page.evaluate(() => ["#topbar", "#radar-wrap", "#zoomctl"].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return r.width > 0 && r.right <= innerWidth + 1; }));
  ok("tablet: HUD fits", vis.every(Boolean), JSON.stringify(vis));
  ok("no JS errors (tablet)", errors.length === 0, errors.slice(0, 3).join(" | "));
  await page.close();
}

await browser.close();
const fails = results.filter((r) => r[0] === "FAIL").length;
console.log(`\n${results.length - fails}/${results.length} passed`);
process.exit(fails ? 1 : 0);
