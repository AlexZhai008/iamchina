// GTA 风格地图 Blip：圆形底 + 白色符号 + 深色描边，全部用代码绘制。
export const BLIPS = {
  airport:    { color: "#4fb4ff", label: "机场" },
  airport_s:  { color: "#4fb4ff", label: "机场（小）", small: true, glyph: "airport" },
  station_hub:{ color: "#ff2e5b", label: "高铁枢纽站", big: true, glyph: "station" },
  station:    { color: "#ff4f6a", label: "高铁中心站" },
  station_s:  { color: "#ff7d92", label: "高铁一般站", small: true, glyph: "station" },
  port:       { color: "#2ee6d6", label: "港口" },
  uni985:     { color: "#ffd23f", label: "985 高校", glyph: "uni" },
  uni211:     { color: "#ffb23d", label: "211 / 双一流", glyph: "uni" },
  uni:        { color: "#c9a86a", label: "高校", small: true, glyph: "uni" },
  scenic5a:   { color: "#5fe07a", label: "5A 景区", glyph: "scenic" },
  whs:        { color: "#b07cff", label: "世界遗产", glyph: "whs" },
  capital:    { color: "#ff4fa3", label: "首都", glyph: "star" },
  pcap:       { color: "#ffffff", label: "省会", glyph: "dot" },
  waypoint:   { color: "#b05cff", label: "导航点", glyph: "waypoint" },
  you:        { color: "#ffffff", label: "所选", glyph: "you" },
};

const G = {
  airport(c) { // 飞机
    c.beginPath();
    c.moveTo(0, -9); c.bezierCurveTo(1.6, -9, 1.6, -6, 1.6, -4.5);
    c.lineTo(1.6, -1.5); c.lineTo(9, 3); c.lineTo(9, 5); c.lineTo(1.6, 2.6);
    c.lineTo(1.4, 6.5); c.lineTo(3.8, 8.3); c.lineTo(3.8, 9.6); c.lineTo(0, 8.6);
    c.lineTo(-3.8, 9.6); c.lineTo(-3.8, 8.3); c.lineTo(-1.4, 6.5); c.lineTo(-1.6, 2.6);
    c.lineTo(-9, 5); c.lineTo(-9, 3); c.lineTo(-1.6, -1.5); c.lineTo(-1.6, -4.5);
    c.bezierCurveTo(-1.6, -6, -1.6, -9, 0, -9); c.closePath(); c.fill();
  },
  station(c) { // 高铁车头
    c.beginPath();
    c.moveTo(-6, 6); c.lineTo(-6, -3); c.quadraticCurveTo(-6, -8.5, 0, -8.5); c.quadraticCurveTo(6, -8.5, 6, -3); c.lineTo(6, 6); c.closePath(); c.fill();
    c.save(); c.globalCompositeOperation = "destination-out";
    c.beginPath(); c.moveTo(-4, -2); c.quadraticCurveTo(-4, -6.4, 0, -6.4); c.quadraticCurveTo(4, -6.4, 4, -2); c.closePath(); c.fill();
    c.beginPath(); c.arc(-3, 2.6, 1.2, 0, 7); c.arc(3, 2.6, 1.2, 0, 7); c.fill();
    c.restore();
    c.lineWidth = 1.6; c.beginPath(); c.moveTo(-4, 6.5); c.lineTo(-6.5, 9.5); c.moveTo(4, 6.5); c.lineTo(6.5, 9.5); c.stroke();
  },
  port(c) { // 锚
    c.lineWidth = 2; c.lineCap = "round";
    c.beginPath(); c.arc(0, -6.3, 2, 0, 7); c.stroke();
    c.beginPath(); c.moveTo(0, -4.2); c.lineTo(0, 8); c.moveTo(-4.2, -1.5); c.lineTo(4.2, -1.5); c.stroke();
    c.beginPath(); c.moveTo(-7, 2.5); c.quadraticCurveTo(-6, 8, 0, 8); c.quadraticCurveTo(6, 8, 7, 2.5); c.stroke();
    c.beginPath(); c.moveTo(-7, 2.5); c.lineTo(-8.6, 4.6); c.lineTo(-5.6, 4.5); c.fill();
    c.beginPath(); c.moveTo(7, 2.5); c.lineTo(8.6, 4.6); c.lineTo(5.6, 4.5); c.fill();
  },
  uni(c) { // 学位帽
    c.beginPath(); c.moveTo(0, -7); c.lineTo(10, -2.5); c.lineTo(0, 2); c.lineTo(-10, -2.5); c.closePath(); c.fill();
    c.beginPath(); c.moveTo(-5.5, 0); c.lineTo(-5.5, 4.5); c.quadraticCurveTo(0, 8, 5.5, 4.5); c.lineTo(5.5, 0); c.lineTo(0, 2.6); c.closePath(); c.fill();
    c.lineWidth = 1.3; c.beginPath(); c.moveTo(8, -1.5); c.lineTo(8, 5); c.stroke();
    c.beginPath(); c.arc(8, 5.6, 1.3, 0, 7); c.fill();
  },
  scenic(c) { // 山 + 太阳
    c.beginPath(); c.arc(4.5, -5, 2.4, 0, 7); c.fill();
    c.beginPath(); c.moveTo(-9.5, 7); c.lineTo(-3, -3.5); c.lineTo(0.5, 1.5); c.lineTo(3, -1.5); c.lineTo(9.5, 7); c.closePath(); c.fill();
  },
  whs(c) { // 牌楼/古建
    c.beginPath(); c.moveTo(-10, -4); c.quadraticCurveTo(0, -7, 10, -4); c.lineTo(10, -2.6); c.quadraticCurveTo(0, -5, -10, -2.6); c.closePath(); c.fill();
    c.beginPath(); c.moveTo(-1.5, -8.5); c.lineTo(1.5, -8.5); c.lineTo(2.5, -5.6); c.lineTo(-2.5, -5.6); c.closePath(); c.fill();
    c.fillRect(-7, -1.5, 14, 2);
    c.fillRect(-6.5, 0.5, 2.2, 8); c.fillRect(4.3, 0.5, 2.2, 8); c.fillRect(-1.1, 0.5, 2.2, 5);
  },
  star(c) {
    c.beginPath();
    for (let i = 0; i < 10; i++) { const r = i % 2 ? 3.8 : 9, a = -Math.PI / 2 + i * Math.PI / 5; c.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
    c.closePath(); c.fill();
  },
  dot(c) { c.beginPath(); c.arc(0, 0, 4, 0, 7); c.fill(); },
  waypoint(c) {
    c.beginPath(); c.moveTo(0, 9); c.bezierCurveTo(-8, 0, -7, -8, 0, -8); c.bezierCurveTo(7, -8, 8, 0, 0, 9); c.fill();
    c.save(); c.globalCompositeOperation = "destination-out"; c.beginPath(); c.arc(0, -2, 2.8, 0, 7); c.fill(); c.restore();
  },
  you(c) { c.beginPath(); c.moveTo(0, -9); c.lineTo(7, 8); c.lineTo(0, 4); c.lineTo(-7, 8); c.closePath(); c.fill(); },
};

/** 绘制一个 blip 到 canvas，返回 {canvas, ctx}。size = 逻辑像素直径。 */
export function drawBlip(kind, size = 26, ratio = 2) {
  const spec = BLIPS[kind];
  const glyph = G[spec.glyph || kind];
  const px = Math.round(size * ratio);
  const cv = document.createElement("canvas");
  cv.width = cv.height = px + 4 * ratio;
  const c = cv.getContext("2d");
  const s = px / 26;
  c.translate(cv.width / 2, cv.height / 2);
  c.scale(s, s);
  const r = 11.5;
  if (kind === "pcap") {
    c.beginPath(); c.arc(0, 0, 6.5, 0, 7); c.fillStyle = "#0a0b14"; c.fill();
    c.beginPath(); c.arc(0, 0, 4.6, 0, 7); c.fillStyle = "#fff"; c.fill();
    c.beginPath(); c.arc(0, 0, 2, 0, 7); c.fillStyle = "#0a0b14"; c.fill();
    return cv;
  }
  // 阴影
  c.shadowColor = "rgba(0,0,0,0.55)"; c.shadowBlur = 4; c.shadowOffsetY = 1.2;
  c.beginPath(); c.arc(0, 0, r + 1.6, 0, 7); c.fillStyle = "#0a0b14"; c.fill();
  c.shadowColor = "transparent";
  // 底色（轻微渐变）
  const g = c.createLinearGradient(0, -r, 0, r);
  g.addColorStop(0, lighten(spec.color, 0.18)); g.addColorStop(1, spec.color);
  c.beginPath(); c.arc(0, 0, r, 0, 7); c.fillStyle = g; c.fill();
  // 符号
  const dark = ["#ffffff", "#ffd23f", "#ffb23d", "#5fe07a", "#2ee6d6", "#c9a86a"].includes(spec.color);
  c.fillStyle = c.strokeStyle = dark ? "#11131c" : "#ffffff";
  c.save(); c.scale(0.82, 0.82); glyph(c); c.restore();
  return cv;
}

function lighten(hex, k) {
  const n = parseInt(hex.slice(1), 16);
  const f = (v) => Math.round(v + (255 - v) * k);
  return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
}

const _urls = {};
export function blipURL(kind, size = 24) {
  const key = kind + size;
  if (!_urls[key]) _urls[key] = drawBlip(kind, size, 2).toDataURL();
  return _urls[key];
}

/** 把所有 blip 注册到 MapLibre 地图。 */
export function addBlipImages(map) {
  const ratio = 2;
  for (const kind of Object.keys(BLIPS)) {
    const size = BLIPS[kind].small ? 17 : BLIPS[kind].big ? 32 : 24;
    const cv = drawBlip(kind, size, ratio);
    const img = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height);
    if (!map.hasImage("blip-" + kind)) map.addImage("blip-" + kind, img, { pixelRatio: ratio });
  }
}
