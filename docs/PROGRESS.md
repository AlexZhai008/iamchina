# 开发进度日志

## 2026-11-28
- 下载原项目源码至 `reference/usaciv/`，完成研究（结论见 PROJECT.md §1）。
- 确定架构：Python pipeline（沿用原项目 fetch/manifest 溯源机制）+ MapLibre GL 静态站点；显示坐标 GCJ-02。
- 写好数据契约、任务清单；pipeline CLI（list/fetch/process/build/catalog/check/serve）。
- 启动并行 Agent：A 地理与地形、B 统计数据、C 交通与 POI；主线程开发前端。
- 前端骨架完成：MapLibre 5.24.1（本地 vendor）+ Noto Sans glyph（本地）+ 中文用系统字体（localIdeographFontFamily）。
  模块：`js/main.js`（载入/索引/地图/雷达）、`js/style.js`（GTA 风格样式）、`js/ui.js`（悬停/详情/图层/着色/图例/搜索/排行/来源/URL/导航线）、`js/blips.js`（代码绘制 Blip 图标）、`js/data.js`。
- **测试方式**：桌面应用内置浏览器面板没有 WebGL，改用 `tools/shot.mjs`（puppeteer-core + 本机 Chrome + SwiftShader 软件 WebGL）截图与执行 JS：
  `node tools/shot.mjs docs/shots/x.png "v=5/31/118&s=province:440000" 1440 900 --wait 3000 --eval "js"`。软件渲染下首屏 10–30 s，雷达更慢，属正常。
- 已修复：样式表达式中 zoom 嵌套错误；`[hidden]` 被 display 覆盖；blip 图标需在 styleimagemissing 中注册；城市标签按人口分 3 级 minzoom 图层。

## 2026-11-29
- 三个数据 Agent 曾因额度限制中断，已恢复继续。
- 地理 Agent 完成：边界（无缝拓扑，370 个地级单元，level=city/county/municipality/sar/province）、周边国家（中国视角，裁剪 [40,-15,165,65]）、country-line（land/coast）、河流湖泊、海域标注、地形瓦片 z3–7（26 MB，AWS Terrain Tiles 着色 + 山体阴影）。详见 docs/data_sources/geo.md。
- 前端：境外陆地压暗（neighbors-dim 置于地形之上）；南海断续线改为 fill 渲染（源数据为细长多边形）；页脚加地形署名。
- 统计 Agent 完成：省级 34 单元全覆盖（2025/2024 数据，七普迁移 2020）；地级 237/370 有 GDP。缺口与口径见 docs/data_sources/stats.md。
- `python -m pipeline catalog` → sources.json（22 个来源）；`python -m pipeline check` 0 FAIL。
- 修复：本地服务器 request_queue_size 从 5 提到 256（并行瓦片请求被拒）；着色在高缩放级别淡出以露出地形；城市定位最大缩放 8。
- 新增 `tools/test.mjs` 端到端交互测试（搜索、IATA 搜索、悬停、点击、详情、着色、排行、图层、URL、来源、GPS、手机/平板），26/26 通过。
- 发现 HSR 数据混入地铁线路/车站（武汉 2 号线），已反馈 POI Agent 修复。
- POI Agent 完成：机场 284（民航局 2025 公报，100% 匹配）、高铁线 931 + 车站 2180、普速干线、高速公路、港口 62（交通运输部 2025）、高校 1816/2952 定位（985 38/38）、景区 291（世界遗产 61 + 5A 230，来自 Wikidata，非文旅部完整名录）。详见 docs/data_sources/poi.md。
- requirements.txt 补充 pdfplumber/cryptography/openpyxl/xlrd。catalog 22 来源，check 0 FAIL，tools/test.mjs 26/26。
- 视觉 QA：国界黑色外发光在高缩放下形成岛屿周围尖刺阴影 → z6.5 前淡出。高速公路在 z10+ 断裂（平行车道去重导致）→ 已交 POI Agent 重建。
- 高速公路重建完成（line_merge + 仅在 98% 重叠时去除一侧车道），北京/上海 z10 孤立端点 250→10、278→9；motorways.geojson 5.77 MB（4 位小数）。
- 国界外发光淡出后，浙江海岛周围尖刺阴影消失。全部数据就位：check 0 FAIL，tools/test.mjs 26/26。
- Codex 补数（gpt-6-astra medium，2026-11-29；用户决定：按 Codex 提供值采用，不做二次核对）。Codex 额度在中途用尽（16:58 重置），c1/c2/c3 未完成。
  - 新数据源模块 `pipeline/sources/codex_supplement.py`（codex_fx_gdp、codex_city_stats、codex_mct_5a）：把 data/codex/<task>/raw 中 Codex 下载的原始文件复制进 data/raw 并生成 manifest；`pipeline/build/zz_codex_merge.py`（ORDER 40）只补缺、不覆盖。
  - 澳门 GDP 3743.5 亿元、台湾省 66244.8 亿元（2025，同年年平均汇率由原币折算）。
  - 5A：文旅部名录 358 个；与 Wikidata 坐标按名称匹配上 187 个上图；43 个不在官方名录中的 Wikidata 点移除；171 个官方景区暂无坐标（列表在 scenic.geojson meta.five_a.unlocated）。
  - 地级市：Codex 只完成了辽宁 14 市，均已存在且数值一致（交叉验证），新增 0。港口/高校坐标任务（c3）未产出最终结果，未采用。
- 高职专科按用户决定移出地图：高校范围改为本科院校，1022/1412 上图。
- catalog 25 来源，check 0 FAIL，tools/test.mjs 26/26。
- 用户反馈修复（2026-11-29）：
  - 全国视图只显示机场 → 各类头部 POI 在全国尺度可见：前 12 港口、世界遗产 z2+，985 z3+，5A z4.8+，211/双一流 z5.5+，高铁站 z6+，其他本科 z7.5+。
  - Blip 放置优先级：机场 > 港口 > 世界遗产 > 985 > 高铁站 > 211 > 5A > 其他；985/世界遗产/前 12 港口/前 40 机场可与地名重叠，不被标签挤掉。
  - 境外陆地完全遮盖地形（neighbors-dim 不透明），消除地形瓦片矩形边缘（70°E / 56°N）。
  - 开发服务器加 Cache-Control: no-cache，避免浏览器运行旧版 JS（用户截图即旧缓存）。
- 图层/排行面板：点击面板以外任意处即关闭（该次点击不触发地图选择，拖动地图也会关闭）；新增 3 项测试，29/29 通过。
- 用户反馈（2026-11-29 下午）：
  - 景区与世界遗产图层默认关闭。
  - 公路/铁路可悬停（名称）与点击（详情：编号、起止、长度、途经省/地级单元、沿线车站）；z5 起响应，全国视图仍悬停省份。
    计算值来自 `pipeline/build/zz_line_info.py`（ORDER 41）：同名/同编号线路合并；高速长度按 600 m 走廊面积/宽度计算以免双向车道重复；起止用凸包求最远端点。
    省级 S 高速按省拆分（源数据把各省同编号合并成一条），跨省同编号无法确定名称时名称留空。
  - 高铁站分级（同一构建器 `_stations`）：800 m 内不同名高铁线路数（不计动车段/联络线/疏解线）。枢纽 34（≥3 条且以地级市命名）、中心 287（≥2 条或省会主站）、一般 1859。三种图标大小。
  - 用户要求“能用官方数据就用官方、尽量少计算”：界面把计算值标为“地图计算/地图推算”，有 off_* 官方字段时优先显示；已派 Agent 获取《国家公路网规划》(2022) 高速编号/起讫点及高铁官方全长/设计时速/开通日期（`zz_line_official.py`，ORDER 42）。
  - motorways.geojson 预算 6.5 MB；tools/test.mjs 31/31。
- 官方线路信息接入（Agent，`pipeline/sources/official_routes.py` + `pipeline/build/zz_line_official.py` ORDER 42）：
  - 《国家公路网规划》(发改基础〔2022〕1033号) 278 条国家高速：编号、类别、起讫点、主要控制点；图上 269 个 G 编号匹配 240 个。规划不含分线里程 → 高速“长度”仍为地图计算值（已标注）。
  - 高铁：70 条官方记录覆盖 52 个线名（国铁集团 23、人民网 33、其他官媒转载 14），含全长/设计时速/开通日期/分段数据，每条带原文句子校验。徐兰、杭深、沪蓉、京津城际等老线暂缺官方值。
  - 车站等级无官方可下载清单 → 继续使用按线路数的计算分级（已标注）。
  - 详情面板：有官方值优先显示并标“官方”，否则显示计算值并标“地图计算/推算”；国家高速展示规划控制点替代推算途经城市；高铁展示分段官方数据与原文链接。
  - catalog 27 来源；check 0 FAIL；tools/test.mjs 31/31（铁路测试改为等待地图 idle）。
- 用户反馈（线路显示）：
  - 悬停高亮改为在原线基础上提亮（同色系浅色 + 淡光晕），不再画白色亮带；选中为淡金色。
  - 多条线重叠处悬停闪烁：原因是 queryRenderedFeatures 返回顺序随鼠标变化 → 当前悬停线仍在光标下时保持不变（粘滞），悬停 key 按整条线计算。
  - 图层面板新增“全选”开关（开=全部显示，关=全部隐藏）。
  - 主次分级：高速 1 国家高速主线（规划“主线”）粗线 / 2 其他 G / 3 省级 S；高铁 1 时速≥300 粗线 / 2 其余。全选时全国只显示主要级，放大逐级出现；只开一类交通/地点（单项模式）时该类全部要素从全国视图起显示（style.js ZOOM.normal / ZOOM.solo，ui.js applyToggles）。
  - 低缩放改用完整高速数据（lod0 丢弃短路段，看起来像虚线），不再加载 motorways-lod0。
  - tools/test.mjs 34/34（新增全选、单项模式测试）。
- 按用户要求撤销“主次分级 / 单项模式”（第 4 项）：高速、高铁恢复单一级别样式与原缩放规则；保留悬停提亮、防闪烁、全选，以及低缩放使用完整高速数据（避免虚线）。tools/test.mjs 32/32。
- 悬停防“沿途闪亮”：鼠标经过的线/区域不再逐个点亮；改为停住 220 ms 后才高亮并显示提示，移开立即熄灭（ui.js mousemove）。
- 共线路段：多条高速共用一段路时 OSM 只标一个编号（如 G3615 在卢氏附近与 G59 共线），导致线路“一段亮一段不亮”。
  `zz_line_info._shared_stretches()` 在每条国家高速的断开处，于整个高速路网上求最短路径（端点允许 ≤1.2 km 跳到相邻线路以弥补缺失的互通匝道，路径 ≤ 直线 1.6 倍 + 3 km），
  输出 poi/motorways_shared.geojson（refs=";G3615;"，2589 段，1.4 MB）；悬停/选中某条高速时这些共线段一起提亮。G3615 现为连续 洛阳—卢氏。
- tools/test.mjs 帧率项改为“能渲染”（软件 WebGL 下 ~1 fps，非真实性能）。
- 公路悬停不再高亮（仅显示名称提示）；点击选中仍高亮；铁路悬停照常提亮。tools/test.mjs 32/32。
- 选中公路/铁路后点击空白处（非线路、非地点图标）= 取消选中并关闭详情，不再顺带选中所在省份。新增测试，33/33。
- 标志改为“IAMCHINA” + “OPEN WORLD”（去掉“神州”和“CHINA”），页面标题与载入画面同步。
- 发布：私有 GitHub 仓库 https://github.com/AlexZhai008/iamchina（main）。.gitignore 排除 /data、/reference、docs/shots、tools/node_modules；web/_headers 设缓存；提交作者用 GitHub no-reply 邮箱。Cloudflare Pages（连 GitHub，输出目录 web）+ 自定义域名 iamchina.mollylisa.com 由用户在后台完成。
- 线上“一直显示正在载入”：文件都在，原因是从国内访问 GitHub Pages 很慢（实测约 100–150 KB/s），而载入画面要等全部约 15 MB（gzip 后约 5 MB）数据。
  改为分阶段启动：首屏只等国界 + 轻量省界（新增 provinces-lite.geojson，zz_web_lite.py，≈2 km coverage_simplify）+ 地形配置就显示地图；
  城市、统计、地点等第二阶段在首屏出现后再下载（菜单/搜索在此期间半透明不可用，顶部提示“正在载入…”）；高速/铁路大文件最后加载；完整省界随后替换轻量版。
  模拟 450 KB/s（无压缩）：首屏 74 s → 13 s，完全可用 93 s → 40 s。tools/slow.mjs 可复测。
- HTTPS：首次证书申请卡住，删除并重新添加自定义域名后签发成功（approved），已开启强制 HTTPS；http 301 跳转到 https。
