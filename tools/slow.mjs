// 模拟慢速网络测首屏时间：node tools/slow.mjs [KB/s]（本地服务器不压缩，450 约等于线上 gzip 后 150 KB/s）
import puppeteer from "puppeteer-core";
import os from "node:os"; import path from "node:path";
const kbps = +process.argv[2] || 150;
const b = await puppeteer.launch({ executablePath: path.join(os.homedir(), "AppData/Local/Google/Chrome/Application/chrome.exe"), headless: "new", args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const p = await b.newPage(); await p.setViewport({ width: 1440, height: 900 });
const c = await p.createCDPSession(); await c.send("Network.enable");
await c.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: kbps * 1024, uploadThroughput: 50 * 1024 });
const t0 = Date.now();
await p.goto("http://127.0.0.1:8766/", { waitUntil: "domcontentloaded", timeout: 300000 });
await p.waitForFunction(() => document.getElementById("loading")?.classList.contains("done") || !document.getElementById("loading"), { timeout: 300000 });
console.log(kbps + " KB/s: map visible after", ((Date.now() - t0) / 1000).toFixed(1), "s");
await p.waitForFunction(() => !document.body.classList.contains("booting"), { timeout: 600000 });
console.log(kbps + " KB/s: search/menus ready after", ((Date.now() - t0) / 1000).toFixed(1), "s");
await b.close();
