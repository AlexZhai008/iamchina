// MapLibre 样式：GTA 风格的中国开放世界地图
import { EMPTY_FC } from "./data.js";

export const C = {
  ocean: "#0f3447",
  oceanDeep: "#0a2433",
  neighbor: "#272c31",
  neighborLine: "#454b52",
  land: "#4a5840",
  water: "#2a6f8e",
  lake: "#174a62",
  border: "#f4f1fa",
  pink: "#ff4fa3",
  sun: "#ffd23f",
  hsr: "#ff5c7a",
  motorway: "#ffc94a",
  halo: "#0a0b14",
};

const FONT = ["Noto Sans Medium"];


const FONT_R = ["Noto Sans Regular"];
const FONT_I = ["Noto Sans Italic"];

/**
 * @param {object} d  { terrain, country, provinces, cities, ... } (GeoJSON 对象或 URL)
 */
export function buildStyle(d) {
  const src = (data, extra = {}) => ({ type: "geojson", data: data || EMPTY_FC, ...extra });
  const sources = {
    neighbors: src(d.neighbors),
    country: src(d.country),
    provinces: src(d.provinces, { promoteId: "adcode" }),
    cities: src(d.cities, { promoteId: "adcode" }),
    provLine: src(d.provLine),
    nanhai: src(d.nanhai),
    countryLine: src(d.countryLine),
    rivers: src(d.rivers),
    lakes: src(d.lakes),
    oceanLabels: src(d.oceanLabels),
    provLabels: src(d.provLabels),
    cityLabels: src(d.cityLabels),
    motorways: src(d.motorways, { tolerance: 0.6 }),
    mwShared: src(d.mwShared, { tolerance: 0.6 }),
    motorwaysLo: src(d.motorwaysLo, { tolerance: 0.8 }),
    hsr: src(d.hsr, { tolerance: 0.6 }),
    airports: src(d.airports),
    stations: src(d.stations),
    ports: src(d.ports),
    universities: src(d.universities),
    scenic: src(d.scenic),
    route: src(EMPTY_FC),
    marks: src(EMPTY_FC),
  };
  if (d.terrain) {
    sources.terrain = {
      type: "raster",
      tiles: [new URL("data/terrain/tiles/{z}/{x}/{y}.png", location.href).href.replace("%7Bz%7D", "{z}").replace("%7Bx%7D", "{x}").replace("%7By%7D", "{y}")],
      tileSize: d.terrain.tileSize || 256,
      minzoom: d.terrain.minzoom ?? 3,
      maxzoom: d.terrain.maxzoom ?? 7,
      bounds: d.terrain.bounds,
    };
    if (d.terrain.bathy) {
      sources.bathy = { type: "raster", tiles: [sources.terrain.tiles[0].replace("/tiles/", "/bathy/")], tileSize: 256,
        minzoom: d.terrain.minzoom ?? 3, maxzoom: Math.min(d.terrain.maxzoom ?? 7, 7), bounds: d.terrain.bounds };
    }
  }

  const layers = [
    { id: "bg", type: "background", paint: { "background-color": C.ocean } },
  ];
  if (sources.bathy) layers.push({ id: "bathy", type: "raster", source: "bathy", paint: { "raster-opacity": 0.9, "raster-fade-duration": 0 } });
  layers.push(
    { id: "neighbors", type: "fill", source: "neighbors", paint: { "fill-color": C.neighbor, "fill-opacity": 1 } },
    { id: "neighbors-line", type: "line", source: "neighbors", paint: { "line-color": C.neighborLine, "line-width": 0.8 } },
    // 国土外发光
    { id: "country-glow", type: "line", source: "country", paint: { "line-color": "#000", "line-width": ["interpolate", ["linear"], ["zoom"], 3, 10, 8, 26], "line-blur": ["interpolate", ["linear"], ["zoom"], 3, 8, 8, 20], "line-opacity": ["interpolate", ["linear"], ["zoom"], 3, 0.45, 5, 0.25, 6.5, 0] } },
    { id: "country-fill", type: "fill", source: "country", paint: { "fill-color": C.land } },
  );
  if (sources.terrain) layers.push(
    { id: "terrain", type: "raster", source: "terrain", paint: { "raster-fade-duration": 120, "raster-resampling": "linear" } },
    // 境外陆地压暗，突出“可游玩区域”，同时遮住地形瓦片边缘
    { id: "neighbors-dim", type: "fill", source: "neighbors", paint: { "fill-color": C.neighbor, "fill-opacity": 1 } },
    { id: "neighbors-line2", type: "line", source: "neighbors", paint: { "line-color": "#5a616a", "line-width": 0.8, "line-opacity": 0.8 } },
  );
  layers.push(
    // 数据着色（feature-state c）
    { id: "choro-prov", type: "fill", source: "provinces", layout: { visibility: "none" },
      paint: { "fill-color": ["to-color", ["coalesce", ["feature-state", "c"], "rgba(0,0,0,0)"]], "fill-opacity": ["interpolate", ["linear"], ["zoom"], 6, ["case", ["boolean", ["feature-state", "hover"], false], 0.92, 0.8], 9, ["case", ["boolean", ["feature-state", "hover"], false], 0.6, 0.42]], "fill-antialias": false } },
    { id: "choro-city", type: "fill", source: "cities", layout: { visibility: "none" },
      paint: { "fill-color": ["to-color", ["coalesce", ["feature-state", "c"], "rgba(0,0,0,0)"]], "fill-opacity": ["interpolate", ["linear"], ["zoom"], 6, ["case", ["boolean", ["feature-state", "hover"], false], 0.92, 0.8], 9, ["case", ["boolean", ["feature-state", "hover"], false], 0.6, 0.42]], "fill-antialias": false } },
    // 命中测试用（透明）
    { id: "hit-prov", type: "fill", source: "provinces", paint: { "fill-color": "#000", "fill-opacity": 0 } },
    { id: "hit-city", type: "fill", source: "cities", minzoom: 5, paint: { "fill-color": "#000", "fill-opacity": 0 } },
    // 水系
    { id: "lakes", type: "fill", source: "lakes", paint: { "fill-color": C.lake, "fill-outline-color": "#2f7fa0" } },
    { id: "rivers", type: "line", source: "rivers",
      filter: ["<=", ["coalesce", ["get", "rank"], 9], ["step", ["zoom"], 3, 4.5, 5, 5.5, 7, 7, 12]],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": C.water, "line-opacity": 0.95,
        "line-width": ["interpolate", ["linear"], ["zoom"], 3, ["max", 0.4, ["-", 1.8, ["*", 0.3, ["coalesce", ["get", "rank"], 5]]]], 8, ["max", 0.9, ["-", 4.5, ["*", 0.5, ["coalesce", ["get", "rank"], 5]]]]] } },
    // 地级市界
    { id: "city-line", type: "line", source: "cities", minzoom: 5,
      paint: { "line-color": "#ffffff", "line-opacity": ["interpolate", ["linear"], ["zoom"], 5, 0, 6, 0.22, 9, 0.35], "line-width": 0.7, "line-dasharray": [3, 2] } },
    // 高速公路
    { id: "mw-lo", type: "line", source: "motorways", maxzoom: 6, layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": C.motorway, "line-opacity": ["interpolate", ["linear"], ["zoom"], 3.5, 0.0, 4.5, 0.35, 6, 0.6], "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.4, 6, 0.9] } },
    { id: "mw-case", type: "line", source: "motorways", minzoom: 6, layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": "#1d1a12", "line-opacity": 0.85, "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 6, 1.8, 9, 4, 12, 10] } },
    { id: "mw", type: "line", source: "motorways", minzoom: 6, layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": ["match", ["get", "kind"], "trunk", "#f0e2b6", C.motorway], "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 6, 0.8, 9, 2.2, 12, 6.5] } },
    // 高铁
    { id: "hsr-glow", type: "line", source: "hsr", layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": C.hsr, "line-opacity": ["interpolate", ["linear"], ["zoom"], 3, 0.15, 8, 0.35], "line-blur": 3, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 2, 10, 8] } },
    { id: "hsr-case", type: "line", source: "hsr", minzoom: 6.5, layout: { "line-join": "round" },
      paint: { "line-color": "#1a0f16", "line-width": ["interpolate", ["linear"], ["zoom"], 6.5, 2.6, 12, 6] } },
    { id: "hsr", type: "line", source: "hsr", layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": C.hsr, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.6, 6, 1.2, 12, 3.4] } },
    { id: "hsr-tick", type: "line", source: "hsr", minzoom: 7.5,
      paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 7.5, 0.8, 12, 1.6], "line-dasharray": [2, 4] } },
    // 道路/铁路：命中测试（透明粗线）与悬停/选中高亮（在原线基础上提亮，不另画亮带）
    { id: "hit-mw-lo", type: "line", source: "motorways", minzoom: 5, maxzoom: 6, paint: { "line-color": "#000", "line-opacity": 0, "line-width": 10 } },
    { id: "hit-mw", type: "line", source: "motorways", minzoom: 6, paint: { "line-color": "#000", "line-opacity": 0, "line-width": 12 } },
    { id: "hit-hsr", type: "line", source: "hsr", minzoom: 5, paint: { "line-color": "#000", "line-opacity": 0, "line-width": 10 } },
    ...["motorwaysLo", "motorways", "hsr"].flatMap((source0) => {
      // 低缩放也用完整高速数据（低精度文件会丢掉短路段，看起来像虚线）
      const source = source0 === "motorwaysLo" ? "motorways" : source0;
      const zr = source0 === "motorwaysLo" ? { maxzoom: 6 } : source0 === "motorways" ? { minzoom: 6 } : {};
      const road = source !== "hsr";
      const base = road
        ? (source0 === "motorwaysLo" ? ["interpolate", ["linear"], ["zoom"], 4, 0.4, 6, 0.9]
          : ["interpolate", ["exponential", 1.6], ["zoom"], 6, 0.8, 9, 2.2, 12, 6.5])
        : ["interpolate", ["linear"], ["zoom"], 3, 0.6, 6, 1.2, 12, 3.4];
      return [
        { id: `hl-${source0}-glow`, type: "line", source, ...zr, filter: ["==", ["get", "id"], "__none__"], layout: { "line-cap": "round", "line-join": "round" },
          paint: { "line-color": road ? C.motorway : C.hsr, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 4, 10, 9], "line-blur": 3, "line-opacity": 0.35 } },
        { id: `hl-${source0}`, type: "line", source, ...zr, filter: ["==", ["get", "id"], "__none__"], layout: { "line-cap": "round", "line-join": "round" },
          paint: { "line-color": road ? "#fff1bd" : "#ffc4d0", "line-width": base.map((v, i) => (i >= 4 && i % 2 === 0 ? ["+", v, 0.8] : v)) } },
      ];
    }),
    // 共线路段（同一路段多条高速共用、OSM 只标一个编号）：随所属线路一起提亮
    { id: "hl-shared-glow", type: "line", source: "mwShared", filter: ["==", ["get", "refs"], "__none__"], layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": C.motorway, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 4, 10, 9], "line-blur": 3, "line-opacity": 0.35 } },
    { id: "hl-shared", type: "line", source: "mwShared", filter: ["==", ["get", "refs"], "__none__"], layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#fff1bd", "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 4, 1.2, 6, 1.7, 9, 3.0, 12, 7.3] } },
    // 省界 & 国界
    { id: "prov-line-case", type: "line", source: "provLine", layout: { "line-join": "round" },
      paint: { "line-color": "#000", "line-opacity": 0.35, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 2, 8, 4.5] } },
    { id: "prov-line", type: "line", source: "provLine", layout: { "line-join": "round" },
      paint: { "line-color": C.border, "line-opacity": 0.72, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.6, 8, 1.6] } },
    // 国界：有 country-line（land/coast 拆分）时陆地边界用霓虹粉，海岸线细白；否则统一处理
    ...(d.countryLine ? [
      { id: "coast-line", type: "line", source: "countryLine", filter: ["==", ["get", "kind"], "coast"], layout: { "line-join": "round" },
        paint: { "line-color": "#d9f2ff", "line-opacity": 0.55, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.5, 8, 1.2] } },
      { id: "country-line-glow", type: "line", source: "countryLine", filter: ["!=", ["get", "kind"], "coast"], layout: { "line-join": "round" },
        paint: { "line-color": C.pink, "line-opacity": 0.5, "line-blur": 3, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 5, 8, 10] } },
      { id: "country-line", type: "line", source: "countryLine", filter: ["!=", ["get", "kind"], "coast"], layout: { "line-join": "round" },
        paint: { "line-color": "#ffe3f1", "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1.4, 8, 2.6] } },
    ] : [
      { id: "country-line-glow", type: "line", source: "country", layout: { "line-join": "round" },
        paint: { "line-color": "#ffffff", "line-opacity": 0.12, "line-blur": 2, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 3, 8, 6] } },
      { id: "country-line", type: "line", source: "country", layout: { "line-join": "round" },
        paint: { "line-color": "#f4eef8", "line-opacity": 0.85, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.9, 8, 1.8] } },
    ]),
    { id: "nanhai", type: "fill", source: "nanhai", filter: ["==", ["get", "kind"], "nanhai_dash"],
      paint: { "fill-color": "#ffffff", "fill-opacity": 0.95 } },
    { id: "nanhai-edge", type: "line", source: "nanhai", filter: ["==", ["get", "kind"], "nanhai_dash"],
      paint: { "line-color": "#ffffff", "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1.2, 8, 1] } },
    // 悬停与选中
    { id: "hover-prov", type: "line", source: "provinces", filter: ["==", ["get", "adcode"], -1],
      paint: { "line-color": C.pink, "line-width": 3, "line-blur": 0.5 } },
    { id: "hover-city", type: "line", source: "cities", filter: ["==", ["get", "adcode"], -1],
      paint: { "line-color": C.pink, "line-width": 2.4 } },
    { id: "sel-glow", type: "line", source: "provinces", filter: ["==", ["get", "adcode"], -1],
      paint: { "line-color": C.sun, "line-width": 10, "line-blur": 8, "line-opacity": 0.6 } },
    { id: "sel-prov", type: "line", source: "provinces", filter: ["==", ["get", "adcode"], -1],
      paint: { "line-color": C.sun, "line-width": 2.6 } },
    { id: "sel-city-glow", type: "line", source: "cities", filter: ["==", ["get", "adcode"], -1],
      paint: { "line-color": C.sun, "line-width": 9, "line-blur": 7, "line-opacity": 0.6 } },
    { id: "sel-city", type: "line", source: "cities", filter: ["==", ["get", "adcode"], -1],
      paint: { "line-color": C.sun, "line-width": 2.4 } },
    // GPS 导航线
    { id: "route-case", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#1a0830", "line-width": 9, "line-opacity": 0.8 } },
    { id: "route", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#b05cff", "line-width": 5 } },
    { id: "route-dash", type: "line", source: "route", layout: { "line-cap": "round" },
      paint: { "line-color": "#f3e6ff", "line-width": 1.6, "line-dasharray": [1, 3] } },
    // 海域名称
    { id: "ocean-labels", type: "symbol", source: "oceanLabels",
      layout: { "text-field": ["get", "name"], "text-font": FONT_I, "text-size": ["interpolate", ["linear"], ["zoom"], 3, ["match", ["get", "kind"], "sea", 13, 10], 7, ["match", ["get", "kind"], "sea", 20, 12]],
        "text-letter-spacing": ["match", ["get", "kind"], "sea", 0.6, 0.2], "text-max-width": 8 },
      paint: { "text-color": "#8cc3d8", "text-opacity": 0.85, "text-halo-color": "rgba(5,20,30,.6)", "text-halo-width": 1 } },
  );
  // POI blips
  const poi = (id, source, filter, icon, minzoom, extra = {}) => ({
    id, type: "symbol", source, minzoom, filter,
    layout: {
      "icon-image": icon, "icon-allow-overlap": !!extra.overlap, "icon-ignore-placement": !!extra.overlap, "icon-padding": 1,
      "icon-size": ["interpolate", ["linear"], ["zoom"], 3, 0.72, 7, 0.9, 11, 1.05],
      "symbol-sort-key": extra.sort || 0,
      "text-field": ["step", ["zoom"], "", extra.textZ || 8.5, ["get", "name"]],
      "text-font": FONT_R, "text-size": 11.5, "text-offset": [0, 1.35], "text-anchor": "top", "text-optional": true, "text-max-width": 9,
    },
    paint: { "text-color": "#f5f3fb", "text-halo-color": C.halo, "text-halo-width": 1.4 },
  });
  layers.push(
    poi("poi-uni-3", "universities", ["!", ["in", ["get", "level"], ["literal", ["985", "211", "双一流"]]]], "blip-uni", 7.5, { textZ: 10 }),
    poi("poi-uni-2", "universities", ["in", ["get", "level"], ["literal", ["211", "双一流"]]], "blip-uni211", 5.5, { textZ: 9.5 }),
    poi("poi-uni", "universities", ["==", ["get", "level"], "985"], "blip-uni985", 3, { textZ: 8.5, overlap: true }),
    poi("poi-scenic-2", "scenic", ["!=", ["get", "grade"], "世界遗产"], "blip-scenic5a", 4.8, { textZ: 8.5 }),
    poi("poi-scenic", "scenic", ["==", ["get", "grade"], "世界遗产"], "blip-whs", 2, { textZ: 7.5, overlap: true }),
    poi("poi-station", "stations", [">=", ["coalesce", ["get", "tier"], 3], 3], "blip-station_s", 7.5, { textZ: 9.5 }),
    poi("poi-station-2", "stations", ["==", ["get", "tier"], 2], "blip-station", 5.8, { textZ: 7.5 }),
    poi("poi-station-1", "stations", ["==", ["get", "tier"], 1], "blip-station_hub", 4.2, { textZ: 6, overlap: true }),
    poi("poi-port-2", "ports", [">", ["coalesce", ["get", "rank"], 99], 12], "blip-port", 6, { sort: ["coalesce", ["get", "rank"], 99], textZ: 7 }),
    poi("poi-port", "ports", ["<=", ["coalesce", ["get", "rank"], 99], 12], "blip-port", 2, { sort: ["coalesce", ["get", "rank"], 99], textZ: 6.5, overlap: true }),
    poi("poi-airport-2", "airports", [">", ["coalesce", ["get", "rank"], 999], 40], "blip-airport_s", 5.5, { sort: ["coalesce", ["get", "rank"], 999], textZ: 8 }),
    poi("poi-airport-1", "airports", ["all", [">", ["coalesce", ["get", "rank"], 999], 12], ["<=", ["coalesce", ["get", "rank"], 999], 40]], "blip-airport", 4.3, { sort: ["coalesce", ["get", "rank"], 999], textZ: 7, overlap: true }),
    poi("poi-airport", "airports", ["<=", ["coalesce", ["get", "rank"], 999], 12], "blip-airport", 2, { sort: ["coalesce", ["get", "rank"], 999], textZ: 7, overlap: true }),
  );
  // 城市 & 省份标签
  layers.push(
    ...[["city-labels", 4.4, ["any", [">=", ["get", "cap"], 1], ["<=", ["get", "prank"], 2]]], ["city-labels-2", 5.6, ["all", ["==", ["get", "cap"], 0], ["==", ["get", "prank"], 5]]], ["city-labels-3", 6.4, ["all", ["==", ["get", "cap"], 0], ["==", ["get", "prank"], 8]]]].map(([id, minzoom, filter]) => ({
      id, type: "symbol", source: "cityLabels", minzoom, filter,
      layout: {
        "text-field": ["get", "label"], "text-font": FONT,
        "text-size": ["interpolate", ["linear"], ["zoom"], 4.4, ["match", ["get", "cap"], 2, 13, 1, 12, 11], 9, ["match", ["get", "cap"], 2, 19, 1, 17, 15]],
        "icon-image": ["match", ["get", "cap"], 2, "blip-capital", 1, "blip-pcap", ""], "icon-size": ["match", ["get", "cap"], 2, 0.7, 0.85],
        "text-variable-anchor": ["top", "bottom", "right", "left"], "text-radial-offset": ["match", ["get", "cap"], 0, 0, 0.9],
        "symbol-sort-key": ["-", 10, ["coalesce", ["get", "cap"], 0]], "text-padding": 3,
      },
      paint: { "text-color": ["match", ["get", "cap"], 2, "#ffe7f3", "#ffffff"], "text-halo-color": C.halo, "text-halo-width": 1.6, "text-halo-blur": 0.5 },
    })),
    { id: "prov-labels", type: "symbol", source: "provLabels", maxzoom: 7.2,
      layout: {
        "text-field": ["step", ["zoom"], ["get", "short"], 4.8, ["get", "name"]], "text-font": FONT,
        "text-size": ["interpolate", ["linear"], ["zoom"], 2.5, 10, 4, 14, 6, 20], "text-letter-spacing": ["interpolate", ["linear"], ["zoom"], 3, 0.1, 6, 0.4],
        "text-max-width": 10, "text-padding": 2, "symbol-sort-key": ["coalesce", ["get", "sort"], 0],
      },
      paint: { "text-color": "#ffffff", "text-opacity": ["interpolate", ["linear"], ["zoom"], 6.2, 1, 7.2, 0],
        "text-halo-color": "rgba(10,11,20,.85)", "text-halo-width": 1.8 } },
    { id: "marks", type: "symbol", source: "marks",
      layout: { "icon-image": ["get", "icon"], "icon-allow-overlap": true, "icon-ignore-placement": true, "icon-size": 1.25, "icon-anchor": ["match", ["get", "icon"], "blip-waypoint", "bottom", "center"] } },
  );

  // Blip 放置优先级：后绘制的图层先放置（优先显示）
  const PRI = ["poi-uni-3", "poi-station", "poi-scenic-2", "poi-uni-2", "poi-station-2", "poi-uni", "poi-scenic", "poi-station-1", "poi-port-2", "poi-port", "poi-airport-2", "poi-airport-1", "poi-airport"];
  const poiLayers = PRI.map((id) => layers.find((l) => l.id === id)).filter(Boolean);
  const firstPoi = layers.findIndex((l) => PRI.includes(l.id));
  const rest = layers.filter((l) => !PRI.includes(l.id));
  rest.splice(firstPoi, 0, ...poiLayers);
  layers.length = 0; layers.push(...rest);

  return {
    version: 8,
    glyphs: new URL("fonts/{fontstack}/{range}.pbf", location.href).href.replace("%7Bfontstack%7D", "{fontstack}").replace("%7Brange%7D", "{range}"),
    sources,
    layers,
  };
}

/** 雷达小地图样式（轻量） */
export function buildRadarStyle(d) {
  const st = buildStyle({ terrain: d.terrain, country: d.country, provLine: d.provLine, neighbors: d.neighbors, nanhai: d.nanhai, hsr: d.hsr, motorwaysLo: d.motorwaysLo, motorways: d.motorways, lakes: d.lakes });
  const keep = new Set(["bg", "bathy", "neighbors", "country-fill", "terrain", "neighbors-dim", "lakes", "mw-lo", "mw", "hsr", "prov-line", "country-line", "nanhai", "route-case", "route", "marks", "nanhai-edge"]);
  st.layers = st.layers.filter((l) => keep.has(l.id));
  return st;
}
