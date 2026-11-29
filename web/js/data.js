// 数据加载、格式化与配色工具
const cache = new Map();

export async function load(path, fallback = null) {
  if (cache.has(path)) return cache.get(path);
  const p = fetch("data/" + path)
    .then((r) => (r.ok ? r.json() : fallback))
    .catch(() => fallback);
  cache.set(path, p);
  return p;
}

export const EMPTY_FC = { type: "FeatureCollection", features: [] };

export function fmtNum(v, digits) {
  if (v == null || Number.isNaN(v)) return "—";
  const a = Math.abs(v);
  if (digits == null) digits = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 10 ? 1 : 2;
  return v.toLocaleString("zh-CN", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

/** 大数转中文单位：人次/吨 等 */
export function fmtBig(v, unit = "") {
  if (v == null) return "—";
  if (Math.abs(v) >= 1e8) return fmtNum(v / 1e8, 2) + " 亿" + unit;
  if (Math.abs(v) >= 1e4) return fmtNum(v / 1e4, 1) + " 万" + unit;
  return fmtNum(v, 0) + (unit ? " " + unit : "");
}

export function fmtMetric(metric, v) {
  if (v == null) return "—";
  const d = metric?.digits ?? (metric?.format?.includes(".") ? metric.format.split(".")[1].length : undefined);
  return fmtNum(v, d);
}

// GTA6 日落配色：深紫 → 品红 → 橙 → 金黄
export const RAMP = ["#2a1a4a", "#5a1f6e", "#9a2a7f", "#d93a7c", "#ff5f6a", "#ff8a4a", "#ffb43d", "#ffe066"];
// 发散：青 ← 中性 → 粉
export const RAMP_DIV = ["#1aa7b8", "#3fc6c9", "#8fdcd2", "#e8e6ef", "#f6a3c9", "#ef5fa4", "#c42a83"];

export function quantileBreaks(values, n) {
  const v = values.filter((x) => x != null && isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return [];
  const out = [];
  for (let i = 1; i < n; i++) out.push(v[Math.min(v.length - 1, Math.floor((i / n) * v.length))]);
  return out;
}

export function colorFor(value, breaks, ramp) {
  if (value == null) return null;
  let i = 0;
  while (i < breaks.length && value >= breaks[i]) i++;
  return ramp[Math.min(i, ramp.length - 1)];
}

export function haversine(a, b) {
  const R = 6371, toR = Math.PI / 180;
  const dLat = (b[1] - a[1]) * toR, dLng = (b[0] - a[0]) * toR;
  const s = Math.sin(dLat / 2) ** 2 + Math.cos(a[1] * toR) * Math.cos(b[1] * toR) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(s));
}

export function escapeHTML(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** 简单的 bbox 计算 */
export function bboxOf(geom) {
  let w = 180, s = 90, e = -180, n = -90;
  const walk = (c) => {
    if (typeof c[0] === "number") { if (c[0] < w) w = c[0]; if (c[0] > e) e = c[0]; if (c[1] < s) s = c[1]; if (c[1] > n) n = c[1]; }
    else c.forEach(walk);
  };
  walk(geom.coordinates);
  return [w, s, e, n];
}

/** 点是否在多边形内（射线法）用于前端兜底的空间查询 */
export function pointInGeom(pt, geom) {
  const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.type === "MultiPolygon" ? geom.coordinates : [];
  for (const poly of polys) {
    let inside = false;
    for (let r = 0; r < poly.length; r++) {
      const ring = poly[r];
      for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        const [xi, yi] = ring[i], [xj, yj] = ring[j];
        if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < ((xj - xi) * (pt[1] - yi)) / (yj - yi) + xi) inside = !inside;
      }
    }
    if (inside) return true;
  }
  return false;
}
