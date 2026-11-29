// 神州 · 开放世界数据地图 —— 应用入口
import { load, EMPTY_FC, haversine } from "./data.js";
import { buildStyle, buildRadarStyle } from "./style.js";
import { addBlipImages } from "./blips.js";
import { createUI } from "./ui.js";

const HOME = { center: [104.5, 35.2], zoom: 3.35 };
const MAX_BOUNDS = [[55, -12], [155, 62]];
const CHINA_BOUNDS = [[73.5, 16.5], [135.1, 53.6]];
const homePadding = () => (window.innerWidth < 720 ? { top: 120, bottom: 150, left: 10, right: 10 } : { top: 60, bottom: 60, left: 60, right: 60 });

// 省会（地理事实，用于标签分级；非统计数据）
const CAPITALS = new Set(["石家庄市", "太原市", "呼和浩特市", "沈阳市", "长春市", "哈尔滨市", "南京市", "杭州市", "合肥市", "福州市", "南昌市", "济南市",
  "郑州市", "武汉市", "长沙市", "广州市", "南宁市", "海口市", "成都市", "贵阳市", "昆明市", "拉萨市", "西安市", "兰州市", "西宁市", "银川市", "乌鲁木齐市", "台北市"]);
const MUNI = new Set([110000, 120000, 310000, 500000, 810000, 820000]);

const SHORT = { 内蒙古自治区: "内蒙古", 广西壮族自治区: "广西", 西藏自治区: "西藏", 宁夏回族自治区: "宁夏", 新疆维吾尔自治区: "新疆", 香港特别行政区: "香港", 澳门特别行政区: "澳门", 黑龙江省: "黑龙江" };
const shortName = (n) => SHORT[n] || n.replace(/(省|市|自治区|特别行政区)$/, "");

async function boot() {
  const setLoad = (t) => (document.querySelector(".ld-txt").textContent = t);
  setLoad("正在载入地形与边界…");
  const [terrain, country, provinces, cities, provLine, nanhai, neighbors, rivers, lakes, oceanLabels, countryLine] = await Promise.all([
    load("terrain/terrain.json"),
    load("geo/country.geojson", EMPTY_FC), load("geo/provinces.geojson", EMPTY_FC), load("geo/cities.geojson", EMPTY_FC),
    load("geo/provinces-line.geojson", null), load("geo/nanhai.geojson", EMPTY_FC), load("geo/neighbors.geojson", EMPTY_FC),
    load("geo/rivers.geojson", EMPTY_FC), load("geo/lakes.geojson", EMPTY_FC), load("geo/ocean_labels.geojson", EMPTY_FC),
    load("geo/country-line.geojson", null),
  ]);
  setLoad("正在载入统计与兴趣点…");
  const [metrics, pstats, cstats, sources, airports, stations, ports, universities, scenic] = await Promise.all([
    load("stats/metrics.json", []), load("stats/provinces.json", { items: {} }), load("stats/cities.json", { items: {} }), load("sources.json", []),
    load("poi/airports.geojson", EMPTY_FC), load("poi/hsr_stations.geojson", EMPTY_FC), load("poi/ports.geojson", EMPTY_FC),
    load("poi/universities.geojson", EMPTY_FC), load("poi/scenic.geojson", EMPTY_FC),
  ]);

  // 指标按分组聚合（保持各组首次出现的顺序）
  const GORDER = ["人口", "人口流动", "经济", "产业", "收入与消费", "财政", "社会", "综合"];
  const gi = (g) => { const i = GORDER.indexOf(g); return i < 0 ? 50 : i; };
  metrics.forEach((m, i) => (m._i = i));
  metrics.sort((a, b) => gi(a.group) - gi(b.group) || a._i - b._i);

  // ---------- 索引 ----------
  const byAd = new Map(); // adcode -> {kind, f, props}
  for (const f of provinces.features) {
    const p = f.properties; p.adcode = +p.adcode; p.short = p.short || shortName(p.name);
    byAd.set(p.adcode, { kind: "province", f });
  }
  for (const f of cities.features) {
    const p = f.properties; p.adcode = +p.adcode;
    if (!byAd.has(p.adcode)) byAd.set(p.adcode, { kind: "city", f });
  }
  const anchor = (p, f) => p.centroid || p.center || f?.geometry?.coordinates;

  const provLabels = { type: "FeatureCollection", features: provinces.features.filter((f) => anchor(f.properties)).map((f) => ({
    type: "Feature", geometry: { type: "Point", coordinates: labelPoint(f) }, properties: { name: f.properties.name, short: f.properties.short, adcode: f.properties.adcode, sort: -(f.properties.area_rank || 0) },
  })) };

  // 城市标签：按人口排序决定显示层级
  const popOf = (ad) => cstats.items?.[ad]?.m?.pop?.v ?? null;
  const cityList = cities.features.filter((f) => anchor(f.properties) && f.properties.level !== "district");
  const ranked = [...cityList].sort((a, b) => (popOf(b.properties.adcode) ?? -1) - (popOf(a.properties.adcode) ?? -1));
  const prank = new Map(ranked.map((f, i) => [f.properties.adcode, i]));
  const cityLabels = { type: "FeatureCollection", features: cityList.map((f) => {
    const p = f.properties;
    const cap = p.name === "北京市" || p.adcode === 110100 ? 2 : CAPITALS.has(p.name) || MUNI.has(p.province_adcode) ? 1 : 0;
    const r = prank.get(p.adcode);
    return { type: "Feature", geometry: { type: "Point", coordinates: p.center || p.centroid }, properties: { name: p.name, label: cityLabel(p.name), adcode: p.adcode, cap, prank: cap ? 0 : r == null ? 8 : r < 60 ? 2 : r < 160 ? 5 : 8 } };
  }) };
  // 直辖市与港澳：在省级上补一个城市标签
  for (const f of provinces.features) {
    const p = f.properties;
    if (MUNI.has(p.adcode) && !cityLabels.features.some((c) => c.properties.name === p.name)) {
      cityLabels.features.push({ type: "Feature", geometry: { type: "Point", coordinates: p.center || labelPoint(f) }, properties: { name: p.name, label: p.short, adcode: p.adcode, cap: p.adcode === 110000 ? 2 : 1, prank: 0 } });
    }
  }

  // POI 排名（如果构建端没给 rank）
  rankBy(airports, "pax");
  rankBy(ports, "throughput");

  const data = {
    terrain, country, countryLine, provinces, cities, nanhai, neighbors, rivers, lakes, oceanLabels, provLabels, cityLabels,
    provLine: provLine || provinces,
    motorways: "data/poi/motorways.geojson", mwShared: "data/poi/motorways_shared.geojson", hsr: "data/poi/hsr_lines.geojson",
    airports, stations, ports, universities, scenic,
  };
  const ctx = { data, metrics, stats: { province: pstats, city: cstats }, sources, byAd, HOME, CHINA_BOUNDS, homePadding };

  // ---------- 地图 ----------
  const hash = new URLSearchParams(location.hash.slice(1));
  const start = parseView(hash.get("v")) || HOME;
  const map = new maplibregl.Map({
    container: "map", style: buildStyle(data), ...(parseView(hash.get("v")) ? { center: start.center, zoom: start.zoom } : { bounds: CHINA_BOUNDS, fitBoundsOptions: { padding: homePadding() } }), minZoom: 2.4, maxZoom: 14,
    maxBounds: MAX_BOUNDS, attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false,
    localIdeographFontFamily: "'Microsoft YaHei UI','Microsoft YaHei','PingFang SC','Hiragino Sans GB','Noto Sans CJK SC','Source Han Sans SC',sans-serif",
    fadeDuration: 180, renderWorldCopies: false, hash: false,
  });
  map.touchZoomRotate.disableRotation();
  window.__map = map;
  window.__errs = [];
  window.addEventListener("error", (e) => window.__errs.push(String(e.message)));
  ctx.map = map;
  map.on("error", (e) => console.error("[map-error]", e.error?.message || e));
  map.on("styleimagemissing", (e) => { if (e.id.startsWith("blip-")) addBlipImages(map); });
  map.on("error", (e) => { if (!String(e.error?.message || "").includes("404")) console.warn("[map]", e.error?.message || e); });

  await new Promise((res) => map.once("load", res));
  addBlipImages(map);

  // ---------- 雷达 ----------
  const radar = new maplibregl.Map({
    container: "radar", style: buildRadarStyle(data), center: start.center, zoom: Math.max(1.5, start.zoom - 2.2),
    interactive: false, attributionControl: false, renderWorldCopies: false, fadeDuration: 0,
    localIdeographFontFamily: "'Microsoft YaHei',sans-serif",
  });
  radar.on("styleimagemissing", (e) => { if (e.id.startsWith("blip-")) addBlipImages(radar); });
  const syncRadar = () => radar.jumpTo({ center: map.getCenter(), zoom: Math.max(1.4, map.getZoom() - 2.4) });
  map.on("move", syncRadar);
  syncRadar();
  ctx.radar = radar;
  window.__radar = radar;
  radar.on("error", (e) => console.error("[radar-error]", e.error?.message || e));

  createUI(ctx, hash);

  document.getElementById("loading").classList.add("done");
  setTimeout(() => document.getElementById("loading").remove(), 800);
}

// 城市标签：去掉“市”后缀，更接近游戏地图的简洁风格
function cityLabel(n) {
  return /市$/.test(n) && n.length > 2 ? n.replace(/市$/, "") : n;
}

function labelPoint(f) {
  const p = f.properties;
  // 内蒙古、甘肃等狭长省份 centroid 更合适；香港澳门用 center
  const pref = { 150000: [112.0, 43.0], 620000: [101.5, 38.4], 130000: [115.0, 38.5], 460000: [109.75, 19.2], 230000: [127.5, 47.2] };
  return pref[p.adcode] || p.centroid || p.center;
}

function rankBy(fc, key) {
  const fs = fc.features.filter((f) => f.properties[key] != null).sort((a, b) => b.properties[key] - a.properties[key]);
  fs.forEach((f, i) => { if (f.properties.rank == null) f.properties.rank = i + 1; });
}

function parseView(v) {
  if (!v) return null;
  const [z, lat, lng] = v.split("/").map(Number);
  if ([z, lat, lng].some((x) => !isFinite(x))) return null;
  return { zoom: z, center: [lng, lat] };
}

boot().catch((e) => {
  console.error(e);
  document.querySelector(".ld-txt").textContent = "载入失败：" + e.message;
});
export { haversine };
