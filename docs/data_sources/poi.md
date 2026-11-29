# 交通与兴趣点（POI）数据来源

产出目录：`web/data/poi/`（GeoJSON FeatureCollection，**GCJ-02**，坐标 5 位小数）。
生成：`python -m pipeline fetch <源>` → `process` → `build poi_airports poi_osm_lines poi_scenic poi_universities poi_ports` → `check`。
所有原始文件在 `data/raw/<源 id>/`，`manifest.json` 记录 URL、sha256、字节数、下载时间；`sources.json`（catalog）据此生成。
每个要素 `properties.s` = 数值/名录来源 id，`s_coord` = 坐标来源 id（若不同）；统计值带年份 `y`。
各文件 `meta` 字段记录匹配率、未匹配名单等构建统计。

> **OSM 署名（必需）**：高铁/铁路/车站/高速公路图层及部分高校坐标来自 OpenStreetMap，
> 许可为 ODbL 1.0，前端须在地图上显示 **“© OpenStreetMap contributors”**（链接 https://www.openstreetmap.org/copyright）。

## 源一览

| 源 id | 内容 | 发布者 / URL | 许可 | 年份 / 版本 |
|---|---|---|---|---|
| `poi_caac_airports` | 《2025年全国民用运输机场生产统计公报》附件《2025年全国民用运输机场吞吐量排名.xlsx》（及公报 PDF） | 中国民用航空局 http://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/t20260226_230119.html | 政府公开信息 | 2025 年 |
| `poi_ourairports` | airports.csv（坐标、IATA/ICAO） | OurAirports https://davidmegginson.github.io/ourairports-data/airports.csv | Public Domain | 下载日快照 |
| `poi_wikidata_airports` | SPARQL：中国（含港澳台）带 IATA 或 ICAO 的条目中文名/别名/坐标 | Wikidata https://query.wikidata.org/ | CC0 | 下载日快照 |
| `poi_osm_rail` | Overpass：railway=rail 高速（highspeed=yes 或 maxspeed≥160）与干线（usage=main），及其 400 m 内 railway=station | OpenStreetMap，Overpass API（maps.mail.ru 镜像 / overpass-api.de） | ODbL 1.0 | 下载日快照 |
| `poi_osm_motorway` | Overpass：highway=motorway | 同上 | ODbL 1.0 | 下载日快照 |
| `poi_osm_education` | Overpass：中国境内 amenity=university/college 中心点 | 同上 | ODbL 1.0 | 下载日快照 |
| `poi_mot_ports` | 《2025年港口货物、集装箱吞吐量》PDF（1-12 月累计，主要港口） | 交通运输部综合规划司 https://xxgk.mot.gov.cn/jigou/zhghs/202601/t20260130_4199411.html | 政府公开信息 | 2025 年 |
| `poi_wikidata_ports` | SPARQL：中文名为“<港口名>港”的条目坐标 | Wikidata | CC0 | 下载日快照 |
| `poi_moe_universities` | 《全国普通高等学校名单》（截至 2026-06-17，xls）；“211工程”学校名单（2005）；“985工程”学校名单（2006）；第二轮“双一流”建设高校及建设学科名单（2022，PDF 附件 1） | 教育部 http://www.moe.gov.cn/jyb_xxgk/s5743/s5744/202606/t20260618_1441074.html 等 | 政府公开信息 | 2026 年名单 |
| `poi_wikidata_universities` | SPARQL：中国高等教育机构（Q38723 及子类）中文名/别名/坐标/成立时间 | Wikidata | CC0 | 下载日快照 |
| `poi_unesco_whc` | 世界遗产名录 XML（类别、列入年份、组成部分坐标） | UNESCO 世界遗产中心 https://whc.unesco.org/en/list/xml/ | © UNESCO，公开发布 | 下载日版本 |
| `poi_wikidata_scenic` | SPARQL：国家 5A 级旅游景区（Q6838244）条目；世界遗产（P757）中文名 | Wikidata | CC0 | 下载日快照 |
| `nhn_plan` | 《国家公路网规划》附件1 国家高速公路网路线方案表（PDF） | 国家发展改革委、交通运输部 https://www.ndrc.gov.cn/xxgk/zcfb/ghwb/202207/t20220712_1330358.html | 政府公开信息 | 2022年7月 |
| `hsr_official` | 高铁线路官方全长/设计时速/起终点/开通日期（70 个网页，逐条证据句） | 国铁集团、人民网、新华社等（见 `off_pub`） | 政府/中央媒体公开发布 | 各报道日期 |
| `poi_datav_lookup` | DataV.GeoAtlas 省级/地级边界与中心点（空间关联、港口坐标兜底） | 阿里云 DataV https://geo.datav.aliyun.com/areas_v3/bound/ | DataV 公开数据 | 下载日快照 |

## 各文件

### `airports.geojson`（Point，284 个）
- 268 个境内运输机场：`poi_caac_airports` 2025 年 旅客吞吐量 `pax`（人次）、货邮 `cargo`（吨）、起降 `movements`（架次）、`pax_prev`（2024）、`rank`（旅客名次）、`cargo_rank`、`mov_rank`，`y`=2025。
- 匹配：公报“城市/机场”简称 ↔ Wikidata 中文名/别名（含 OurAirports keywords 中文）打分匹配 → IATA/ICAO → OurAirports 坐标。**匹配率 268/268（100%）**。
  无 IATA 的 三沙/永兴（ZJYX）按 ICAO 匹配；呼和浩特/白塔：OurAirports 已把 ZBHH 改给新的盛乐机场，故对 Wikidata 标注已关闭的条目改用 Wikidata 坐标。
  `name` 为 Wikidata 简体中文名，无简体名时用公报名拼成“城市+机场名+机场”；`caac_name` 为公报原名。
- 连城/冠豸山、黔东南/黎平 2025 年旅客吞吐量为空（公报空白），`pax:null` 并有 `note`。公报注：铜仁德江、蚌埠滕湖机场已颁证未通航，未列入。
- 16 个港澳台机场（OurAirports `scheduled_service=yes`）：仅位置，`pax/cargo/movements/y/rank` 为 null，`s:"poi_ourairports"`，`region`。
- 注意：少数机场 OurAirports 与 Wikidata 坐标相差 >5 km（构建日志列出），以 OurAirports 为准。

### `hsr_lines.geojson` / `hsr_lines-lod0.geojson` / `rail_lines.geojson`（LineString 或 MultiLineString）
- 来源 `poi_osm_rail`（OSM，ODbL）。按 120 个 4°×4° 瓦片查询 Overpass，合并去重。
- `kind:"hsr"`：railway=rail 且 highspeed=yes 或 maxspeed ≥ 200（**包含 200 km/h 提速既有干线**）；`speed` 取 OSM maxspeed（km/h，可空；highspeed=yes 但标注 120/160 的保留原值）。前端可用 `speed>=250` 只显示新建客专。
- `kind:"rail"`（rail_lines.geojson）：usage=main 或 maxspeed 160–199 的非 service 线路。
- 排除：service=*（站线、侧线、联络线中的 service 段）、railway≠rail（地铁 subway、轻轨 light_rail、单轨、有轨电车本来就不在查询内）、usage=tourism/military/test、货运专线（railway:traffic_mode=freight）；用 DataV 国界（缓冲 2 km）剔除邻国线路。
- 处理：WGS-84→GCJ-02；双线/并行线去重（≥80% 采样点距已保留线路 ≤45 m 的 way 丢弃）；端点相接的 way 连成链；Douglas-Peucker（hsr 0.0005°，rail 0.002°，lod0 0.01°）；按 (kind, name, speed) 分组为一个要素。体积：hsr 1.3 MB、lod0 0.2 MB、rail 1.3 MB。
- `name` 为 OSM name（如“京沪高速铁路”），约有少量无名线段 `name:null`。

### `hsr_stations.geojson`（Point，2180 个）
- OSM railway=station（不含 halt；排除 station=subway/light_rail/monorail/tram、subway/light_rail=yes 且非 train=yes、货场/线路所/编组站等），且距 kind=hsr 线路 ≤ 约 200 m；同名 3 km 内去重。`name` 统一为“××站”，`osm_name` 为原名。
- 注意：因包含 200 km/h 提速干线，结果中含部分普速/城际车站（如上海七宝站），并非全部为“高铁站”。抽查武汉（汉孝城际的金银潭/天河街/盘龙城为国铁城际车站，OSM train=yes，不是地铁站）、上海、广州、北京均未发现地铁站。

### `motorways.geojson`（693 个）/ `motorways-lod0.geojson`（458 个）
- 来源 `poi_osm_motorway`（OSM，ODbL），highway=motorway（不含匝道 motorway_link、不含 trunk）。
- 按 `ref`（首个编号，如 G4、S20）分组；无 ref 的按名称分组（台湾/香港多为此类）。`ref` 仅保留 G/S 开头编号，`name` 取该组最常见名称。
- 处理（为保证 z10–11 下路网连续）：WGS-84→GCJ-02；只有当一侧车道 ≥98% 的采样点都在另一侧 45 m 以内时才去掉这一侧（否则两侧都保留，避免出现断口）；每组用 shapely `line_merge` 合并后再 `simplify(preserve_topology=True)`，全国文件不丢弃短线段。
- 体积：全国文件 ≤ 6 MB（预算经主 QA 同意从 4 MB 放宽），坐标保留 4 位小数（≈11 m，z13 以下小于一个像素），容差见 `meta.tolerance_deg`；lod0 ≤ 800 kB，3 位小数，丢弃 <0.05° 的短线（仅用于小比例尺）。
- 验证：用 Pillow 在 z10 范围渲染北京、上海，统计“悬空端点”（2.5 px 内无其他线）——旧版本 250/278 个，新版本仅剩真实的路段终点（高速转为快速路/国道处）。

### `scenic.geojson`（291 个）
- 世界遗产 61 处（`grade:"世界遗产"`，`s:"poi_unesco_whc"`）：UNESCO 名录中 iso_code 含 cn 的遗产地（含跨国的丝绸之路）；`category` 文化/自然/混合，`y`=列入年份，`whc_id`、`parts`（组成部分数）、`url`。坐标优先用 Wikidata 遗产条目 P625，否则 UNESCO 第一个中国境内组成部分坐标；系列遗产只标一处（`note`）。中文名来自 Wikidata（57/61），4 处无中文名用英文名。
- 5A 级景区 230 处（`grade:"5A"`，`category:null`，`s:"poi_wikidata_scenic"`，`y`=Wikidata 记录的评定年份，多为空）：Wikidata 中 P31=Q6838244 的 248 个条目，去掉无坐标 3 个、坐标不在中国 2 个等。
- **缺口**：文化和旅游部官方 5A 名录（截至 2025 年约 350 余家）未能直接下载——文旅部“名录查询”页面（mct.gov.cn/tourism）为前端应用，数据只能经未公开的 POST 接口获取，本次未使用；Wikidata 覆盖约 2/3，且可能滞后。若需完整名录，应改为下载文旅部公告附件或经授权使用该接口。

### `universities.geojson`（Point，1816 个）
- 名单：`poi_moe_universities` 《全国普通高等学校名单》截至 2026-06-17，共 2952 所（本科 1412、专科 1540，不含港澳台、不含成人高校）。
- `level`：985 > 211 > 双一流 > 本科/专科（取最高一级）；另有布尔 `is985`、`is211`、`syl`，`edu_level`（本科/专科），`city`（名单“所在地”），`province`，`authority`（主管部门），`remark`（民办/中外合作办学等），`code`（学校标识码），`founded`（Wikidata P571 成立年份，多数为空）。
  - 985：教育部 2006 名单 39 所（国防科学技术大学为军队院校，不在名单内）→ 38 所。
  - 211：教育部 2005 名单 112 条；“中国石油大学/中国地质大学/中国矿业大学”按“X（北京）/X（华东/武汉）”展开；军医大学、国防科大不在教育部名单内。
  - 双一流：2022 第二轮名单 147 所；更名对照：上海体育学院→上海体育大学（RENAMED 表，见 `pipeline/build/poi_universities.py`）；军队院校 3 所不在名单内 → 144 所。
- 坐标：学校全称与 Wikidata 中文标签/别名**精确匹配**（有 P625）优先，其次与 OSM amenity=university/college 名称精确匹配（way/relation 优先于 node）；且坐标必须落在名单所列省份，否则不采用。
- **匹配率：1816 / 2952 = 61.5%**（Wikidata 478、OSM 1338）；985 38/38，211 108/112，双一流 136/144。未定位 1136 所（多为高职专科与独立学院；其中 6 所候选坐标不在所属省份）——**未定位学校不写入 geojson**，名单见 `data/interim/poi_build_universities_unmatched.txt`，计数在文件 `meta`。
- 一校多校区时只取一个点（Wikidata 主坐标或 OSM 第一个面要素），可能不是主校区。

### `ports.geojson`（Point，62 个）
- `poi_mot_ports`：交通运输部《2025年港口货物、集装箱吞吐量》（1–12 月累计）主要港口 65 行。`throughput` 货物吞吐量（万吨）、`teu` 集装箱（万 TEU）、`foreign` 外贸货物（万吨）、`throughput_yoy`/`teu_yoy`（%）、`zone`（沿海/内河）、`y`=2025、`rank`（按货物吞吐量）、`teu_rank`。
- 同名的沿海/内河两行合并相加（上海 = 沿海 81 153 + 内河 8 032 万吨；南通 = 沿海 + 沿江），并在 `note` 注明。
- 坐标：Wikidata 中文名“<港口名>港”且有 P625 的条目（`s_coord:"poi_wikidata_ports"`，24 个）；找不到时用 DataV 中该港所在地级市的中心点（`s_coord:"poi_datav_lookup"`，`note:"坐标为港口所在城市中心近似位置"`，38 个，如大连、连云港、芜湖、九江等——这些点**不是**港区实际位置）。
- 黄骅（县级市，无 Wikidata 坐标、DataV 无地级单元）未能定位，未写入（`meta.dropped_no_coords`）。


## 官方线路信息
由 `pipeline/sources/official_routes.py`（源 `nhn_plan`、`hsr_official`）+ `pipeline/build/zz_line_official.py`（ORDER 42，在 zz_line_info 之后）写入 `motorways*.geojson`、`hsr_lines*.geojson`。**只新增 `off_*` 属性，不改动计算字段**（`len_km/from/to/via/provs/sec_km` 仍是地图几何计算值）。没有官方数据的要素不加 `off_*`（不填 0、不推算）。

### 高速公路 `nhn_plan`
- 来源：《国家公路网规划》（国家发展改革委、交通运输部，发改基础〔2022〕1033号，2022年7月）PDF 附件 1《国家高速公路网路线方案表》，https://www.ndrc.gov.cn/xxgk/zcfb/ghwb/202207/t20220712_1330358.html 。
- 解析 278 条：54 条主线（7 首都放射 + 11 北南纵 + 18 东西横 + 6 地区环线 + 12 都市圈环线）、31 并行线、163 联络线、30 城市绕城环线，与规划正文数字一致。
- 属性：`off_from/off_to`＝路线起讫点原文（如 北京／哈尔滨），`off_via`＝主要控制点（列表），`off_kind`＝路线类别，`off_group`＝所属类（首都放射线…），`off_name` 仅环线有（规划只给环线名称，如“辽中地区环线”“长沙市绕城高速”；“京哈高速”之类简称不在规划内，故不写），`off_km`＝null（规划只给全网规模约 16.2 万公里，不列逐条里程），`off_s:"nhn_plan"`。
- 按 `ref` 的 G 编号匹配（多编号取第一个；S 省道不在国家规划内）：图上 269 个 G 编号中 **240 个** 匹配（motorways 241 个要素；lod0 223/242）。未匹配 29 个：G101/G102/G103/G106/G108/G109/G2xx/G3xx/G5xx/G680 等为普通国道编号（OSM 把一级公路段标成 motorway），G0521、G1202、G3022–G3024、G4521、G4W2、G6026 为旧版规划编号或地方叫法，2022 规划中没有。
- 注意：这是**规划**路网（至 2035 年），起讫点≠已建成段的端点。

### 高铁 `hsr_official`
- 每条记录取自一个已下载网页（`data/raw/hsr_official/pages/*.html`，manifest 记录 URL+sha256），并保存原文证据句 `evidence`；`process` 重新读取网页，证据句不在页面中即报错——数字不可能脱离原文进入地图。
- 发布者：国铁集团网站（《工程简介》栏目、《年度回眸：2021年开通新线》、要闻）23 条；人民网（人民日报社）33 条；国铁集团网站转载的新华每日电讯、经济日报、工人日报、光明日报、科技日报、人民日报客户端 14 条（`off_pub` 记原媒体）。共 70 条记录。
- 覆盖：**52 个 OSM 线名**（按 len_km 前 125 个线名中的 50 个），其中 44 个有全线记录（38 个有官方全长），8 个只有分段记录（京港、沈佳、京包客专、渝厦、武西、绵泸、连镇、合杭，见 `off_segs`）。
- 属性：`off_name, off_from, off_to, off_km, off_speed`（设计时速；分段不同时为 "250/350" 这样的字符串）, `off_opened`（ISO 日期，原文只到月则 "2017-12"）, `off_url`, `off_urls`, `off_pub`, `off_note`, `off_segs:[{name,seg,km,speed,from,to,opened,url}]`, `off_s:"hsr_official"`。多页各给一部分事实时，按记录顺序取第一个非空值。
- 线名对应为人工判断（OSM 名是国铁“线路名”，如 京广高速线↔京广高铁、南昆客专线≠1997 年的南昆铁路，故未赋值）。普速/提速干线（沪昆线、京广线、京哈线、陇海线、包西线…）不赋高铁官方值。
- 官方口径不一致时取一个并在 `off_note` 说明：京哈高铁 工程简介 1240 km vs 年度回眸/科技日报 1198 km；杭温高铁 正线 276 km vs 人民网 331 km；杭台 267 vs 266.9 km。部分日期年份取自报道日期（`off_note` 注明）。少数为建设期数字（成宜、合新，`off_note`）。
- 未覆盖的主要线路（找不到可下载的官方页面，留空）：徐兰、杭深、沪蓉、大西、贵广、甬广、南广、昌福、南昆客专、沈大、胶济客专、石济、济青、海南环线、津秦、哈齐、哈牡、宁杭、宁安、京津城际 等。原因：人民网检索仅覆盖约 2021 年后的报道，国铁集团网站约 2019 年后；2008–2016 年开通线路的原始公告多已下线。
- 车站等级：国铁集团未公开发布可下载的车站等级（特等站/一等站…）名录，未提取；`hsr_stations` 的 `tier` 仍为计算值。

### 仍为计算值
`len_km/sec_km/from/to/via/via_n/provs`（全部线路）、高速公路的逐条里程、无官方记录的高铁线的全部信息、`hsr_stations.tier`。

## 空间关联
所有点要素的 `province_adcode` / `city_adcode`：优先用地理组的 `web/data/geo/cities.geojson`（与图上面一致，直辖市为整体 110000/310000/…），不存在时退回 `poi_datav_lookup`。点落在海上时吸附到 0.25° 内最近的地级单元；台湾只有省级。

## 复现
```
python -m pipeline fetch poi_caac_airports poi_ourairports poi_wikidata_airports poi_datav_lookup poi_osm_rail poi_osm_motorway poi_osm_education poi_mot_ports poi_wikidata_ports poi_moe_universities poi_wikidata_universities poi_unesco_whc poi_wikidata_scenic
python -m pipeline process <同上>
python -m pipeline build poi_airports poi_osm_lines poi_scenic poi_universities poi_ports
python -m pipeline check
```
注意：Overpass 全国 240 个瓦片请求约需 1–2 小时（缓存后秒级）；WDQS 在故障期间限速 1 次/分钟甚至要求等待 1000 s，`wd_download` 会按 Retry-After 等待。处理需要 `pdfplumber`（及其依赖 `cryptography`）、`openpyxl`、`xlrd`、`shapely`。

