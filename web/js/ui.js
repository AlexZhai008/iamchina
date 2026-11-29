// HUD 交互：悬停、详情、图层、着色、图例、搜索、排行、来源、URL 状态、导航线
import { fmtNum, fmtBig, fmtMetric, RAMP, RAMP_DIV, quantileBreaks, colorFor, haversine, escapeHTML as esc, bboxOf, pointInGeom } from "./data.js";
import { BLIPS, blipURL } from "./blips.js";

const $ = (s) => document.querySelector(s);

const POI_DEFS = {
  airport: { src: "airports", layer: "poi-airport", layers: ["poi-airport", "poi-airport-1", "poi-airport-2"], blip: "airport", label: "机场", kicker: "AIRPORT · 民用运输机场" },
  station: { src: "stations", layer: "poi-station", layers: ["poi-station", "poi-station-2", "poi-station-1"], blip: "station", label: "高铁站", kicker: "STATION · 高铁车站" },
  port: { src: "ports", layer: "poi-port", layers: ["poi-port", "poi-port-2"], blip: "port", label: "港口", kicker: "PORT · 沿海/内河港口" },
  university: { src: "universities", layer: "poi-uni", layers: ["poi-uni", "poi-uni-2", "poi-uni-3"], blip: "uni985", label: "高校", kicker: "CAMPUS · 普通高等学校" },
  scenic: { src: "scenic", layer: "poi-scenic", layers: ["poi-scenic", "poi-scenic-2"], blip: "scenic5a", label: "景区", kicker: "LANDMARK · 景区与遗产" },
};
const POI_LAYERS = Object.values(POI_DEFS).flatMap((d) => d.layers || [d.layer]);

const TOGGLES = [
  { id: "terrain", label: "地形", sub: "高程着色 + 山体阴影", layers: ["terrain", "bathy", "neighbors-dim", "neighbors-line2"], on: true, icon: null },
  { id: "admin", label: "行政边界", sub: "省界 / 地级市界", layers: ["prov-line", "prov-line-case", "city-line"], on: true },
  { id: "water", label: "河流湖泊", sub: "Natural Earth", layers: ["rivers", "lakes"], on: true },
  { id: "motorway", label: "高速公路", sub: "OpenStreetMap", layers: ["mw-lo", "mw-case", "mw", "hit-mw-lo", "hit-mw", "hl-motorwaysLo", "hl-motorwaysLo-glow", "hl-motorways", "hl-motorways-glow", "hl-shared", "hl-shared-glow"], on: true },
  { id: "hsr", label: "高铁线路", sub: "OpenStreetMap", layers: ["hsr-glow", "hsr-case", "hsr", "hsr-tick", "hit-hsr", "hl-hsr", "hl-hsr-glow"], on: true, icon: "station" },
  { id: "station", label: "高铁站", sub: "枢纽站全国可见 · 中心站/一般站放大显示", layers: ["poi-station", "poi-station-2", "poi-station-1"], on: true, icon: "station_hub" },
  { id: "airport", label: "机场", sub: "旅客吞吐量排名", layers: ["poi-airport", "poi-airport-1", "poi-airport-2"], on: true, icon: "airport" },
  { id: "port", label: "港口", sub: "前 12 全国可见 · 按货物吞吐量", layers: ["poi-port", "poi-port-2"], on: true, icon: "port" },
  { id: "uni", label: "高校", sub: "985 全国可见 · 211/双一流/本科 放大显示", layers: ["poi-uni", "poi-uni-2", "poi-uni-3"], on: true, icon: "uni985" },
  { id: "scenic", label: "景区与世界遗产", sub: "世界遗产全国可见 · 5A 放大显示", layers: ["poi-scenic", "poi-scenic-2"], on: false, icon: "whs" },
  { id: "labels", label: "地名标签", sub: "省、市、海域", layers: ["prov-labels", "city-labels", "city-labels-2", "city-labels-3", "ocean-labels"], on: true },
];

export function createUI(ctx, hash) {
  const { map, metrics, stats, sources, byAd, data } = ctx;
  const metricById = new Map(metrics.map((m) => [m.id, m]));
  const srcById = new Map(sources.map((s) => [s.id, s]));
  const state = { level: "province", metric: null, sel: null, hover: null, waypoint: null, toggles: {} };
  const panelsOpen = new Set();

  // ===================== 工具 =====================
  const statOf = (level, ad) => stats[level]?.items?.[String(ad)] || null;
  const valOf = (level, ad, mid) => statOf(level, ad)?.m?.[mid] ?? null;
  const srcName = (sid) => String(sid || "").split(",").map((s) => srcById.get(s.trim())?.publisher || s).join("、");
  const srcLink = (sid, y) => {
    if (!sid) return "";
    const ids = String(sid).split(",").map((s) => s.trim());
    return ids.map((id) => `<a data-src="${esc(id)}">${esc(srcById.get(id)?.title || id)}</a>`).join("、") + (y ? ` · ${esc(y)} 年` : "");
  };
  const levelMetrics = (level) => metrics.filter((m) => !m.level || m.level.includes(level));
  function toast(html, ms = 2600) {
    const t = $("#toast"); t.innerHTML = html; t.hidden = false;
    clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), ms);
  }
  const allFeatures = (src) => data[src]?.features || [];

  // 排名缓存
  const rankCache = new Map();
  function rankOf(level, mid, ad) {
    const key = level + mid;
    if (!rankCache.has(key)) {
      const items = stats[level]?.items || {};
      const arr = Object.entries(items).filter(([, it]) => it.m?.[mid]?.v != null).sort((a, b) => b[1].m[mid].v - a[1].m[mid].v);
      rankCache.set(key, { pos: new Map(arr.map(([a], i) => [a, i + 1])), n: arr.length });
    }
    const r = rankCache.get(key);
    return r.pos.has(String(ad)) ? [r.pos.get(String(ad)), r.n] : null;
  }

  // ===================== 图层开关 =====================
  const saved = (hash.get("off") || "").split(",").filter(Boolean);
  const tgBox = $("#layer-toggles");
  // 全选：打开 = 全部显示；关闭 = 全部不显示
  const allEl = document.createElement("div");
  allEl.className = "tg tg-all"; allEl.setAttribute("role", "switch"); allEl.tabIndex = 0;
  allEl.innerHTML = `<span class="tl">全选<small>打开全部显示 · 关闭全部隐藏</small></span><span class="sw"></span>`;
  const flipAll = () => {
    const on = !TOGGLES.every((t) => state.toggles[t.id]);
    for (const t of TOGGLES) state.toggles[t.id] = on;
    tgBox.querySelectorAll(".tg[data-t]").forEach((el) => el.setAttribute("aria-checked", on));
    applyToggles(); writeHash();
  };
  allEl.onclick = flipAll; allEl.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), flipAll());
  tgBox.append(allEl);
  for (const t of TOGGLES) {
    state.toggles[t.id] = !saved.includes(t.id) && t.on;
    const el = document.createElement("div");
    el.className = "tg"; el.dataset.t = t.id; el.setAttribute("role", "switch"); el.tabIndex = 0;
    el.setAttribute("aria-checked", state.toggles[t.id]);
    el.innerHTML = `${t.icon ? `<img src="${blipURL(t.icon)}" alt="">` : `<img alt="" src="${swatch(t.id)}">`}<span class="tl">${t.label}<small>${t.sub}</small></span><span class="sw"></span>`;
    const flip = () => { state.toggles[t.id] = !state.toggles[t.id]; el.setAttribute("aria-checked", state.toggles[t.id]); applyToggles(); writeHash(); };
    el.onclick = flip; el.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), flip());
    tgBox.append(el);
  }
  function applyToggles() {
    for (const t of TOGGLES) for (const l of t.layers) {
      const vis = state.toggles[t.id] ? "visible" : "none";
      if (map.getLayer(l)) map.setLayoutProperty(l, "visibility", vis);
      if (ctx.radar.getLayer?.(l) && ctx.radar.isStyleLoaded()) ctx.radar.setLayoutProperty(l, "visibility", vis);
    }
    const all = allEl;
    all.setAttribute("aria-checked", TOGGLES.every((t) => state.toggles[t.id]));
  }
  function swatch(id) {
    const cv = document.createElement("canvas"); cv.width = cv.height = 48; const c = cv.getContext("2d");
    c.beginPath(); c.arc(24, 24, 22, 0, 7); c.fillStyle = "#0a0b14"; c.fill();
    c.beginPath(); c.arc(24, 24, 19, 0, 7);
    const g = c.createLinearGradient(0, 0, 48, 48);
    const cols = { terrain: ["#7d8c5c", "#c7a874"], admin: ["#ffffff", "#9a99aa"], water: ["#2a6f8e", "#4fb4ff"], motorway: ["#ffc94a", "#ff8a3d"], labels: ["#ff4fa3", "#8a5cff"] }[id] || ["#888", "#555"];
    g.addColorStop(0, cols[0]); g.addColorStop(1, cols[1]); c.fillStyle = g; c.fill();
    return cv.toDataURL();
  }

  // ===================== 数据着色 =====================
  const mList = $("#metric-list");
  function renderMetricList() {
    const ms = levelMetrics(state.level);
    let html = `<button class="none" role="radio" data-m="" aria-checked="${!state.metric}">不着色 · 显示地形</button>`;
    let grp = null;
    for (const m of ms) {
      if (m.group !== grp) { grp = m.group; html += `<div class="grp">${esc(grp || "其他")}</div>`; }
      const n = Object.values(stats[state.level]?.items || {}).filter((it) => it.m?.[m.id]?.v != null).length;
      html += `<button role="radio" data-m="${m.id}" aria-checked="${state.metric === m.id}" ${n ? "" : "disabled style='opacity:.4'"}>${esc(m.label)}<small>${esc(m.unit || "")} · ${n} 个地区</small></button>`;
    }
    if (!ms.length) html += `<div class="empty">统计数据尚未生成</div>`;
    mList.innerHTML = html;
  }
  mList.onclick = (e) => {
    const b = e.target.closest("button[data-m]"); if (!b || b.disabled) return;
    setMetric(b.dataset.m || null);
  };
  for (const seg of ["#choro-level", "#rank-level"]) {
    $(seg).onclick = (e) => {
      const b = e.target.closest("button[data-level]"); if (!b) return;
      $(seg).querySelectorAll("button").forEach((x) => x.setAttribute("aria-checked", x === b));
      if (seg === "#choro-level") { state.level = b.dataset.level; if (state.metric && !levelMetrics(state.level).some((m) => m.id === state.metric)) state.metric = null; renderMetricList(); applyChoro(); writeHash(); }
      else renderRank(b.dataset.level);
    };
  }

  let choroCache = null;
  function setMetric(mid) { state.metric = mid; renderMetricList(); applyChoro(); writeHash(); if (state.sel) showDetail(state.sel); }
  function applyChoro() {
    // 清理旧状态
    for (const src of ["provinces", "cities"]) map.removeFeatureState({ source: src });
    map.setLayoutProperty("choro-prov", "visibility", "none");
    map.setLayoutProperty("choro-city", "visibility", "none");
    const legend = $("#legend");
    if (!state.metric) {
      legend.hidden = true; document.body.classList.remove("legend-open");
      if (map.getLayer("terrain")) map.setPaintProperty("terrain", "raster-saturation", 0);
      choroCache = null; return;
    }
    const m = metricById.get(state.metric);
    const level = state.level;
    const items = stats[level]?.items || {};
    const vals = Object.entries(items).map(([ad, it]) => [ad, it.m?.[m.id]?.v ?? null]);
    const nums = vals.map((v) => v[1]).filter((v) => v != null);
    const min = Math.min(...nums), max = Math.max(...nums);
    const diverging = m.diverging || (min < 0 && max > 0);
    let breaks, ramp;
    if (diverging) {
      ramp = RAMP_DIV; const a = Math.max(Math.abs(min), Math.abs(max));
      const neg = quantileBreaks(nums.filter((v) => v < 0).map(Math.abs), 3).map((x) => -x).reverse();
      const pos = quantileBreaks(nums.filter((v) => v > 0), 3);
      breaks = [...(neg.length === 2 ? neg : [-a * 0.5, -a * 0.15]), -1e-9, 1e-9, ...(pos.length === 2 ? pos : [a * 0.15, a * 0.5])];
      breaks = [breaks[0], breaks[1], breaks[2], breaks[3], breaks[4], breaks[5]];
    } else {
      ramp = m.higher_is === "bad" ? RAMP : RAMP; breaks = quantileBreaks(nums, ramp.length);
    }
    const src = level === "province" ? "provinces" : "cities";
    const nullColor = "rgba(40,40,52,0.85)";
    for (const f of data[src].features) {
      const ad = f.properties.adcode;
      const v = items[String(ad)]?.m?.[m.id]?.v ?? null;
      map.setFeatureState({ source: src, id: ad }, { c: v == null ? nullColor : colorFor(v, breaks, ramp) });
    }
    map.setLayoutProperty(level === "province" ? "choro-prov" : "choro-city", "visibility", "visible");
    if (map.getLayer("terrain")) map.setPaintProperty("terrain", "raster-saturation", -0.6);
    choroCache = { m, breaks, ramp, nums, min, max, level };
    renderLegend();
  }
  function renderLegend() {
    const { m, breaks, ramp, nums, min, max, level } = choroCache;
    const legend = $("#legend");
    const bins = 28, counts = new Array(bins).fill(0);
    nums.forEach((v) => counts[Math.min(bins - 1, Math.floor(((v - min) / (max - min || 1)) * bins))]++);
    const cmax = Math.max(...counts);
    const years = new Set(), srcs = new Set();
    Object.values(stats[level].items).forEach((it) => { const x = it.m?.[m.id]; if (x) { years.add(x.y); srcs.add(x.s); } });
    const nTotal = (level === "province" ? data.provinces : data.cities).features.length;
    const hist = counts.map((c, i) => `<i style="height:${c ? Math.max(6, (c / cmax) * 100) : 0}%;background:${colorFor(min + ((i + 0.5) / bins) * (max - min), breaks, ramp)}"></i>`).join("");
    legend.innerHTML = `<div class="lg-b">
      <div class="lg-t"><span>${esc(m.label)}</span><small>${esc(m.unit || "")} · ${[...years].sort().join("/")} 年</small></div>
      <div class="lg-hist">${hist}</div>
      <div class="lg-ramp" style="background:linear-gradient(90deg,${ramp.join(",")})"></div>
      <div class="lg-ax"><span>${fmtMetric(m, min)}</span><span>中位 ${fmtMetric(m, median(nums))}</span><span>${fmtMetric(m, max)}</span></div>
      <div class="lg-note">${nums.length}/${nTotal} 个${level === "province" ? "省级" : "地级"}单元有数据 · <span class="lg-null"></span>无数据<br>来源：${[...srcs].map((s) => srcLink(s)).join("；")}${m.caveat ? `<br>注：${esc(m.caveat)}` : ""}</div>
    </div>`;
    legend.hidden = false; document.body.classList.add("legend-open");
  }
  const median = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };

  // ===================== 悬停 =====================
  const tip = $("#tooltip");
  // 只在鼠标停住后才高亮/显示提示：移动途中经过的线路和区域不会逐一闪亮
  const HOVER_DELAY = 220;
  let hoverKey = null, hoverTimer = null, lastPt = null;
  const placeTip = (pt) => {
    const r = map.getContainer().getBoundingClientRect();
    const x = Math.min(pt.x + 16, r.width - tip.offsetWidth - 8), y = Math.min(pt.y + 16, r.height - tip.offsetHeight - 8);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  };
  map.on("mousemove", (e) => {
    lastPt = e.point;
    const f = pick(e.point);
    const key = f ? (isLine(f) ? "line:" + lineKind(f) + ":" + lineKey(f.properties, lineKind(f)) : f.layer.id + ":" + (f.properties.adcode ?? f.properties.id ?? f.properties.name)) : null;
    map.getCanvas().style.cursor = f ? "pointer" : "";
    if (key !== hoverKey) {
      hoverKey = key;
      clearTimeout(hoverTimer);
      setHover(null); tip.hidden = true;          // 立即熄灭上一个
      if (f) hoverTimer = setTimeout(() => {      // 停住后再点亮当前这个
        if (hoverKey !== key) return;
        setHover(f);
        tip.innerHTML = tipHTML(f); tip.hidden = false; placeTip(lastPt);
      }, HOVER_DELAY);
      return;
    }
    if (!tip.hidden) placeTip(e.point);
  });
  map.on("mouseout", () => { clearTimeout(hoverTimer); tip.hidden = true; setHover(null); hoverKey = null; });
  function pick(pt) {
    const box = [[pt.x - 6, pt.y - 6], [pt.x + 6, pt.y + 6]];
    const poi = map.queryRenderedFeatures(box, { layers: POI_LAYERS.filter((l) => map.getLayer(l)) });
    if (poi.length) return poi[0];
    const ll = LINE_LAYERS.filter((l) => map.getLayer(l) && map.getLayoutProperty(l, "visibility") !== "none");
    const line = ll.length ? map.queryRenderedFeatures([[pt.x - 4, pt.y - 4], [pt.x + 4, pt.y + 4]], { layers: ll }) : [];
    if (line.length) {
      const cur = state.hoverLine && line.find((f) => lineKind(f) === state.hoverLine.kind && lineKey(f.properties, lineKind(f)) === state.hoverLine.key);
      return cur || line.find((f) => f.layer.id === "hit-hsr") || line[0];
    }
    const layers = map.getZoom() >= 5.2 || state.level === "city" && state.metric ? ["hit-city", "hit-prov"] : ["hit-prov"];
    const fs = map.queryRenderedFeatures(pt, { layers });
    return fs[0] || null;
  }
  let lastHoverState = null;
  function setHover(f) {
    const nextLine = isLine(f) ? { kind: lineKind(f), key: lineKey(f.properties, lineKind(f)) } : null;
    if (JSON.stringify(nextLine) !== JSON.stringify(state.hoverLine || null)) {
      state.hoverLine = nextLine;
      highlightLine(nextLine?.kind, nextLine?.key, "hover");
    }
    map.setFilter("hover-prov", ["==", ["get", "adcode"], f?.layer.id === "hit-prov" ? f.properties.adcode : -1]);
    map.setFilter("hover-city", ["==", ["get", "adcode"], f?.layer.id === "hit-city" ? f.properties.adcode : -1]);
    if (lastHoverState) map.setFeatureState(lastHoverState, { hover: false });
    lastHoverState = null;
    if (f && (f.layer.id === "hit-prov" || f.layer.id === "hit-city")) {
      lastHoverState = { source: f.layer.id === "hit-prov" ? "provinces" : "cities", id: f.properties.adcode };
      map.setFeatureState(lastHoverState, { hover: true });
    }
  }
  function tipHTML(f) {
    const p = f.properties;
    if (f.layer.id === "hit-prov" || f.layer.id === "hit-city") {
      const level = f.layer.id === "hit-prov" ? "province" : "city";
      const m = state.metric && metricById.get(state.metric);
      const showLevel = m && state.level === level;
      const v = showLevel ? valOf(level, p.adcode, m.id) : null;
      const sub = level === "city" ? (p.province || byAd.get(+p.province_adcode)?.f.properties.name || "") : "省级行政区";
      return `<b>${esc(p.name)}</b>${showLevel ? `<span class="tv">${v ? fmtMetric(m, v.v) + " " + esc(m.unit || "") : "无数据"}</span>` : ""}<small>${esc(sub)}${showLevel && v ? ` · ${v.y} 年` : ""}</small>`;
    }
    if (isLine(f)) {
      const k = lineKind(f);
      const km = p.off_km != null ? `全长 ${fmtNum(+p.off_km, 0)} km` : "";
      return `<b>${esc(p.off_name || lineTitle(p, k))}</b>${km ? `<span class="tv">${km}</span>` : ""}<small>${k === "road" ? "高速公路" : railLabel(p)}${p.from ? " · " + lineSub(p) : ""}${k === "rail" && p.speed ? ` · 本段 ${p.speed} km/h` : ""} · 点击查看</small>`;
    }
    const kind = kindOfLayer(f.layer.id);
    let extra = "";
    if (kind === "station") extra = `<span class="tv">${["", "枢纽站", "中心站", "一般站"][p.tier] || ""}</span>`;
    if (kind === "airport" && p.pax != null) extra = `<span class="tv">${fmtBig(p.pax, "人次")}</span>`;
    if (kind === "port" && p.throughput != null) extra = `<span class="tv">${fmtNum(p.throughput, 0)} 万吨</span>`;
    if (kind === "university" && p.level) extra = `<span class="tv">${esc(p.level)}</span>`;
    if (kind === "scenic" && p.grade) extra = `<span class="tv">${esc(p.grade)}</span>`;
    return `<b>${esc(p.name)}</b>${extra}<small>${POI_DEFS[kind].label}${p.city ? " · " + esc(p.city) : ""}</small>`;
  }
  // ---- 道路 / 铁路 ----
  const LINE_LAYERS = ["hit-mw-lo", "hit-mw", "hit-hsr"];
  const isLine = (f) => f && LINE_LAYERS.includes(f.layer.id);
  const lineKind = (f) => (f.layer.id === "hit-hsr" ? "rail" : "road");
  const arr = (v) => (Array.isArray(v) ? v : typeof v === "string" && v.startsWith("[") ? JSON.parse(v) : []);
  const lineKey = (p, kind) => (kind === "road" ? (p.ref && String(p.ref).startsWith("S") ? `${p.ref}@${p.prov_ad}` : p.ref || p.name || p.id) : p.name || p.id);
  const lineFilter = (kind, key) => {
    if (kind === "rail") return ["==", ["coalesce", ["get", "name"], ["get", "id"]], key];
    if (String(key).includes("@")) { const [ref, pa] = String(key).split("@"); return ["all", ["==", ["get", "ref"], ref], ["==", ["to-string", ["get", "prov_ad"]], pa]]; }
    return ["==", ["coalesce", ["get", "ref"], ["get", "name"], ["get", "id"]], key];
  };
  const lineSources = (kind) => (kind === "road" ? ["motorwaysLo", "motorways"] : ["hsr"]);
  const provName = (ad) => data.provinces.features.find((f) => f.properties.adcode === +ad)?.properties.name || "";
  const isHsrName = (n) => /高铁|高速|客专|客运专线|城际/.test(n || "");
  const railLabel = (p) => (isHsrName(p.off_name || p.name) ? "高速铁路" : "铁路 · 时速 200 km 级路段");
  const lineTitle = (p, kind) => {
    if (kind === "rail") return p.name || "高速铁路";
    if (p.ref && String(p.ref).startsWith("S") && !p.name) return `${p.ref} 省级高速 · ${provName(p.prov_ad)}`;
    return [p.ref, p.name].filter(Boolean).join(" ") || "高速公路";
  };
  function highlightLine(kind, key, role) {
    // role: "hover" | "sel"；选中优先保留
    for (const k of ["road", "rail"]) for (const src of lineSources(k)) {
      const selKey = state.sel?.type === k ? state.sel.key : null;
      // 公路悬停不高亮（只显示名称提示）；点击选中仍高亮。铁路悬停照常提亮
      const hovKey = k === "road" ? null : role === "hover" && k === kind ? key : state.hoverLine?.kind === k ? state.hoverLine.key : null;
      const keys = [selKey, hovKey].filter((x) => x != null);
      const f = keys.length ? ["any", ...keys.map((x) => lineFilter(k, x))] : ["==", ["get", "id"], "__none__"];
      if (map.getLayer(`hl-${src}`)) { map.setFilter(`hl-${src}`, f); map.setFilter(`hl-${src}-glow`, f); }
      if (k === "road" && src === "motorways" && map.getLayer("hl-shared")) {
        const gk = keys.filter((x) => !String(x).includes("@"));
        const fs = gk.length ? ["any", ...gk.map((x) => ["in", `;${x};`, ["get", "refs"]])] : ["==", ["get", "refs"], "__none__"];
        map.setFilter("hl-shared", fs); map.setFilter("hl-shared-glow", fs);
      }
      if (map.getLayer(`hl-${src}-glow`)) {
        const selOnly = selKey != null && (!hovKey || hovKey === selKey);
        map.setPaintProperty(`hl-${src}-glow`, "line-color", selOnly ? C_SUN : k === "road" ? "#ffc94a" : "#ff5c7a");
        map.setPaintProperty(`hl-${src}-glow`, "line-opacity", selOnly ? 0.55 : 0.35);
      }
    }
  }
  const C_SUN = "#ffd23f", C_PINK = "#ff4fa3";
  const lineSub = (p) => (p.off_from && p.off_to ? `${esc(p.off_from)} — ${esc(p.off_to)}` : p.from && p.to ? (p.from === p.to ? esc(p.from) : `${esc(p.from.replace(/市$/, ""))} — ${esc(p.to.replace(/市$/, ""))}`) : "");

  const kindOfLayer = (lid) => Object.keys(POI_DEFS).find((k) => (POI_DEFS[k].layers || [POI_DEFS[k].layer]).includes(lid));

  // ===================== 点击与详情 =====================
  // 图层/排行面板打开时：点击面板以外的任何地方（地图或其他空白处）先关闭面板，这次点击不做别的
  const sideOpen = () => !$("#layers-panel").hidden || !$("#rank-panel").hidden;
  document.addEventListener("pointerdown", (e) => {
    if (!sideOpen()) return;
    if (e.target.closest("#layers-panel, #rank-panel, #btn-layers, #btn-rank, #almanac, #detail, #search-results, .search")) return;
    if (e.target.closest("#map")) state.swallowClick = true; // 关闭面板的这次地图点击不触发选择
    closeSide();
  }, true);
  map.on("dragstart", () => (state.swallowClick = false));
  map.on("click", (e) => {
    if (state.swallowClick) { state.swallowClick = false; return; }
    const f = pick(e.point);
    if (!f) { closeDetail(); return; }
    // 已选中公路/铁路时，点击空白处（不是线路或地点图标）= 取消选中，而不是去选省份
    const onAdmin = f.layer.id === "hit-prov" || f.layer.id === "hit-city";
    if (onAdmin && (state.sel?.type === "road" || state.sel?.type === "rail")) { closeDetail(); return; }
    if (f.layer.id === "hit-prov" || f.layer.id === "hit-city") select({ type: f.layer.id === "hit-prov" ? "province" : "city", ad: f.properties.adcode });
    else if (isLine(f)) {
      const k = lineKind(f);
      select({ type: k, key: lineKey(f.properties, k), props: { ...f.properties }, at: [e.lngLat.lng, e.lngLat.lat] });
    } else {
      const kind = kindOfLayer(f.layer.id);
      const feat = findPoi(kind, f.properties.id, f.properties.name);
      select({ type: kind, id: feat?.properties.id ?? f.properties.id, name: f.properties.name });
    }
  });
  function findPoi(kind, id, name) {
    const fs = allFeatures(POI_DEFS[kind].src);
    return fs.find((x) => id != null && String(x.properties.id) === String(id)) || fs.find((x) => x.properties.name === name);
  }

  function select(sel, { fly = false } = {}) {
    state.sel = sel;
    const resetSel = ["sel-prov", "sel-glow", "sel-city", "sel-city-glow"];
    resetSel.forEach((l) => map.setFilter(l, ["==", ["get", "adcode"], -1]));
    if (sel.type === "province") { map.setFilter("sel-prov", ["==", ["get", "adcode"], sel.ad]); map.setFilter("sel-glow", ["==", ["get", "adcode"], sel.ad]); }
    if (sel.type === "city") { map.setFilter("sel-city", ["==", ["get", "adcode"], sel.ad]); map.setFilter("sel-city-glow", ["==", ["get", "adcode"], sel.ad]); }
    highlightLine(sel.type, sel.key, "sel");
    showDetail(sel);
    updateMarks();
    if (fly) flyTo(sel);
    writeHash();
  }
  function selCoord(sel) {
    if (sel.type === "province" || sel.type === "city") {
      const e = byAd.get(sel.ad) || [...byAd.values()].find((x) => x.f.properties.adcode === sel.ad);
      if (!e) return null;
      const p = e.f.properties; return p.center || p.centroid;
    }
    if (sel.type === "road" || sel.type === "rail") return sel.at;
    return findPoi(sel.type, sel.id, sel.name)?.geometry.coordinates;
  }
  function flyTo(sel) {
    if (sel.type === "road" || sel.type === "rail") {
      // 定位到整条线：用途经地级单元的范围
      const fs = arr(sel.props.via).map((n) => data.cities.features.find((c) => c.properties.name === n)).filter(Boolean);
      if (!fs.length) return;
      let b = [180, 90, -180, -90];
      for (const c of fs) { const x = bboxOf(c.geometry); b = [Math.min(b[0], x[0]), Math.min(b[1], x[1]), Math.max(b[2], x[2]), Math.max(b[3], x[3])]; }
      const pad = window.innerWidth < 720 ? { top: 110, bottom: window.innerHeight * 0.55, left: 20, right: 20 } : { top: 90, bottom: 60, left: 400, right: 80 };
      map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: pad, maxZoom: 9, duration: 1400, essential: true });
      return;
    }
    if (sel.type === "province" || sel.type === "city") {
      const e = findAdmin(sel.type, sel.ad); if (!e) return;
      const b = bboxOf(e.geometry);
      const pad = window.innerWidth < 720 ? { top: 110, bottom: window.innerHeight * 0.55, left: 20, right: 20 } : { top: 90, bottom: 60, left: 400, right: 80 };
      map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: pad, maxZoom: sel.type === "city" ? 8 : 6.5, duration: 1400, essential: true });
    } else {
      const c = selCoord(sel); if (c) map.flyTo({ center: c, zoom: Math.max(map.getZoom(), 10), duration: 1400, essential: true, offset: window.innerWidth < 720 ? [0, -120] : [160, 0] });
    }
  }
  const findAdmin = (type, ad) => (type === "province" ? data.provinces : data.cities).features.find((f) => f.properties.adcode === ad) ||
    (type === "city" ? data.provinces.features.find((f) => f.properties.adcode === ad) : null);

  const detail = $("#detail");
  function closeDetail() {
    detail.hidden = true; state.sel = null; document.body.classList.remove("panel-open");
    highlightLine(null, null, "sel");
    ["sel-prov", "sel-glow", "sel-city", "sel-city-glow"].forEach((l) => map.setFilter(l, ["==", ["get", "adcode"], -1]));
    updateMarks(); writeHash();
  }

  function showDetail(sel) {
    let html = "";
    if (sel.type === "province" || sel.type === "city") html = adminDetail(sel);
    else if (sel.type === "road" || sel.type === "rail") html = lineDetail(sel);
    else html = poiDetail(sel);
    detail.innerHTML = html;
    detail.hidden = false;
    if (window.innerWidth < 720) { document.body.classList.add("panel-open"); closeSide(); }
    detail.querySelector(".x").onclick = closeDetail;
    detail.querySelectorAll("[data-go]").forEach((el) => (el.onclick = () => {
      const [t, v, n] = el.dataset.go.split("|");
      select(t === "province" || t === "city" ? { type: t, ad: +v } : { type: t, id: v, name: n }, { fly: true });
    }));
    detail.querySelector("[data-act=fly]")?.addEventListener("click", () => flyTo(sel));
    detail.querySelector("[data-act=wp]")?.addEventListener("click", () => setWaypoint(sel));
    detail.querySelector("[data-act=share]")?.addEventListener("click", share);
    bindSrcLinks(detail);
  }

  function adminDetail(sel) {
    const level = sel.type;
    const f = findAdmin(level, sel.ad);
    const p = f?.properties || {};
    const it = statOf(level, sel.ad) || (level === "city" ? statOf("province", sel.ad) : null);
    const statLevel = statOf(level, sel.ad) ? level : "province";
    const parent = level === "city" ? findAdmin("province", +p.province_adcode)?.properties : null;
    const ms = levelMetrics(statLevel);
    let rows = "", grp = null, nVals = 0;
    for (const m of ms) {
      const v = it?.m?.[m.id];
      if (!v) continue;
      nVals++;
      if (m.group !== grp) { grp = m.group; rows += `<div class="grp">${esc(grp || "")}</div>`; }
      const rk = rankOf(statLevel, m.id, sel.ad);
      const hot = state.metric === m.id;
      rows += `<div class="row"><div class="k" title="${esc(m.desc || "")}">${hot ? "▶ " : ""}${esc(m.label)}<i>${v.y}</i></div>
        <div class="v">${fmtMetric(m, v.v)}<u>${esc(m.unit || "")}</u>${rk && m.higher_is !== "neutral_norank" ? `<span class="rk" title="在 ${rk[1]} 个地区中排名">#${rk[0]}</span>` : ""}</div></div>`;
    }
    // 三次产业结构条
    const g1 = it?.m?.gdp_1st?.v, g2 = it?.m?.gdp_2nd?.v, g3 = it?.m?.gdp_3rd?.v;
    let bar = "";
    if (g1 != null && g2 != null && g3 != null) {
      const t = g1 + g2 + g3;
      bar = `<div class="grp">产业结构</div><div class="bar"><i style="width:${(g1 / t) * 100}%;background:#5fe07a"></i><i style="width:${(g2 / t) * 100}%;background:#4fb4ff"></i><i style="width:${(g3 / t) * 100}%;background:#ff4fa3"></i></div>
        <div class="row"><div class="k" style="border:0;font-size:11.5px">第一产业 ${fmtNum((g1 / t) * 100, 1)}% · 第二产业 ${fmtNum((g2 / t) * 100, 1)}% · 第三产业 ${fmtNum((g3 / t) * 100, 1)}%</div><div class="v" style="border:0"></div></div>`;
    }
    // 区域内 POI
    const key = level === "province" ? "province_adcode" : "city_adcode";
    const inside = (src) => allFeatures(src).filter((x) => +x.properties[key] === sel.ad);
    const ap = inside("airports"), st = inside("stations"), uni = inside("universities"), sc = inside("scenic"), po = inside("ports");
    const chips = [["机场", ap.length], ["高铁站", st.length], ["港口", po.length], ["高校", uni.length], ["985", uni.filter((u) => u.properties.level === "985").length], ["5A 景区", sc.filter((s) => s.properties.grade === "5A").length], ["世界遗产", sc.filter((s) => s.properties.grade === "世界遗产").length]]
      .map(([k, n]) => `<span class="chip ${n ? "hot" : ""}">${k} ${n}</span>`).join("");
    const top = [...ap].sort((a, b) => (b.properties.pax ?? -1) - (a.properties.pax ?? -1)).slice(0, 3).map((x) => ["airport", x])
      .concat(uni.filter((u) => u.properties.level === "985").slice(0, 3).map((x) => ["university", x]))
      .concat(sc.filter((s) => s.properties.grade === "世界遗产").slice(0, 3).map((x) => ["scenic", x]));
    const topHTML = top.length ? `<div class="grp" style="margin-top:14px">重要地点</div><ul class="nearby">${top.map(([k, x]) => `<li data-go="${k}|${esc(x.properties.id)}|${esc(x.properties.name)}"><img src="${blipURL(blipKind(k, x.properties))}" alt="">${esc(x.properties.name)}<span class="dist">${k === "airport" && x.properties.pax != null ? fmtBig(x.properties.pax, "人次") : esc(x.properties.level || x.properties.grade || "")}</span></li>`).join("")}</ul>` : "";
    // 下辖地级市（省）
    let subs = "";
    if (level === "province") {
      const cs = data.cities.features.filter((c) => +c.properties.province_adcode === sel.ad);
      const mid = state.metric && levelMetrics("city").some((m) => m.id === state.metric) ? state.metric : "gdp";
      const mm = metricById.get(mid);
      const withV = cs.map((c) => [c, valOf("city", c.properties.adcode, mid)?.v ?? null]).sort((a, b) => (b[1] ?? -Infinity) - (a[1] ?? -Infinity));
      if (withV.length > 1) subs = `<div class="grp" style="margin-top:14px">下辖地级单元 · ${esc(mm?.label || "")}</div><ul class="nearby">${withV.slice(0, 8).map(([c, v]) => `<li data-go="city|${c.properties.adcode}"><span>${esc(c.properties.name)}</span><span class="dist">${v != null ? fmtMetric(mm, v) + " " + esc(mm.unit || "") : "—"}</span></li>`).join("")}</ul>${withV.length > 8 ? `<div class="src-line">共 ${withV.length} 个，点击地图查看更多</div>` : ""}`;
    }
    const usedSrc = new Set(); Object.values(it?.m || {}).forEach((v) => v?.s && String(v.s).split(",").forEach((s) => usedSrc.add(s.trim())));
    const kicker = level === "province" ? "PROVINCE · 省级行政区" : p.level === "district" ? "DISTRICT · 直辖市辖区" : "CITY · 地级行政区";
    return `<div class="d-head">
        <div class="d-kicker">${kicker}</div>
        <h2 class="d-title">${esc(p.name || it?.name || "")}</h2>
        <div class="d-sub">${parent ? `<a data-go="province|${parent.adcode}" style="cursor:pointer;color:#fff;text-decoration:underline">${esc(parent.name)}</a> · ` : ""}行政区划代码 ${sel.ad}</div>
        <div class="d-actions"><button data-act="fly">定位</button><button data-act="wp" class="wp">设为导航点</button><button data-act="share">分享</button></div>
        <button class="x" aria-label="关闭">✕</button>
      </div>
      <div class="panel-b">
        <div class="kv">${rows || `<div class="empty" style="grid-column:span 2">暂无${level === "city" ? "地级市" : ""}统计数据${p.adcode === 710000 ? "（国家统计局年鉴未包含台湾省数据）" : ""}</div>`}${bar}</div>
        <div style="margin-top:12px">${chips}</div>
        ${topHTML}${subs}
        <div class="src-line">${nVals ? `数据来源：${[...usedSrc].map((s) => srcLink(s)).join("；")}。右侧小字为统计年份，#为同级排名。` : ""}</div>
      </div>`;
  }

  function lineDetail(sel) {
    const p = sel.props, k = sel.type;
    const via = arr(p.via), provs = arr(p.provs);
    const rows = [];
    const row = (a, b, u = "") => rows.push(`<div class="row"><div class="k">${a}</div><div class="v">${b}<u>${u}</u></div></div>`);
    const off = p.off_s != null;
    if (k === "road" && p.ref) row("编号", esc(p.ref));
    if (k === "road" && p.off_group) row("路线类别<i>官方规划</i>", esc([p.off_group, p.off_kind].filter(Boolean).join(" · ")));
    if (p.off_name && p.off_name !== p.name) row("官方名称", esc(p.off_name));
    if (p.off_from || p.from) row(off && p.off_from ? "起讫点<i>官方</i>" : "起止<i>地图推算</i>", lineSub(p));
    if (p.off_km != null) row("全长<i>官方</i>", fmtNum(+p.off_km, 0), "km");
    else if (p.len_km) row("本图线路长度<i>地图计算</i>", fmtNum(p.len_km, 0), "km");
    if (p.off_speed != null) row("设计时速<i>官方</i>", fmtNum(+p.off_speed, 0), "km/h");
    if (p.off_opened) row("开通运营<i>官方</i>", esc(p.off_opened));
    if (+p.sections > 1 && p.sec_km != null) row("所点路段长度<i>地图计算</i>", fmtNum(p.sec_km, 0), "km");
    if (k === "rail" && p.speed && p.off_speed == null) row("所点路段限速<i>OSM</i>", fmtNum(+p.speed, 0), "km/h");
    if (provs.length) row("途经省级行政区", provs.length, "个");
    const offVia = arr(p.off_via), segs = arr(p.off_segs);
    if (via.length && !offVia.length) row("途经地级行政区<i>地图推算</i>", via.length, "个");
    const cityLinks = via.map((n) => {
      const c = data.cities.features.find((x) => x.properties.name === n);
      return c ? `<span class="chip" style="cursor:pointer" data-go="city|${c.properties.adcode}">${esc(n)}</span>` : `<span class="chip">${esc(n)}</span>`;
    }).join("");
    // 沿线高铁站（铁路）：按线路名匹配车站的 lines 属性
    let stations = "";
    if (k === "rail" && p.name) {
      const ss = allFeatures("stations").filter((s) => (s.properties.lines || []).includes(p.name)).sort((a, b) => (a.properties.tier || 3) - (b.properties.tier || 3));
      if (ss.length) stations = `<div class="grp" style="margin-top:14px;font:700 11px var(--font);letter-spacing:3px;color:var(--dim)">沿线车站 ${ss.length} 个（按等级）</div><ul class="nearby">${ss.slice(0, 12).map((s) => `<li data-go="station|${esc(s.properties.id)}|${esc(s.properties.name)}"><img src="${blipURL(blipKind("station", s.properties))}" alt="">${esc(s.properties.name)}<span class="dist">${["", "枢纽站", "中心站", "一般站"][s.properties.tier] || ""}</span></li>`).join("")}</ul>`;
    }
    return `<div class="d-head">
        <div class="d-kicker">${k === "road" ? "MOTORWAY · 高速公路" : "RAILWAY · " + railLabel(p)}</div>
        <h2 class="d-title" style="font-size:22px">${esc(p.off_name && k === "rail" ? p.off_name : lineTitle(p, k))}</h2>
        <div class="d-sub">${provs.map(esc).join(" · ")}</div>
        <div class="d-actions"><button data-act="fly">查看全线</button><button data-act="share">分享</button></div>
        <button class="x" aria-label="关闭">✕</button>
      </div>
      <div class="panel-b"><div class="kv">${rows.join("")}</div>
        ${offVia.length ? `<div class="grp" style="margin-top:14px;font:700 11px var(--font);letter-spacing:3px;color:var(--dim)">主要控制点（《国家公路网规划》）</div><div style="margin-top:6px">${offVia.map((n) => `<span class="chip hot">${esc(n)}</span>`).join("")}</div>`
          : via.length ? `<div class="grp" style="margin-top:14px;font:700 11px var(--font);letter-spacing:3px;color:var(--dim)">途经地级行政区（地图推算，沿线顺序）</div><div style="margin-top:6px">${cityLinks}</div>` : ""}
        ${segs.length ? `<div class="grp" style="margin-top:14px;font:700 11px var(--font);letter-spacing:3px;color:var(--dim)">分段官方数据</div><ul class="nearby">${segs.map((g) => `<li style="cursor:default"><span>${esc(g.seg || g.name || "")}${g.from && g.to ? `<small style="color:var(--dim);margin-left:6px">${esc(g.from)}—${esc(g.to)}</small>` : ""}</span><span class="dist">${[g.km != null ? fmtNum(+g.km, 0) + " km" : "", g.speed ? g.speed + " km/h" : "", g.opened ? String(g.opened).slice(0, 7) : ""].filter(Boolean).join(" · ")}</span></li>`).join("")}</ul>` : ""}
        ${p.off_note ? `<div class="src-line">官方数据说明：${esc(p.off_note)}</div>` : ""}
        ${stations}
        <div class="src-line">${off ? `官方信息：${srcLink(p.off_s)}${p.off_pub ? `（${esc(p.off_pub)}）` : ""}${p.off_url ? ` · <a href="${esc(p.off_url)}" target="_blank" rel="noopener">原文</a>` : ""}。` : ""}线路走向：${srcLink(p.s)}（© OpenStreetMap 贡献者）。标注“地图推算/地图计算”的项目由线路几何与行政边界计算，为近似值；有官方数据时优先显示官方值。</div></div>`;
  }

  function blipKind(kind, p) {
    if (kind === "university") return p.level === "985" ? "uni985" : p.level === "211" || p.level === "双一流" ? "uni211" : "uni";
    if (kind === "scenic") return p.grade === "世界遗产" ? "whs" : "scenic5a";
    if (kind === "station") return p.tier === 1 ? "station_hub" : p.tier === 2 ? "station" : "station_s";
    return POI_DEFS[kind].blip;
  }

  function poiDetail(sel) {
    const def = POI_DEFS[sel.type];
    const f = findPoi(sel.type, sel.id, sel.name);
    if (!f) return `<div class="d-head"><h2 class="d-title">${esc(sel.name || "")}</h2><button class="x">✕</button></div>`;
    const p = f.properties;
    const prov = findAdmin("province", +p.province_adcode)?.properties;
    const city = findAdmin("city", +p.city_adcode)?.properties;
    const rows = [];
    const row = (k, v, unit = "", extra = "") => rows.push(`<div class="row"><div class="k">${k}</div><div class="v">${v}<u>${unit}</u>${extra}</div></div>`);
    const total = allFeatures(def.src).filter((x) => x.properties.rank != null).length;
    if (sel.type === "airport") {
      if (p.iata || p.icao) row("代码", esc([p.iata, p.icao].filter(Boolean).join(" / ")));
      row("旅客吞吐量" + (p.y ? `<i>${p.y}</i>` : ""), p.pax != null ? fmtNum(p.pax / 1e4, 1) : "—", "万人次", p.rank ? `<span class="rk">#${p.rank}</span>` : "");
      if (p.cargo !== undefined) row("货邮吞吐量" + (p.y ? `<i>${p.y}</i>` : ""), p.cargo != null ? fmtNum(p.cargo / 1e4, 1) : "—", "万吨");
      if (p.movements !== undefined) row("起降架次" + (p.y ? `<i>${p.y}</i>` : ""), p.movements != null ? fmtNum(p.movements / 1e4, 1) : "—", "万架次");
    } else if (sel.type === "port") {
      row("货物吞吐量" + (p.y ? `<i>${p.y}</i>` : ""), p.throughput != null ? fmtNum(p.throughput, 0) : "—", "万吨", p.rank ? `<span class="rk">#${p.rank}</span>` : "");
      if (p.teu !== undefined) row("集装箱吞吐量" + (p.y ? `<i>${p.y}</i>` : ""), p.teu != null ? fmtNum(p.teu, 1) : "—", "万TEU");
    } else if (sel.type === "university") {
      if (p.level) row("层次", esc(p.level));
      if (p.tags) row("类别", esc([].concat(p.tags).join(" / ")));
      if (p.authority) row("主管部门", esc(p.authority));
      if (p.founded) row("创建年份", esc(p.founded));
    } else if (sel.type === "scenic") {
      if (p.grade) row("等级", esc(p.grade));
      if (p.category) row("类型", esc(p.category));
      if (p.year) row("列入/评定年份", esc(p.year));
    } else if (sel.type === "station") {
      row("车站等级<i>按线路数</i>", ["", "枢纽站", "中心站", "一般站"][p.tier] || "—");
      if (p.lines?.length) row("经过高铁线路", esc([].concat(p.lines).join("、")));
    }
    // 附近
    const c = f.geometry.coordinates;
    const near = [];
    for (const [k, d] of Object.entries(POI_DEFS)) for (const x of allFeatures(d.src)) {
      if (x === f) continue;
      const dist = haversine(c, x.geometry.coordinates);
      if (dist < 60) near.push([dist, k, x]);
    }
    near.sort((a, b) => a[0] - b[0]);
    const nearHTML = near.length ? `<div class="grp" style="margin-top:14px;font:700 11px var(--font);letter-spacing:3px;color:var(--dim)">附近 60 km</div><ul class="nearby">${near.slice(0, 8).map(([d, k, x]) => `<li data-go="${k}|${esc(x.properties.id)}|${esc(x.properties.name)}"><img src="${blipURL(blipKind(k, x.properties))}" alt="">${esc(x.properties.name)}<span class="dist">${fmtNum(d, d < 10 ? 1 : 0)} km</span></li>`).join("")}</ul>` : "";
    return `<div class="d-head">
        <div class="d-kicker"><img src="${blipURL(blipKind(sel.type, p), 18)}" style="width:16px;vertical-align:-3px;margin-right:6px" alt="">${def.kicker}</div>
        <h2 class="d-title" style="font-size:22px">${esc(p.name)}</h2>
        <div class="d-sub">${prov ? `<a data-go="province|${prov.adcode}" style="cursor:pointer;color:#fff;text-decoration:underline">${esc(prov.name)}</a>` : ""}${city && city.adcode !== prov?.adcode ? ` · <a data-go="city|${city.adcode}" style="cursor:pointer;color:#fff;text-decoration:underline">${esc(city.name)}</a>` : ""} · ${c[1].toFixed(3)}°N ${c[0].toFixed(3)}°E</div>
        <div class="d-actions"><button data-act="fly">定位</button><button data-act="wp" class="wp">设为导航点</button><button data-act="share">分享</button></div>
        <button class="x" aria-label="关闭">✕</button>
      </div>
      <div class="panel-b"><div class="kv">${rows.join("") || ""}</div>${p.note ? `<div class="src-line">注：${esc(p.note)}</div>` : ""}${nearHTML}
        <div class="src-line">来源：${srcLink(p.s, p.y)}${(p.s_coord || p.cs) && (p.s_coord || p.cs) !== p.s ? `；坐标：${srcLink(p.s_coord || p.cs)}` : ""}</div></div>`;
  }

  // ===================== 导航点 / GPS 线 =====================
  function setWaypoint(sel) {
    const c = selCoord(sel); if (!c) return;
    if (!state.waypoint || state.waypoint.done) { state.waypoint = { a: c, aName: nameOf(sel) }; toast(`起点：<b>${esc(nameOf(sel))}</b> · 再选一个地点设为终点`); }
    else {
      state.waypoint.b = c; state.waypoint.bName = nameOf(sel); state.waypoint.done = true;
      const d = haversine(state.waypoint.a, c);
      toast(`GPS：<b>${esc(state.waypoint.aName)}</b> → <b>${esc(state.waypoint.bName)}</b> · 直线距离 <b>${fmtNum(d, 0)} km</b> · 高铁 350km/h 约 <b>${fmtNum(d / 350, 1)}</b> 小时（理论）`, 6000);
    }
    updateMarks();
  }
  function nameOf(sel) {
    if (sel.type === "province" || sel.type === "city") return findAdmin(sel.type, sel.ad)?.properties.name || "";
    return sel.name || findPoi(sel.type, sel.id)?.properties.name || "";
  }
  function arc(a, b, n = 64) {
    const pts = []; const dx = b[0] - a[0], dy = b[1] - a[1]; const len = Math.hypot(dx, dy);
    for (let i = 0; i <= n; i++) {
      const t = i / n; const h = Math.sin(Math.PI * t) * len * 0.12;
      pts.push([a[0] + dx * t - (dy / len) * h, a[1] + dy * t + (dx / len) * h]);
    }
    return pts;
  }
  function updateMarks() {
    const marks = [];
    const wp = state.waypoint;
    if (wp?.a) marks.push(pt(wp.a, "blip-you"));
    if (wp?.b) marks.push(pt(wp.b, "blip-waypoint"));
    const route = wp?.b ? [{ type: "Feature", geometry: { type: "LineString", coordinates: arc(wp.a, wp.b) }, properties: {} }] : [];
    if (state.sel && !["province", "city"].includes(state.sel.type)) { const c = selCoord(state.sel); if (c && !(wp?.b && c === wp.b)) marks.push(pt(c, "blip-you")); }
    for (const m of [map, ctx.radar]) {
      if (!m.getSource("marks")) continue;
      m.getSource("marks").setData({ type: "FeatureCollection", features: marks });
      m.getSource("route").setData({ type: "FeatureCollection", features: route });
    }
  }
  const pt = (c, icon) => ({ type: "Feature", geometry: { type: "Point", coordinates: c }, properties: { icon } });

  // ===================== 搜索 =====================
  const index = [];
  for (const f of data.provinces.features) index.push({ n: f.properties.name, t: "province", sel: { type: "province", ad: f.properties.adcode }, sub: "省级行政区", w: 0 });
  for (const f of data.cities.features) {
    const p = f.properties;
    index.push({ n: p.name, t: "city", sel: { type: "city", ad: p.adcode }, sub: p.province || findAdmin("province", +p.province_adcode)?.properties.name || "", w: 1 });
  }
  for (const [k, d] of Object.entries(POI_DEFS)) for (const f of allFeatures(d.src)) {
    const p = f.properties;
    index.push({ n: p.name, alt: [p.iata, p.icao, p.alias].filter(Boolean).join(" "), t: k, sel: { type: k, id: p.id, name: p.name }, sub: d.label + (p.city ? " · " + p.city : ""), w: k === "airport" ? 2 : k === "scenic" ? 3 : 4, blip: blipKind(k, p) });
  }
  const sInput = $("#search-input"), sRes = $("#search-results");
  let sItems = [], sIdx = 0;
  sInput.addEventListener("input", () => {
    const q = sInput.value.trim().toLowerCase();
    if (!q) { sRes.hidden = true; sInput.setAttribute("aria-expanded", "false"); return; }
    const scored = [];
    for (const it of index) {
      const n = it.n.toLowerCase(); const alt = (it.alt || "").toLowerCase();
      let s = -1;
      if (n === q || n.replace(/(省|市|自治区|自治州|地区|盟)$/, "") === q) s = 0;
      else if (n.startsWith(q)) s = 1;
      else if (n.includes(q)) s = 2;
      else if (alt && alt.split(" ").some((a) => a.startsWith(q))) s = 1.5;
      if (s >= 0) scored.push([s * 10 + it.w + n.length / 100, it]);
    }
    scored.sort((a, b) => a[0] - b[0]);
    sItems = scored.slice(0, 12).map((x) => x[1]); sIdx = 0;
    renderSearch(q);
  });
  function renderSearch(q) {
    sRes.innerHTML = sItems.length ? sItems.map((it, i) => {
      const icon = it.blip ? blipURL(it.blip) : blipURL(it.t === "province" ? "capital" : "pcap");
      const nm = esc(it.n).replace(esc(q), `<mark>${esc(q)}</mark>`);
      return `<li role="option" data-i="${i}" aria-selected="${i === sIdx}"><img class="ri" src="${icon}" alt="">${nm}<span class="rt">${esc(it.sub)}</span></li>`;
    }).join("") : `<li style="color:var(--dim)">未找到“${esc(q)}”</li>`;
    sRes.hidden = false; sInput.setAttribute("aria-expanded", "true");
  }
  sRes.addEventListener("mousedown", (e) => { const li = e.target.closest("li[data-i]"); if (li) { e.preventDefault(); pickSearch(+li.dataset.i); } });
  sInput.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); sIdx = (sIdx + (e.key === "ArrowDown" ? 1 : -1) + sItems.length) % Math.max(1, sItems.length); renderSearch(sInput.value.trim().toLowerCase()); }
    else if (e.key === "Enter") { e.preventDefault(); if (sItems.length) pickSearch(sIdx); }
    else if (e.key === "Escape") { sInput.blur(); sRes.hidden = true; }
  });
  sInput.addEventListener("blur", () => setTimeout(() => (sRes.hidden = true), 150));
  function pickSearch(i) {
    const it = sItems[i]; if (!it) return;
    sRes.hidden = true; sInput.value = it.n; sInput.blur();
    select(it.sel, { fly: true });
  }

  // ===================== 排行榜 =====================
  const rankSel = $("#rank-metric");
  let rankLevel = "province";
  const POI_RANK = {
    airport: [["pax", "旅客吞吐量", "万人次", 1e4], ["cargo", "货邮吞吐量", "万吨", 1e4], ["movements", "起降架次", "万架次", 1e4]],
    port: [["throughput", "货物吞吐量", "万吨", 1], ["teu", "集装箱吞吐量", "万TEU", 1]],
  };
  function renderRank(level = rankLevel, keepMetric = false) {
    rankLevel = level;
    const opts = POI_RANK[level] ? POI_RANK[level].map(([id, label, unit]) => [id, `${label}（${unit}）`]) : levelMetrics(level).map((m) => [m.id, `${m.label}（${m.unit || ""}）`]);
    const prev = rankSel.value;
    rankSel.innerHTML = opts.map(([id, l]) => `<option value="${id}">${esc(l)}</option>`).join("");
    if (keepMetric && opts.some((o) => o[0] === prev)) rankSel.value = prev;
    else if (!POI_RANK[level] && state.metric && opts.some((o) => o[0] === state.metric)) rankSel.value = state.metric;
    drawRank();
  }
  rankSel.onchange = drawRank;
  function drawRank() {
    const mid = rankSel.value, list = $("#rank-list"), srcEl = $("#rank-src");
    let rows = [];
    if (POI_RANK[rankLevel]) {
      const [, , unit, div] = POI_RANK[rankLevel].find((x) => x[0] === mid) || [];
      const fs = allFeatures(rankLevel === "airport" ? "airports" : "ports").filter((f) => f.properties[mid] != null).sort((a, b) => b.properties[mid] - a.properties[mid]);
      rows = fs.slice(0, 50).map((f) => ({ name: f.properties.name, sub: f.properties.city || "", v: f.properties[mid] / div, unit, go: `${rankLevel}|${f.properties.id}|${f.properties.name}` }));
      const ys = new Set(fs.map((f) => f.properties.y)), ss = new Set(fs.map((f) => f.properties.s));
      srcEl.innerHTML = fs.length ? `来源：${[...ss].map((s) => srcLink(s)).join("；")} · ${[...ys].join("/")} 年` : "暂无数据";
    } else {
      const m = metricById.get(mid); if (!m) { list.innerHTML = `<div class="empty">暂无统计数据</div>`; return; }
      const items = Object.entries(stats[rankLevel]?.items || {}).filter(([, it]) => it.m?.[mid]?.v != null).sort((a, b) => b[1].m[mid].v - a[1].m[mid].v);
      rows = items.slice(0, rankLevel === "city" ? 100 : 40).map(([ad, it]) => ({ name: it.name || findAdmin(rankLevel, +ad)?.properties.name || ad, sub: rankLevel === "city" ? findAdmin("province", +it.province_adcode)?.properties.short || "" : "", v: it.m[mid].v, unit: m.unit, m, go: `${rankLevel}|${ad}` }));
      const ys = new Set(items.map(([, it]) => it.m[mid].y)), ss = new Set(items.map(([, it]) => it.m[mid].s));
      srcEl.innerHTML = `共 ${items.length} 个地区 · 来源：${[...ss].map((s) => srcLink(s)).join("；")} · ${[...ys].join("/")} 年${m.caveat ? "<br>注：" + esc(m.caveat) : ""}`;
    }
    const max = Math.max(...rows.map((r) => Math.abs(r.v)), 1e-9);
    list.innerHTML = rows.map((r, i) => `<li data-go="${esc(r.go)}"><span class="n">${i + 1}</span><span class="nm">${esc(r.name)}<small>${esc(r.sub)}</small></span><span class="val">${r.m ? fmtMetric(r.m, r.v) : fmtNum(r.v, 1)}</span><i class="fill" style="width:calc(${(Math.abs(r.v) / max) * 100}% - 40px)"></i></li>`).join("") || `<div class="empty">暂无数据</div>`;
    list.querySelectorAll("li").forEach((li) => (li.onclick = () => {
      const [t, v, n] = li.dataset.go.split("|");
      select(t === "province" || t === "city" ? { type: t, ad: +v } : { type: t, id: v, name: n }, { fly: true });
    }));
    bindSrcLinks(srcEl);
  }

  // ===================== 来源 Almanac =====================
  function renderAlmanac() {
    const body = $("#almanac-body");
    const fmtB = (b) => (b > 1e6 ? (b / 1e6).toFixed(1) + " MB" : (b / 1e3).toFixed(0) + " kB");
    body.innerHTML = `<div class="alm-intro">地图上每一个数字都来自下列公开数据。每个文件都记录了下载地址、下载时间和 SHA-256 校验值，可由 <code>python -m pipeline all</code> 自动重新下载与构建。缺失的数据保持空缺（“—”），不做估计填补。<br>
      本图为数据可视化示意图，非标准地图。显示坐标为 GCJ-02。</div>` +
      sources.map((s) => `<div class="alm-src" id="src-${esc(s.id)}"><h4>${esc(s.title)}<small>${esc(s.publisher)}</small></h4>
        <p>${esc(s.description || "")}</p>
        <div class="meta">用于：${esc((s.used_for || []).join("、"))}${s.vintage ? ` · 版本：${esc(s.vintage)}` : ""} · 许可：${esc(s.license || "")}<br>主页：<a href="${esc(s.homepage)}" target="_blank" rel="noopener">${esc(s.homepage)}</a></div>
        ${s.files?.length ? `<details><summary>${s.files.length} 个原始文件</summary>${s.files.slice(0, 60).map((f) => `<div><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.file)}</a> · ${fmtB(f.bytes)} · ${esc(f.retrieved?.slice(0, 10))}<br><code>sha256 ${esc(f.sha256)}</code></div>`).join("")}${s.files.length > 60 ? `<div>… 另有 ${s.files.length - 60} 个文件</div>` : ""}</details>` : ""}
      </div>`).join("");
  }
  function openAlmanac(id) {
    renderAlmanac(); $("#almanac").hidden = false; $("#btn-almanac").setAttribute("aria-expanded", "true");
    if (id) { const el = document.getElementById("src-" + id); if (el) { el.scrollIntoView({ block: "start" }); el.style.background = "rgba(255,79,163,.12)"; } }
  }
  function bindSrcLinks(root) { root.querySelectorAll("a[data-src]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); openAlmanac(a.dataset.src); })); }
  $("#link-almanac").onclick = (e) => { e.preventDefault(); openAlmanac(); };
  $("#almanac").addEventListener("click", (e) => { if (e.target.id === "almanac") closeAlmanac(); });
  function closeAlmanac() { $("#almanac").hidden = true; $("#btn-almanac").setAttribute("aria-expanded", "false"); }

  // ===================== 面板开关 =====================
  function closeSide() { for (const id of ["layers-panel", "rank-panel"]) { $("#" + id).hidden = true; } $("#btn-layers").setAttribute("aria-expanded", "false"); $("#btn-rank").setAttribute("aria-expanded", "false"); document.body.classList.remove("side-open"); }
  function toggleSide(id, btn) {
    const el = $("#" + id), open = el.hidden;
    closeSide();
    if (open) {
      el.hidden = false; $(btn).setAttribute("aria-expanded", "true"); document.body.classList.add("side-open");
      if (id === "rank-panel") renderRank(rankLevel, true);
      if (window.innerWidth < 720) { detail.hidden = true; document.body.classList.remove("panel-open"); }
    }
  }
  $("#btn-layers").onclick = () => toggleSide("layers-panel", "#btn-layers");
  $("#btn-rank").onclick = () => toggleSide("rank-panel", "#btn-rank");
  $("#btn-almanac").onclick = () => ($("#almanac").hidden ? openAlmanac() : closeAlmanac());
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => { const id = b.dataset.close; if (id === "almanac") closeAlmanac(); else closeSide(); }));
  $("#z-in").onclick = () => map.zoomIn(); $("#z-out").onclick = () => map.zoomOut();
  $("#z-home").onclick = () => map.fitBounds(ctx.CHINA_BOUNDS, { padding: ctx.homePadding(), duration: 1200 });

  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input,select,textarea")) return;
    if (e.key === "/" || (e.key === "k" && (e.ctrlKey || e.metaKey))) { e.preventDefault(); sInput.focus(); }
    else if (e.key === "l" || e.key === "L") toggleSide("layers-panel", "#btn-layers");
    else if (e.key === "r" || e.key === "R") toggleSide("rank-panel", "#btn-rank");
    else if (e.key === "d" || e.key === "D") $("#btn-almanac").click();
    else if (e.key === "h" || e.key === "H") $("#z-home").click();
    else if (e.key === "Escape") { if (!$("#almanac").hidden) closeAlmanac(); else if (!detail.hidden) closeDetail(); else closeSide(); }
  });

  // ===================== 当前位置 HUD =====================
  const w1 = $("#whereami .w1"), w2 = $("#whereami .w2");
  function whereAmI() {
    const c = map.getCenter(), pt = [c.lng, c.lat], z = map.getZoom();
    const prov = data.provinces.features.find((f) => pointInGeom(pt, f.geometry));
    let city = null;
    if (prov && z >= 5) city = data.cities.features.find((f) => +f.properties.province_adcode === prov.properties.adcode && pointInGeom(pt, f.geometry));
    const scale = z < 4.5 ? "全国" : z < 6.5 ? "省域" : z < 9 ? "城市" : "局部";
    w1.textContent = city ? city.properties.name : prov ? prov.properties.name : z < 4.5 ? "中华人民共和国" : "海域 / 境外";
    w2.innerHTML = `${city && prov ? esc(prov.properties.name) + " · " : ""}${scale}视图 · <b>${c.lat.toFixed(2)}°N ${c.lng.toFixed(2)}°E</b>`;
  }
  let wt = null;
  map.on("move", () => { if (!wt) wt = setTimeout(() => { wt = null; whereAmI(); }, 120); });
  map.on("moveend", () => { whereAmI(); writeHash(); });

  // ===================== URL 状态 / 分享 =====================
  function writeHash() {
    const c = map.getCenter();
    const q = new URLSearchParams();
    q.set("v", `${map.getZoom().toFixed(2)}/${c.lat.toFixed(3)}/${c.lng.toFixed(3)}`);
    if (state.metric) { q.set("m", state.metric); q.set("lv", state.level); }
    if (state.sel && !["road", "rail"].includes(state.sel.type)) q.set("s", state.sel.type === "province" || state.sel.type === "city" ? `${state.sel.type}:${state.sel.ad}` : `${state.sel.type}:${state.sel.id}`);
    const off = TOGGLES.filter((t) => !state.toggles[t.id]).map((t) => t.id);
    if (off.length) q.set("off", off.join(","));
    history.replaceState(null, "", "#" + q.toString().replace(/%2F/g, "/").replace(/%3A/g, ":").replace(/%2C/g, ","));
  }
  async function share() {
    writeHash();
    try { await navigator.clipboard.writeText(location.href); toast("链接已复制到剪贴板"); }
    catch { toast("复制失败，请手动复制地址栏链接"); }
  }

  // ===================== 初始化 =====================
  applyToggles();
  ctx.radar.once("idle", applyToggles);
  if (hash.get("lv") === "city") { state.level = "city"; $("#choro-level").querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", b.dataset.level === "city")); }
  if (hash.get("m") && metricById.has(hash.get("m"))) state.metric = hash.get("m");
  renderMetricList();
  applyChoro();
  const s = hash.get("s");
  if (s) {
    const [t, v] = s.split(":");
    const fly = !hash.get("v");
    if (t === "province" || t === "city") select({ type: t, ad: +v }, { fly });
    else if (POI_DEFS[t]) { const f = findPoi(t, v); if (f) select({ type: t, id: f.properties.id, name: f.properties.name }, { fly }); }
  }
  whereAmI();
  window.__ui = { state, select, setMetric, openAlmanac };
}
