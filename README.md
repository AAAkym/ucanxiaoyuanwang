![郑州联通黑客松项目 · 校园网一站式看台。两座三维校区，160 个模型对象，1440 条模拟覆盖记录](docs/showcase/cover.png)

<p align="center">
  <a href="#一栋宿舍的三个月"><b>看操作回放</b></a>　·　
  <a href="#本地启动"><b>本地启动</b></a>　·　
  <a href="#问看台"><b>问看台</b></a>　·　
  <a href="#数据从哪来"><b>查数据来源</b></a>　·　
  <a href="#开发与验证"><b>开发与验证</b></a>　·　
  <a href="https://github.com/AAAkym/ucanxiaoyuanwang/raw/refs/heads/main/校园网一站式看台-开发文档-v1.1-公开版.zip"><b>离线文档包 ↓</b></a>
</p>

## 一栋宿舍的三个月

**10 月还标红的宿舍，12 月已经变绿。能签验收单了吗？**

在河南农业大学龙子湖校区选中「海棠园_东脊」，展开六层楼体，拨动时间轴。楼栋保持选中，Wi-Fi 状态和校区 AP 台账跟着月份切换。最后点一次 **关闭模拟**，这栋楼会回到「待核」。签验收单之前，还得拿到对应月份、楼栋和网络类型的现场记录。

[![真实界面操作回放。从龙子湖校区进入海棠园，展开楼层，回放三个月的模拟 Wi-Fi 状态并打开校区台账](docs/showcase/tour.webp)](docs/showcase/tour.webp)

<sub>本机录屏节选 · 2026 年 10 至 12 月模拟场景 · [静态月表](docs/showcase/compare.png) · [查看同一栋楼的演示数据](data/registry/henau-scenario.json)</sub>

| 在看台上查什么 | 10 月 | 11 月 | 12 月 |
| :--- | ---: | ---: | ---: |
| 海棠园东脊的 Wi-Fi | 未覆盖 | 部分覆盖 | 全覆盖 |
| 龙子湖 Wi-Fi 全覆盖对象 | 73 / 92 | 77 / 92 | 83 / 92 |
| 全校区 AP 规划数 | 1,860 | 1,860 | 1,860 |
| 全校区 AP 实装数 | 1,728 | 1,784 | 1,824 |
| 实装减规划 | **−132** | **−76** | **−36** |

三个月里，模拟 AP 实装量增加了 **96 个**，Wi-Fi 全覆盖的模型对象增加了 **10 个**。新增的 AP 装在了哪里？校区总数回答不了这个问题。网格员可以点开仍标红的楼，带着楼名、月份和网络类型去核查。主管可以回到月表，逐项核对设备差额。

## 本地启动

已用 Node.js 24 和 pnpm 10 验证。已有源码的读者可在仓库根目录从第三行开始。

```sh
git clone https://github.com/AAAkym/ucanxiaoyuanwang.git
cd ucanxiaoyuanwang
pnpm install --frozen-lockfile
pnpm build
pnpm serve
```

| 本机入口 | 打开后试一试 |
| :--- | :--- |
| [郑州全市地图](http://127.0.0.1:3000/?site=city) | 搜索学校、校区或地址，选取河农龙子湖、河财郑东进入三维校园。 |
| [复现海棠园的 10 月](http://127.0.0.1:3000/?site=site-henau-longzihu&ask=1&layer=wifi&month=2026-10&building=henau-dorm-haitang-e) | 点「展开楼层」，再切到 11 月和 12 月。选「单楼隔离」可移开周围遮挡。 |
| [河农 12 月设备台账](http://127.0.0.1:3000/?site=site-henau-longzihu&ask=1&layer=wifi&month=2026-12&show=ledger) | 核对 8 类设备的规划、实装、差额，以及固话、有线宽带和宽带用户数。 |
| [高校档案与参考台账](http://127.0.0.1:3000/registry.html?school=4141010466) | 展开宿舍组团和楼栋明细，点月份回到对应的三维台账。 |
| [手机布局](http://127.0.0.1:3000/m/) | 点「河农龙子湖 → 校区台账」，在窄屏下切月份、查设备、关闭模拟。 |

首次安装需要网络或本机依赖缓存。构建后，地图、模型、字体、解码器和规则问答都可在本机运行。使用支持 WebGL 2 的浏览器。Windows 后续可双击 [启动校园网.cmd](启动校园网.cmd)，默认进入河财郑东。服务默认监听 `127.0.0.1:3000`，手机布局链接供同一台电脑预览。

## 两座可以走近看的校园

<table>
  <tr>
    <td width="50%"><a href="docs/showcase/lib.png"><img src="docs/showcase/lib.png" width="100%" alt="龙子湖图书馆穹顶、立面和湖岸，右侧楼卡关联网络指南"></a></td>
    <td width="50%"><a href="docs/showcase/huel-floors.png"><img src="docs/showcase/huel-floors.png" width="100%" alt="郑东校区图书馆展开十二层，右侧可逐层点选"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>河农龙子湖 · 92 个对象</b><br>转到图书馆正面，看穹顶、入口和湖岸。楼卡给出网络指南和历史工程公告，点原文即可核实来源。<br><a href="docs/henau-photo-landmarks.md">查看建模依据</a> · <a href="http://127.0.0.1:3000/?site=site-henau-longzihu&amp;building=henau-bldg-574091420">定位图书馆</a></td>
    <td valign="top"><b>河财郑东 · 68 个对象</b><br>展开图书馆的十二层楼体，选一层观察结构，再收起楼体切换网络图层。楼层用于空间示意，覆盖状态只标到模型对象。<br><a href="docs/huel-photo-landmarks.md">查看建模依据</a> · <a href="http://127.0.0.1:3000/?site=site-huel-zhengdong&amp;building=huel-bldg-574058103">定位图书馆</a></td>
  </tr>
</table>

同一处位置可以分别查看 **有线、Wi-Fi、5G**。一个宿舍组团可能拆成几段楼翼和门厅。地图上可以分别选中它们，档案中的整组面积和房间数只计一次。

## 问看台

在顶部打开 **问看台**，试着连问两句。切到「本地模式」即可离线复现。

> 河农龙子湖哪些宿舍 Wi-Fi 没覆盖？<br>
> 和上月比呢？

在 12 月模拟场景里，25 个宿舍模型对象中，21 个全覆盖、3 个部分覆盖、1 个未覆盖。点回答里的 **桃李园_西脊** 可以直接定位。选 **只看原始数据** 则能核对验收资料是否齐全。

<table>
  <tr>
    <td width="77%"><a href="docs/showcase/ask.png"><img src="docs/showcase/ask.png" width="100%" alt="桌面问看台按宿舍、Wi-Fi、12 月筛选未覆盖对象，并给出地图定位入口"></a></td>
    <td width="23%"><a href="docs/showcase/mobile-ledger.png"><img src="docs/showcase/mobile-ledger.png" width="100%" alt="手机布局的月度设备与月份切换"></a></td>
  </tr>
  <tr>
    <td><b>桌面端</b> · 从回答跳回地图，查看逐楼名单和公开依据。</td>
    <td><b>手机端</b> · 对照月表。</td>
  </tr>
</table>

还可以问「河农 11 月 AP 规划和实装各有多少？」或「带我演示这个大屏」。本地规则处理常用问法，数量和名单由程序计算。可选的 DeepSeek 模式需要自备密钥和网络，调用可能计费。详见 [问看台使用指南](docs/问看台使用.md)。

## 数据从哪来

| 数据 | 可以据此判断什么 | 核对入口 |
| :--- | :--- | :--- |
| 学校与校址 | 76 所普通高校候选和 4 条成人高校线索，共 126 条地址记录。学校、校址、联通服务范围分别核对。 | [普通高校底册](docs/reference/郑州高校候选底册.csv) · [成人高校线索](docs/reference/郑州成人高校待核.csv) |
| 校方公告 | 河农升级项目的约 116 栋楼、约 2.3 万个信息点覆盖龙子湖和文化路两个校区。校方未在公告中拆分各校区的实装量。 | [项目范围](https://www.henau.edu.cn/info/1141/47079.htm) · [中标公告](https://www.henau.edu.cn/info/1141/47309.htm) |
| 宿舍与楼宇 | 2023 年公寓项目将 9 个园名列为 7 个组团，合计 2,901 间。楼翼映射保留整组口径。 | [公寓原表](https://www.henau.edu.cn/info/1141/35127.htm) · [河农公开资料](data/registry/henau-public.json) · [河财公开资料](data/registry/huel-public.json) |
| 模拟月表 | 两校区合计 160 个模型对象 × 3 种网络 × 3 个月，共 1,440 条模拟状态。宽带用户数按账户存量展示。 | [河农演示数据](data/registry/henau-scenario.json) · [河财演示数据](data/registry/huel-scenario.json) |

**模拟开关只影响查看。** 正式接口缺少验收时保留「待核」，空白数值保留为空。模拟值不写入正式月表、验收记录或月报。仓库不包含内部源表、本机资料库、登录凭据和模型密钥。

## 开发与验证

| 模块 | 设计要点 |
| :--- | :--- |
| [三维引擎](packages/engine/src) | MapLibre GL JS 读取本地 PMTiles 底图，Three.js 加载 GLB 楼体。建筑编号连接空间模型和楼卡。 |
| [桌面大屏](packages/desktop-shell/src) · [移动页面](packages/mobile-shell/src) | 共用[模拟展示规则](packages/huel.ts)，按校区、月份、网络类型切换，保留已有正式记录。 |
| [问看台](packages/assistant) | 解析校区、月份和问题类型，支持追问、筛选和跳转。写入建议需经用户核对。 |
| [数据服务](packages/api/src) | Fastify 提供页面和接口。档案使用 SQLite，演示状态单独保存。核对台账时按字段区分缺数、零值和冲突。 |

保持服务运行，在仓库根目录另开一个终端。

```sh
pnpm verify:live
node tools/verify/henau.mjs
node tools/verify/huel.mjs
node tools/verify/assistant.mjs
```

- **前后端同步**　第一条命令比较实际返回的页面、脚本和样式，逐校核对公开资料，再对照两校各月的楼栋和设备数据。
- **回归验证**　后三条命令分别检查河农模拟隔离、河财模拟隔离、问答与地图跳转。河农测试使用独立临时库。
- **更新后重启**　仓库已包含[学校档案快照](data/registry/schools.json)，启动时无需重新采集。拉取新版本后，在原服务终端按 Ctrl+C，再执行 `pnpm build` 和 `pnpm serve`。刷新页面，在另一终端运行 `pnpm verify:live`。服务启动时会载入资料，单独刷新页面不会重载后端快照。

<details>
<summary><b>项目文档与验收用例</b>　展开查看需求、工程设计与 T01–T52</summary>

[主开发文档](校园网一站式看台-项目开发文档.md) 和 [离线阅读包](https://github.com/AAAkym/ucanxiaoyuanwang/raw/refs/heads/main/校园网一站式看台-开发文档-v1.1-公开版.zip) 描述项目设计与验收目标。解压后打开 HTML 即可离线查阅。以下用例用于规划和验收，实际可复现的功能与测试命令见上文。

| 主题 | 文档 |
| :--- | :--- |
| 需求与取舍 | [需求依据与冲突](docs/01-需求依据与冲突.md) · [访谈决策](docs/02-访谈决策记录.md) |
| 台账与空间 | [字段与导入规则](docs/03-台账字段与导入规则.md) · [校址核验与建模](docs/04-校址核验与三维建模.md) |
| 工程与交互 | [技术设计与接口](docs/05-技术设计与接口.md) · [精细三维](docs/07-精细三维与空间交互.md) |
| 业务与复盘 | [查漏与经营跟进](docs/08-查漏复盘与经营跟进.md) · [AI 查数与月报](docs/09-AI查数与月报.md) |
| 验收计划 | [基础用例 T01–T27](docs/06-开发计划与验收.md) · [联合用例 T28–T52](docs/10-联合验收与交付清单.md) |

</details>

<sub>封面按龙子湖校区模型轮廓绘制，建筑高度作示意处理。空间数据含 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>，其他底图与影像来源见地图署名和各校区建模说明。</sub>
