# 数据契约（DATA_CONTRACTS）

所有浏览器加载的数据都在 `web/data/` 下，由 `pipeline/` 生成。**这是 pipeline 与前端之间唯一的接口**，修改格式必须同步更新本文件。

## 通用规则

- **坐标系：GCJ-02**（中国大陆公开网络地图要求的加密坐标）。DataV 边界本身即 GCJ-02；所有 WGS-84 来源（OSM、Wikidata、OurAirports、Natural Earth、ETOPO 等）写出前必须用 `pipeline/core/coords.py::wgs84_to_gcj02` 转换。
- 坐标保留 5 位小数（约 1 m）；线/面需要按用途简化（见各文件体积预算）。
- **不允许虚构数据**。缺失值写 `null`，不写 0；估算值必须在 `note` 中注明。
- 每个统计值都必须可追溯：使用 **值对象** `{"v": 数值, "y": 统计年份, "s": 来源 id}`，可选 `"note"`。`s` 必须是 `web/data/sources.json` 里的某个 `id`。
- 行政区划代码使用 6 位 `adcode`（民政部/GB/T 2260），整数。
- JSON 紧凑输出（`separators=(",",":")`），UTF-8，不转义中文（`ensure_ascii=False`）。

## 1. 地理底图 `web/data/geo/`

| 文件 | 内容 | 预算 |
|---|---|---|
| `country.geojson` | 中国国界面（含台湾、港澳、南海诸岛岛屿），1 个或少量 Feature，`properties: {name:"中华人民共和国"}` | ≤ 600 kB |
| `country-line.geojson` | 国界线（与 country 面完全重合），2 个 Feature（MultiLineString）：`properties:{kind:"land"\|"coast"}`，land = 与周边国家接壤的陆地边界，coast = 海岸线（含岛屿）。港澳与内地的分界不在其中（属于内部界线） | ≤ 600 kB |
| `nanhai.geojson` | 南海断续线（DataV `100000_JD`，原样）。2 个 Feature：`kind:"nanhai_dash"` = 原始几何 **MultiPolygon**（每段断续线是细长多边形，可用 fill 或 line 图层绘制）；`kind:"nanhai_dash_line"` = 由各段推导的中心线 MultiLineString（非原始数据，仅供线样式）。`properties:{kind, exact}` | 小 |
| `provinces.geojson` | 34 个省级行政区面。`properties: {adcode, name, short, center:[lng,lat], centroid:[lng,lat]}` | ≤ 2 MB |
| `provinces-line.geojson` | 省界线（去除与国界重合部分可选）`properties:{kind:"province"}` | ≤ 1 MB |
| `cities.geojson` | 地级行政区面（含地级市、地区、自治州、盟；直辖市按区县或整体作为一个单元，需在 `properties.level` 说明）。`properties: {adcode, name, province_adcode, province, level, center, centroid}`。**level 取值**：`"city"`（地级市/地区/自治州/盟）、`"county"`（省直辖县级单位，adcode 形如 xx90xx）、`"municipality"`（北京/天津/上海/重庆整体一个单元，adcode=省级代码）、`"sar"`（香港/澳门整体）、`"province"`（台湾省整体，DataV 无下级）。共 370 个单元，与 provinces/country 拓扑完全一致（详见 docs/data_sources/geo.md） | ≤ 5 MB |
| `neighbors.geojson` | 周边国家/地区面（Natural Earth，**中国视角 worldview** 版本），范围 [40,-15,165,65]，与中国国界无缝相接，`properties:{name_zh, name_en, a3}` | ≤ 1 MB |
| `rivers.geojson` | 主要河流（LineString/MultiLineString），`properties:{name, name_en, rank, lake_centerline}`（rank 1=长江黄河干流 … 5，数字越大越小） | ≤ 1.5 MB |
| `lakes.geojson` | 主要湖泊/水库面 `properties:{name, name_en, kind, rank}` | ≤ 600 kB |
| `ocean_labels.geojson` | 海域/海峡/岛屿名称点 `properties:{name, kind:"sea"\|"island"\|"strait", rank, s}`（rank 1 最先显示） | 小 |

## 2. 地形 `web/data/terrain/`

- `tiles/{z}/{x}/{y}.png`：Web 墨卡托 XYZ 栅格瓦片（256 px），z=3..8，覆盖中国及周边范围，为 **风格化地形底色 + 山体阴影**（GTA 风格：低饱和绿/沙色陆地，雪山浅色，海洋留透明或单独着色）。
- `terrain.json`：`{minzoom, maxzoom, bounds:[w,s,e,n], tileSize:256, source:"<source id>", note}`。
- 可选 `hillshade.png` + `hillshade.json`（单张全国概览图，`bounds`）。
- 由于栅格源为 WGS-84，生成瓦片时按 GCJ-02 偏移（约 500 m）可忽略，需在 `note` 中说明。

## 3. 统计 `web/data/stats/`

### `metrics.json`
指标字典（数组），前端据此生成图层、排行榜和详情面板：
```json
[{"id":"gdp","label":"地区生产总值","unit":"亿元","group":"经济","level":["province","city"],
  "format":"0,0","higher_is":"good|bad|neutral","desc":"…","caveat":"…"}]
```
建议指标 id（尽量齐全，取不到的不要编）：
`pop`(常住人口,万人) `area`(面积,km²) `density`(人口密度,人/km²，可由 pop/area 计算，s 标明两个来源用逗号分隔) `gdp`(亿元) `gdp_pc`(人均GDP,元) `gdp_growth`(%) `gdp_1st/2nd/3rd`(三次产业增加值,亿元) `share_2nd/share_3rd`(%) `birth_rate`(‰) `death_rate`(‰) `natural_growth`(‰) `urbanization`(%) `pop_inflow`(省外流入人口,万人,七普) `pop_outflow`(流出到省外,万人,七普) `net_migration`(净流入) `income_pc`(居民人均可支配收入,元) `retail`(社会消费品零售总额,亿元) `fiscal_rev`(一般公共预算收入,亿元) `aged65`(65岁及以上占比%) `edu_college`(每10万人大学文化程度人数)

### `provinces.json` / `cities.json`
```json
{"meta":{"generated":"ISO时间","note":"…"},
 "items":{"110000":{"name":"北京市","m":{"pop":{"v":2185.8,"y":2023,"s":"nbs_yearbook_2024"}, "gdp":{…}}}}}
```
`cities.json` 每项另含 `"province_adcode"`。

### `timeseries.json`（可选）
`{"province":{"110000":{"gdp":{"s":"…","series":[[2014,21330.8],…]}}}}`

## 4. 兴趣点与交通 `web/data/poi/`

全部为 GeoJSON FeatureCollection（GCJ-02）。每个 Feature 的 `properties` 至少含 `id`, `name`, `s`(来源 id)，以及可选 `city_adcode`, `province_adcode`（空间关联结果）。

| 文件 | 几何 | 额外属性 |
|---|---|---|
| `airports.geojson` | Point | `iata, icao, pax`(旅客吞吐量,人次), `cargo`(货邮,吨), `movements`(起降架次), `y`(统计年份), `rank` |
| `hsr_lines.geojson` | LineString | `name`, `speed`(设计时速 km/h，可空), `kind:"hsr"\|"rail"` |
| `hsr_stations.geojson` | Point | `name`, `kind:"hsr"` |
| `motorways.geojson` | LineString | `ref`(如 G4), `name`, `kind:"motorway"\|"trunk"` |
| `ports.geojson` | Point | `throughput`(货物吞吐量,万吨), `teu`(集装箱,万TEU), `y`, `rank` |
| `universities.geojson` | Point | `level:"985"\|"211"\|"双一流"\|"本科"\|"专科"`, `city`, `founded`(可空) |
| `scenic.geojson` | Point | `grade:"5A"\|"世界遗产"`, `category`(自然/文化/混合) |

线要素需要简化：全国范围文件 ≤ 4 MB；可另提供 `*-lod0.geojson` 低精度版本供小比例尺使用。

## 5. 搜索索引 `web/data/search.json`
`[{"n":"名称","t":"province|city|airport|station|university|scenic|port","c":[lng,lat],"a":adcode或null,"p":"所属省"}]`（由 build 汇总生成）

## 6. 数据来源目录 `web/data/sources.json`
与原 usaciv 相同的结构：
```json
[{"id":"nbs_yearbook_2024","title":"中国统计年鉴2024","publisher":"国家统计局","homepage":"https://www.stats.gov.cn/sj/ndsj/2024/indexch.htm",
  "license":"…","description":"…","used_for":["省级人口","GDP"],"vintage":"2023 年数据",
  "files":[{"file":"…","url":"…","retrieved":"ISO","sha256":"…","bytes":123}]}]
```
由 `python -m pipeline catalog` 从各 Source 的 `SourceInfo` 和 `data/raw/<id>/manifest.json` 自动生成。手工录入（例如从公报 PDF 摘录）的数据也必须把原始文件下载进 `data/raw/<id>/` 并保留 URL 和 sha256。
