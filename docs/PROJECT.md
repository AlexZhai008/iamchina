# 华夏地图 · ChinaMap（GTA 风格的中国真实数据地图）

> 灵感来源：Andrej Karpathy 的 [usaciv](https://karpathy.ai/usaciv/)（美国 × 《文明》风格）。本项目把对象换成中国，把美术风格换成 GTA 式“开放世界游戏地图”。
> 上下文压缩后继续开发时，先读：本文件 → `docs/TASKS.md` → `docs/PROGRESS.md` → `docs/DATA_CONTRACTS.md` → `docs/DATA_SOURCES.md`。

## 1. 对原项目的研究结论

原项目（`reference/usaciv/src/usaciv/`，已下载解压，仅作参考，不参与构建）：

- **静态站点**：原生 ES Module + Canvas 2D，无框架无构建；数据由 Python 标准库 pipeline 产出到 `web/data/*.json`。
- **pipeline 架构**：`source → interim → builder → web/data`。
  - `core/fetch.py`：带缓存、重试、sha256 清单(manifest.json)的下载器 → 溯源。
  - `sources/*.py`：每个数据源一个模块（`SourceInfo` + `fetch()` + `process()`）。
  - `build/*.py`：把多源数据关联到 25 km 六边形网格。
  - `catalog`：自动生成 `sources.json`（Almanac 参考文献）。`check.py`：按契约校验数据，FAIL 即退出 1。
- **渲染**：自写相机 + 六边形网格 + 离屏缓存的静态层 + 逐帧 overlay；全部美术用代码绘制。
- **交互**：搜索（`/`）、URL hash 状态、Lens（县级着色 + 可刷选直方图图例）、城市面板、顾问仪表盘、分享图。

### 可复用
| 部分 | 复用方式 |
|---|---|
| `core/fetch.py / store.py / paths.py / source.py` | 直接复制（已改 UA 和 UTF-8 读写） |
| `sources.json` 溯源结构、catalog/check 思路 | 沿用 |
| 交互设计：搜索、URL 状态、Lens + 直方图图例、详情面板、排行榜、Almanac | 沿用设计，重写实现 |

### 需重新开发
| 部分 | 原因 |
|---|---|
| 渲染引擎 | 六边形《文明》风格 → GTA 连续地图，需要从全国到街区的**连续缩放**；改用 **MapLibre GL JS (WebGL)** 矢量渲染，本地托管（`web/vendor/`）。 |
| 全部数据源 | 美国联邦数据 → 中国国家统计局、民航局、交通部、教育部、文旅部、OSM、Wikidata 等 |
| 美术 | 羊皮纸/青铜 → GTA：深色海洋、低饱和陆地、霓虹粉/橙/青色 UI、圆形 Blip 图标、GPS 导航线、圆形雷达小地图 |
| 坐标系 | Albers 投影 → Web 墨卡托 + **GCJ-02** |

## 2. 架构

```
Chinamap/
  docs/            项目文档（本文件、TASKS、PROGRESS、DATA_CONTRACTS、DATA_SOURCES）
  pipeline/        Python 数据流水线（python -m pipeline …）
    core/          fetch(缓存+溯源) store paths source coords(GCJ-02)
    sources/       每个数据源一个模块
    build/         汇总、空间关联、生成 web/data
    check.py       数据校验
  data/raw/        原始下载（含 manifest.json，git 忽略）
  data/interim/    清洗后的中间 JSON
  web/             静态站点（可直接部署）
    index.html  css/  js/  vendor/maplibre/  fonts/  data/
  reference/       原项目源码（只读参考）
```

### 前端
- MapLibre GL JS 5.x（本地 vendor），自定义 style（不依赖任何外部瓦片服务）。
- 数据源：`web/data/geo/*.geojson`（矢量）、`web/data/terrain/tiles`（自制地形栅格瓦片）、`poi/*.geojson`。
- 中文标签：MapLibre `localIdeographFontFamily` 用本地系统字体渲染汉字；拉丁字符 glyph PBF 本地托管于 `web/fonts/`。
- 图标（Blip）：代码绘制到 canvas → `map.addImage`。
- UI：原生 DOM + CSS（GTA 风格 HUD），模块：搜索、图层切换、排行榜、详情面板、雷达小地图、图例、数据来源（Almanac）。
- 状态写入 URL hash，可分享。

### 地图规范（中国地图相关规范）
- 国界、省界取自 DataV.GeoAtlas（源自高德，含台湾省、香港、澳门、南海诸岛及断续线、藏南、阿克赛钦等完整领土表达）。
- 周边国家使用 Natural Earth **中国视角（worldview=CHN）** 版本。
- 显示坐标为 GCJ-02。
- 页面注明：本图为数据可视化示意图，非标准地图，不作为权属争议依据；标准地图请见自然资源部标准地图服务 http://bzdt.ch.mnr.gov.cn/ 。

## 3. 运行

```bash
python -m pipeline serve            # http://127.0.0.1:8766
python -m pipeline all              # 下载 → 处理 → 构建 → 校验
python -m pipeline check
```
依赖：Python 3.11+，numpy、Pillow（地形瓦片）。见 `requirements.txt`。
