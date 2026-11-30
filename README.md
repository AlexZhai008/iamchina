# 神州 · 开放世界数据地图（ChinaMap）

把**真实的中国**画成一张开放世界游戏风格的地图：风格化地形、霓虹国界、圆形 Blip 图标、雷达小地图、GPS 导航线——而地图上的每一个数字都来自可追溯的公开数据（国家统计局、民航局、交通运输部、教育部、文化和旅游部、OpenStreetMap、Natural Earth 等）。

灵感来自 Andrej Karpathy 的 [usaciv](https://karpathy.ai/usaciv/)（美国 ×《文明》）。本项目沿用了它的“数据流水线 + 溯源清单 + 静态站点”思路，但渲染、数据与美术全部重做：对象换成中国，风格换成开放世界动作游戏的地图界面。本项目与任何游戏发行商无关，所有图标与美术均为代码原创绘制。

## 快速开始

```bash
python -m pipeline serve        # 打开 http://127.0.0.1:8766
```

`web/` 是完整的静态站点，可直接上传到任意静态托管。需要支持 WebGL 的现代浏览器（电脑、平板、手机均可）。

## 功能

- **连续缩放**：全国 → 省 → 地级市 → 局部，矢量渲染（MapLibre GL，WebGL）。
- **地图**：风格化地形瓦片（高程着色 + 山体阴影）、河流湖泊、省界/市界、国界与南海断续线、周边国家（中国视角边界）。
- **交通**：高速公路、高铁线路与车站、机场（按旅客吞吐量分级显示）、港口。
- **地点**：985/211/双一流及普通高校、5A 级景区、世界遗产。
- **数据着色**：省级 / 地级市两级，人口、面积、密度、GDP、人均 GDP、三次产业、出生率、死亡率、自然增长率、城镇化、人口流入流出（七普）等；图例为直方图，注明年份、来源与口径。
- **搜索**（`/`）、**排行榜**（`R`）、**图层**（`L`）、**数据来源**（`D`）、详情面板、GPS 导航线（两点直线距离）、URL 分享当前视图。
- 适配电脑、平板与手机（底部抽屉式面板）。

## 数据流水线

```bash
pip install -r requirements.txt
python -m pipeline list            # 数据源与构建器
python -m pipeline all             # 下载（缓存）→ 清洗 → 构建 web/data → 生成来源目录 → 校验
python -m pipeline check           # 校验 web/data（任何 FAIL 退出码为 1）
```

流程：`source → interim → builder → web/data`。每次下载都记录在 `data/raw/<source>/manifest.json`（URL、SHA-256、大小、时间），`catalog` 据此生成 `web/data/sources.json`，即应用中的“数据来源”页。

## 文档

- [docs/PROJECT.md](docs/PROJECT.md) — 架构与对原项目的研究结论
- [docs/DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md) — 数据格式契约
- [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) — 数据来源清单
- [docs/TASKS.md](docs/TASKS.md) / [docs/PROGRESS.md](docs/PROGRESS.md) — 任务与进度

## 地图说明

本图为数据可视化示意图，**非标准地图**，不作为国界与行政区划权属依据。标准地图请见自然资源部[标准地图服务](http://bzdt.ch.mnr.gov.cn/)。显示坐标为 GCJ-02。

## 许可

代码 MIT。数据各依其来源许可（见应用内“数据来源”）；OpenStreetMap 数据 © OpenStreetMap 贡献者，ODbL。

## 部署

线上地址：https://iamchina.mollylisa.com （GitHub Pages，Let's Encrypt 证书，已强制 HTTPS）

- 托管：GitHub Pages。`.github/workflows/pages.yml` 在每次推送到 `main` 时把 `web/` 发布出去。
- 域名：Cloudflare DNS 中 `iamchina` 一条 CNAME 指向 `alexzhai008.github.io`；`web/CNAME` 与仓库 Pages 设置里的自定义域名一致。
- `data/`（原始下载，约 1 GB）不入库，可用 `python -m pipeline all` 重新生成。
