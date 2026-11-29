# 地理与地形数据（geo）

负责模块：`pipeline/sources/{datav,natural_earth,geo_labels,terrain_aws}.py`，
`pipeline/build/{geo_admin,geo_natural,geo_terrain}.py`（ORDER 10/11/12），`pipeline/checks/geo.py`。

```bash
python -m pipeline fetch datav_geoatlas natural_earth geo_labels terrain_aws
python -m pipeline process datav_geoatlas natural_earth geo_labels terrain_aws
python -m pipeline build geo_admin geo_natural geo_terrain   # 顺序固定：geo_natural / geo_terrain 读取 geo_admin 的国界
python -m pipeline check
```
依赖：numpy、Pillow、**shapely ≥ 2.1**（coverage_simplify / polygonize）。

坐标系：输出全部为 **GCJ-02**。DataV 本身即 GCJ-02（不转换）；Natural Earth、地名标注点为 WGS-84，经
`pipeline/core/coords.py::wgs84_to_gcj02`（geo_natural 中为其向量化等价实现，已逐点校验一致）转换。

---

## 1. DataV.GeoAtlas 行政区划边界 — `datav_geoatlas`

| 项 | 内容 |
|---|---|
| 发布者 | 阿里云 DataV 数据可视化（DataV.GeoAtlas），边界数据源自高德开放平台（AutoNavi） |
| URL | `https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json`、`100000.json`、`<省adcode>.json`、`<省adcode>_full.json`（台湾 `710000_full.json` 不存在，仅用 `710000.json`） |
| 主页 | https://datav.aliyun.com/portal/school/atlas/area_selector |
| 许可 | DataV.GeoAtlas 免费公开提供，供可视化使用；数据来自高德。无明确开源许可证，**仅用于数据可视化展示**。 |
| 年份 | areas_v3（下载日期见 `data/raw/datav_geoatlas/manifest.json`；行政区划约为 2021–2023 版） |
| 用途 | `country.geojson`、`country-line.geojson`（几何）、`provinces.geojson`、`provinces-line.geojson`、`cities.geojson`、`nanhai.geojson` |

### 处理方法（`build/geo_admin.py`）
1. 地级单元取自各省 `_full.json`（共 370 个单元）。
2. **拓扑重建**：DataV 不同省份文件在省界上顶点不一致（中位偏差约 100 m，约 1 万个细小缝隙/重叠）。
   做法：所有单元边界在 1e-5° 网格上统一结点化 → polygonize 成面片 → 每个面片归属包含它的单元（重叠处取先出现者），
   不属于任何单元的缝隙面片归最近单元。结果是严格的平面覆盖（相邻单元共享完全相同的顶点）。
3. 整体 **coverage_simplify**（GEOS，拓扑保持的 Visvalingam-Whyatt 简化），容差 0.0004°（≈40 m），简化后仍是有效覆盖：
   不会出现缝隙或重叠。
4. 省 = 地级单元融合；国界 = 省融合（去除内部空洞）。因此市界、省界、国界三层完全重合。
5. `provinces-line` = 所有省界的结点化并集 减去 国界（只保留内部省界，`kind:"province"`）。
6. 南海断续线：`100000_full.json` 中的 `100000_JD` 要素 **原样复制**（坐标、精度未改动）。源数据中每一段断续线是一个细长多边形，
   因此 `nanhai.geojson` 含两个要素：
   - `kind:"nanhai_dash"`, `exact:true` — 原始 MultiPolygon（10 段，含台湾以东一段）。用 fill 图层（或 line 图层描边）绘制。
   - `kind:"nanhai_dash_line"`, `exact:false` — 由每段多边形推导出的中心线 MultiLineString，仅供需要线几何的样式使用。

### `cities.geojson` 的单元划分（`properties.level`）
| level | 含义 | 数量 |
|---|---|---|
| `city` | 地级市、地区、自治州、盟 | 333 |
| `county` | 省直辖县级行政单位（adcode 第 3–4 位为 `90`）：河南济源，湖北仙桃/潜江/天门/神农架林区，海南五指山等 15 个，新疆兵团城市 10 个 | 30 |
| `municipality` | 北京、天津、上海、重庆 **整体作为一个单元**（adcode = 省级代码 110000 等），不拆分区县 | 4 |
| `sar` | 香港、澳门 整体一个单元（810000、820000） | 2 |
| `province` | 台湾省 整体一个单元（710000；DataV 不提供其下级区划） | 1 |

直辖市/特别行政区/台湾在 `cities.geojson` 中的 adcode 与 `provinces.geojson` 相同，统计关联时可直接用省级数据。
所有单元带 `province_adcode`、`province`、`center`（DataV 给出的政府驻地点）、`centroid`（DataV 质心；DataV 未提供时用几何质心，若质心落在面外则用面内点）。

### 注意事项
- **本图为数据可视化示意图，不是标准地图**；边界来自 DataV（高德），不作为权属争议依据。标准地图请见自然资源部标准地图服务 http://bzdt.ch.mnr.gov.cn/ 。
- 中国领土按源数据完整表达：台湾省、香港、澳门、南海诸岛（含东沙、西沙、中沙、南沙群岛与断续线）、藏南地区、阿克赛钦等，**未做任何改动**。
- 拓扑重建会把 <100 m 的缝隙/重叠重新分配给相邻单元，面积影响可忽略；统计面积请使用统计数据，不要用几何面积。

---

## 2. Natural Earth 1:10m — `natural_earth`

| 项 | 内容 |
|---|---|
| 发布者 | Natural Earth（NACIS 支持） |
| URL | `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/` 下的 `ne_10m_admin_0_countries_chn.geojson`（**中国视角 POV/worldview**）、`ne_10m_rivers_lake_centerlines.geojson`、`ne_10m_lakes.geojson`（与 naciscdn.org 的 zip 版本内容相同，固定 tag 便于溯源） |
| 许可 | 公有领域（Public domain） |
| 年份 | v5.1.2 |
| 用途 | `neighbors.geojson`、`rivers.geojson`、`lakes.geojson` |

### 处理方法（`build/geo_natural.py`）
- **周边国家**：取 40–165°E、-15–65°N 窗口；排除 CHN/TWN/HKG/MAC（中国由 DataV 表示）以及单独列出的 `SCR`（黄岩岛，属中国）。
  WGS-84 → GCJ-02，简化 0.01°（约 1 km），再用 DataV 国界裁剪（之后不再简化，接壤处保留 DataV 的精确顶点）；国界附近的细缝（约 700 个）
  并入相邻国家，使周边国家与中国国界无缝相接（里海、咸海等内陆水体保持空缺）。接壤国家坐标 5 位小数，其余 4 位。属性：`name_zh, name_en, a3`。
- **国界线 `country-line.geojson`**：DataV 国界外轮廓，按是否与周边国家面相邻（2e-4° 缓冲）拆分为 `kind:"land"`（陆地边界）与 `kind:"coast"`（海岸线，含岛屿）。
- **河流**：窗口 68–142°E、0–56°N，简化 0.003°。NE 河流无中文名，中文名来自 `geo_natural.py` 中的 `RIVER_ZH` 手工对照表（标准中文地名），
  未收录的保留英文名。`rank`：1 = 长江/黄河干流（含金沙江、通天河、沱沱河），2 = NE scalerank ≤3，3 = ≤5，4 = ≤7，5 = 其余。属性：`name, name_en, rank, lake_centerline`。
- **湖泊**：NE `name_zh`（少量繁体字转简体、个别错误标签按 `LAKE_ZH_FIX` 修正），去掉面积 < 2e-4 平方度的小湖。属性：`name, name_en, kind(lake/reservoir/alkaline lake), rank`(NE scalerank)。

### 注意事项
- NE 1:10m 的周边国家边界精度约 1 km，仅作背景；与中国接壤处的线以 DataV 国界为准。
- NE 河流在中国境内覆盖有限（只有主要河流），不同于国家水系图。

---

## 3. 海域/海峡/岛屿标注 — `geo_labels`（手工）

| 项 | 内容 |
|---|---|
| 发布者 | 本项目（手工定位） |
| 位置 | `pipeline/sources/geo_labels.py` 中的 `LABELS` 表，fetch 时写入 `data/raw/geo_labels/labels.json` |
| 许可 | 项目自有；地名为公共知识（名称用法参考国家地名信息库 https://dmfw.mca.gov.cn/） |
| 用途 | `ocean_labels.geojson`：`{name, kind:"sea"|"strait"|"island", rank, s:"geo_labels"}` |

名称为标准中文地名（渤海、黄海、东海、南海、台湾海峡、琼州海峡、南海诸岛、东沙/西沙/中沙/南沙群岛、黄岩岛、钓鱼岛、赤尾屿、曾母暗沙等）。
**坐标是制图用的大致标注锚点，不是测量坐标**（WGS-84 定义，转换为 GCJ-02）。`rank` 1 = 最先显示。

---

## 4. 地形高程 — `terrain_aws`

| 项 | 内容 |
|---|---|
| 发布者 | Mapzen / Linux Foundation Tilezen “Terrain Tiles”，托管于 AWS Open Data Registry |
| URL | `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/7/{x}/{y}.png`（z7，x 88–113，y 39–63，共 650 张） |
| 主页 | https://registry.opendata.aws/terrain-tiles/ |
| 许可 | 开放数据，需署名。底层来源包括 SRTM、GMTED2010、ETOPO1（美国政府公有领域）等，详见 https://github.com/tilezen/joerd/blob/master/docs/attribution.md |
| 年份 | 数据集 2017 年前后构建（各底层数据年份不同） |
| 用途 | `web/data/terrain/tiles/{z}/{x}/{y}.png`（z3–z7）、`terrain.json`、`docs/images/terrain_preview.png` |

### 处理方法（`build/geo_terrain.py`）
- terrarium 解码：`h = R*256 + G + B/256 - 32768`（米）；拼成 z7 全幅镶嵌，低级别逐级 2×2 平均，整幅渲染后切片（无接缝）。
- **风格（GTA 暂停菜单地图风）**：低地灰绿/橄榄绿 → 中山灰橄榄 → 高原/高山灰褐；荒漠与干旱高原为暖沙色/赭色；雪线以上近白色
  （雪线随纬度变化：喜马拉雅约 5500 m，天山约 4200 m；陡坡、干旱区雪少）；北方针叶林区偏冷绿，热带偏饱和绿。
- **干旱度是启发式**：在已知荒漠/草原（塔克拉玛干、库姆塔格、吐哈、准噶尔、柴达木、河西/巴丹吉林/腾格里/阿拉善、戈壁、毛乌素、浑善达克、
  阿里/羌塘、塔尔、阿富汗/伊朗东部、卡拉库姆、哈萨克草原、黄土高原等）放置柔和椭圆，并非降水数据。
- 山体阴影：多方向（NW 为主，W/N/SW 为辅）光照，按缩放级放大垂直夸张（z7 ×2.2 … z3 ×5.8），轻度模糊以避免噪点。
- **海洋透明**（alpha=0）。海岸 alpha 由 GCJ-02 的 `country.geojson` + `neighbors.geojson` 2× 超采样栅格化得到（抗锯齿），因此与矢量图层吻合；
  湖泊不挖空（由前端矢量湖泊覆盖）。
- 栅格本身基于 WGS-84，GCJ-02 偏移（约 500 m，z7 下 <1 像素）忽略，已写入 `terrain.json` 的 `note`。
- 最大级别 z7：z8 需要约 2500 张瓦片、总量将远超 ~60 MB 预算，因此停在 z7，前端 raster source 设 `maxzoom: 7` 自动放大。
- 范围内的纯海洋瓦片写为透明小 PNG（避免 404）。
