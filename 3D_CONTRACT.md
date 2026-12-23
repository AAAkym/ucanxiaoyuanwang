# 郑州联通 · 校园网一站式看台 — 三维数字孪生与双端空间交互技术契约 (`3D_CONTRACT.md`)

> 版本：`v1.0.0 (Stage 0 封板基线)` · 日期：`2026-12-23`
> 适用范围：Stage 1–4 全部工程子模块（原生 `Campus3DEngine`、Blender 5.3.1 资产生产线、PC 桌面看台壳、独立手机 H5 现场壳、本地局域网同源服务及独立只读 Critic 审片）。
> 关联红线文档：[04-校址核验与三维建模](docs/04-校址核验与三维建模.md)、[05-技术设计与接口](docs/05-技术设计与接口.md)、[07-精细三维与空间交互](docs/07-精细三维与空间交互.md)、[10-联合验收与交付清单](docs/10-联合验收与交付清单.md)。

---

## 1. 铁律一：唯一空间真值与高精度坐标系契约

### 1.1 空间真值红线
1. **唯一空间真值**：所有真实校址锚点、校界、道路水系、建筑基底轮廓与空间相对位置，**必须且只能来源于真实 WGS84（`EPSG:4326`）地理与遥感测绘数据**：
   - OpenStreetMap Overpass API 原始矢量（ODbL 1.0，本地审计快照存 `private/georef-cache/`）；
   - Esri World Imagery Z18 高清正射影像（`~0.49 m/px`，`EPSG:3857` 精确逆变换至 WGS84）；
   - 郑州全市离线矢量底图 `public/map/zhengzhou.pmtiles`（Protomaps 4.15.2 / OSM `20261222.pmtiles`，`z0–z15`）。
2. **严禁误用参考源**：
   - `private/3d-bootstrap/north-star-renders/01~05_*.png` 与 `blender-prototype/` **仅用于视觉画风、光影材质、着色特效、相机景别与 UI 质感对齐**，严禁作为建筑位置或水系路网布局依据；
   - 开源仓库中的校园平面导览图与像素推算表（如河财 `plan_ground_clean.jpg` / `buildings_v21.json`、河大 `campus.pdf` / `extracted_places.json`）**仅用于语义关联真实楼名、文化名、用途、层数与实拍照片**，严禁直接作为 WGS84 坐标源。
   - 任何 GCJ-02 / BD-09 来源必须先做严格数学纠偏至 WGS84，并经真实 Esri Z18 卫星底图 **50% 透明叠图**核验通过后方可入库。
3. **影像侧视视差处理规范**：
   - 高分辨率卫星影像在不同航带存在倾角差异（如 Stage 0 实测：河农龙子湖片区 `<5°` 近正射，河财郑东片区约 `27°` 侧视导致高楼屋顶向北北东偏移 `ΔN ≈ 0.50·H`）。
   - **地面建筑基底统一以真实墙脚线（OSM WGS84 接地轮廓）为唯一基准**，保证与离线 `PMTiles` 路网零错位；仅在卫星新增而 OSM 缺失的建筑上标注 `geometry_source: "esri_z18_verified"` 并在建模阶段复核墙脚。

### 1.2 坐标系与 WebGL Float64 零抖动矩阵契约
为彻底消除 MapLibre Web Mercator 归一化坐标（`[0, 1]`，米级步长 `~2.5e-8`）在 GPU `Float32` 下的顶点抖动与 Z-fighting，所有校址强制采用**双精度原点锚定 + 局部米制右手系**：

| 环节 | 坐标轴定义 | 单位 | 换算基准 |
|---|---|---|---|
| 空间真值存储 (`spatial_blueprint.json` / `campuses/*.json`) | WGS84 `[lon, lat]` + 局部 ENU `[x_east, y_north]` | 度 / 米 | 原点处 WGS84 椭球曲率半径（`a=6378137.0, e²=0.00669437999014`）：`M(lat0)` 纬向（约 `110936.9 m/°`，禁用 `110540`）、`N(lat0)·cos(lat0)` 经向（约 `91510.3 m/°`） |
| Blender 5.3.1 建模与导出 | 右手 ENU（`+X` 东、`+Y` 北、`+Z` 上），`north_bearing_deg = 0.0` | 米 | GLB 导出启用标准 glTF `+Y Up` 自动轴转换 |
| glTF 2.0 / Three.js 运行时场景 | 右手 Y-Up（`+X` 东、`+Y` 上、`+Z` 南 = `-Y_enu`） | 米 | 所有网格顶点保持在 `[-900m, +900m]` 局部原点附近 |
| MapLibre `CustomLayerInterface` 合成 | **Float64 矩阵先乘后转 Float32** | Mercator | `M_final = Float64(maplibreMatrix) × Translate(mercatorOrigin) × Scale(s, -s, s) × RotateX(+π/2)`，其中 `s = MercatorCoordinate.fromLngLat(origin, 0).meterInMercatorCoordinateUnits()` |

- **深度缓冲与 Z-Fighting 规则**：Three.js 渲染至 MapLibre 共享 WebGL 上下文时，必须调用 `renderer.resetState()`；地面铺装/道路/水域相对地形抬高分层偏移（地形 `0.00m`、水域 `-0.08m`、路面 `+0.04m`、建筑基座 `-0.30m` 向下埋脚防悬空），并仅隐藏当前激活高精度 Three.js 校界内的 MapLibre OSM `fill-extrusion` 建筑（通过校界包围盒/特征过滤，严禁整图关闭城市背景楼群）。

---

## 2. 铁律二：断公网零外网请求运行时契约

1. **已锁定的离线底图包 (`public/map/`)**：
   - 矢量瓦片：`public/map/zhengzhou.pmtiles`（`21,135,795 B`、`16,067` 瓦片、`z0–z15`、范围 `[112.70, 34.25, 114.25, 35.00]`、10 图层，Protomaps `20261222.pmtiles` / OSM ODbL 1.0）。
   - 样式与同源解析：`public/map/style.daylight.json` + `public/map/offline.js`（`loadDaylightStyle()` 解决 MapLibre 5 在 `transformRequest` 之前用 `new URL(style.sprite)` 解析相对路径的限制）。
   - 本地字形：`public/map/glyphs/{fontstack}/{start}-{end}.pbf`（`Noto Sans Regular` / `Medium` 各 `118` 段 `10,640` 枚 SDF 字形，关闭本机汉字回退亦可全中文渲染）+ 本地 WOFF2。
   - 本地精灵图：`public/map/sprites/campus-sprite.{json,png}` 及 `@2x`（12 枚高分图标：联通红标、待核灰标、覆盖五态符号、独立橙色建议图标及设施图标）。
2. **本地服务硬要求**：
   - 本地局域网同源 HTTP 服务必须完整支持 **`Accept-Ranges: bytes` 与 `HTTP 206 Partial Content`**（服务 `.pmtiles` 字节分片请求）。
   - 所有 JS/CSS/WASM 解码器（`maplibre-gl`、`three`、`pmtiles`、`draco_decoder.wasm`、`basis_transcoder.wasm`）、HDRI 环境贴图（`jiangnan_sky_day_2k.hdr`）、PBR 纹理、GLB 模型必须全部由本机同源目录提供。
   - **硬门禁**：无头 Chromium 断公网冷启动测试，非 `127.0.0.1 / localhost / 局域网本机IP` 请求数必须为 **`0`**，HTTP `>= 400` 响应数为 **`0`**，Console Error 为 **`0`**。

---

## 3. 视觉北极星与 PBR 材质着色契约

对标 `private/3d-bootstrap/north-star-renders/01~05_*.png`，确立**日间清透写实数字孪生**美术规范：

### 3.1 光照与色调（统一一致，禁止发灰发脏）
- **天空与 IBL**：复用本地离线 `/mnt/work/AI/AI-Workspace/yonglianjingqu/assets/textures_pbr/jiangnan_sky_day_2k.hdr`（打包至 `public/assets/textures/`）经 `PMREMGenerator` 生成日间漫反射与镜面反射环境贴图；天空背景使用清新晴空蓝白渐变。
- **主方向光**：模拟郑州晴朗上午 `10:00–10:30`（方位角南偏东 `~145°`，高度角 `~48°`，暖白光 `#FFF8EC`，强度 `2.4`），辅以冷天光 `HemisphereLight`（天 `#DCEEFF` / 地 `#B8B4A8`）。所有楼群、地标、树木阴影方向严格统一。
- **色调映射**：`ACESFilmicToneMapping`（`toneMappingExposure = 1.08`），`SRGBColorSpace`。

### 3.2 材质与「绝对禁止烘死阴影」规则
- **严格 ORM 通道分离**：
  - `map` (BaseColor)：仅存**纯净、无方向阴影、无暗角烘焙**的建筑材质底色（暖石灰石、米白花岗岩、陶土红砖、浅暖灰饰面），确保业务层浅色语义叠色后清透明亮、绝不发黑发脏。
  - `aoMap` (UV2 或独立 `orm.r`)：环境光遮蔽独立挂载，在着色器叠加业务语义色时**先叠色后乘 AO 与真实光照**。
  - `roughnessMap` / `metalnessMap`：玻璃窗低粗糙度（`0.08–0.15`）带清透天空反射，砖石墙面高粗糙度（`0.78–0.92`），金属窗框/栏杆适度金属度（`0.65–0.85`）。
- **可复用离线 PBR 纹理映射**（源自 `yonglianjingqu/assets/textures_pbr/`，打包到 `public/assets/textures/`）：
  - 红砖/宿舍主墙：`brick_relief_{albedo,normal,orm}.webp`、`indoor_kiln_brick_{albedo,normal,orm}.webp`
  - 暖石灰石/地标立面：`granite_relief_{albedo,normal,orm}.webp`、`plaza_granite_{albedo,normal,orm}.webp`、`white_plaster_{albedo,normal,orm}.webp`
  - 道路与广场：`town_asphalt_{albedo,normal,orm}.webp`、`bluestone_paving_{albedo,normal,orm}.webp`
  - 绿化草坪与水波：`jiangnan_lawn_{albedo,normal,orm}.webp`、`water_ripple_normal.webp`、`jiangnan_wavelet_normal.webp`
  - 透光碎叶树冠：`foliage_camphor_{albedo,normal}.webp`、`foliage_willow_{albedo,normal}.webp`、`foliage_redwood_{albedo,normal}.webp` + `private/3d-bootstrap/blender-prototype/leaf_*.png`（**严禁使用实心球/胶囊/低多边形块冒充树木**）。

### 3.3 建筑近景几何底线（G02 硬标）
- **禁止项**：禁止平面贴纸窗、纯色挤出塑料块、四面复制同一贴图、浮楼、穿模。
- **宿舍与常规教学楼（T2 精细量产）**：必须具备真实几何进深——凹窗（进深 `≥0.25m`）+ 实体窗框/窗台、按实有/标准样式配置外挑阳台与镂空护栏、首层入口门厅与雨棚/台阶、屋顶女儿墙 + 电梯机房/楼梯间/太阳能板；重复构件优先走 Blender 实例化或 Three.js `InstancedMesh`。
- **核心校园地标（T1 单栋精雕，1 栋 1 干净子 Agent）**：独立几何与材质（穹顶/玻璃幕墙/柱廊/校门牌坊/曲面屋盖），交付前附官网实拍图 50% 叠图目检。
- **证据不足披露**：模型仅按已知层数估高时在楼卡与图例显式标注「按层估高」；无实拍证据的背面/立面细节采用规范中性建筑材质并标「细节待核」，不编造门窗编号或室内格局。

---

## 4. Blender 资产管线、稳定 `building_id` 绑定与内存释放契约

### 4.1 算力锁与资产格式
- **GPU 串行互斥锁**：本机 RTX 4060 Laptop 8GB 上所有 Blender 5.3.1 渲染/烘焙/导出命令**必须**包裹 `flock /tmp/blender_gpu.lock` 执行，严禁多进程争抢显存导致 OOM。
- **运行时导出标准**：glTF 2.0 Binary (`.glb`)，启用 Meshopt/Draco 几何压缩 + WebP/KTX2 纹理（漫反射 `1024px` 封顶、法线/ORM `512–1024px`）。

### 4.2 稳定 `building_id` 节点绑定协议（G04 / G08 铁律）
**严禁使用 Mesh 渲染顺序或数组下标作为业务键。** 所有建筑节点必须同时满足：
1. GLB 场景图节点名严格为 `BLDG__<building_id>`（例如 `BLDG__henau-dorm-taoli-n`、`BLDG__huel-bldg-574058103`、`BLDG__d10`）；
2. glTF `node.extras` 写入 `{"buildingId": "<building_id>", "siteId": "<site_id>", "category": "<category>", "isHeroLandmark": <bool>}`；
3. **G07 六层抽屉剖切示范楼（`d10`）专用层级**：
   - `BLDG__d10/FLOOR__d10-F1` … `BLDG__d10/FLOOR__d10-F6`（每层含楼板、隔断示意、阳台外墙，`height = 3.3m`）
   - `BLDG__d10/FLOOR__d10-ROOF`（屋顶设备层）
   - 默认闭合态 `Δy = 0`；展开态沿 `+Y` 平滑抽屉式分离（每层间隔 `4.2m`），支持单层聚焦高亮与一键合拢，并强制保留合规提示：「仅有整栋口径，严禁自动推算单层信号」。
4. 拾取隔离：树木、路灯、道路、地面、水体与装饰节点挂载 `userData.pickable = false`，光线投射（Raycaster）仅命中有 `buildingId` 的建筑包体或外墙/屋面子网格，确保屋面、外墙、空间标签与左侧名单 100% 指向同一 `building_id`；重叠密集处返回候选列表供点选。

### 4.3 性能预算与显存 `dispose()` 协议（T36 硬门禁）
- **单校区资产预算**：精细 GLB 总包 `≤ 18 MB`（推荐 `6–12 MB`），单校 Draw Calls PC 档 `≤ 220` / 手机档 `≤ 110`，单校三角面数 PC `≤ 450k` / 手机 `≤ 200k`。
- **帧率与加载预算**：PC 冷启动 `< 5s`、切校可交互 `< 3s`、30s 绕楼中位帧率 PC `≥ 30 FPS`（目标 `60 FPS`）、手机真机 `≥ 24 FPS`（目标 `30+ FPS`）。
- **零泄漏 `dispose()` 契约**：切离校址时引擎必须遍历卸载旧校区 `THREE.Group`，逐一释放全部 `BufferGeometry.dispose()`、全部 `Material` 贴图槽（`map/normalMap/roughnessMap/metalnessMap/aoMap/emissiveMap`）及 `Material.dispose()`，同时销毁关联 `InstancedMesh` 与离线缓存外的临时 RenderTarget；连续切校 10 次后 JS Heap 与 `renderer.info.memory.geometries / textures` 回归稳态基线。

---

## 5. 高度解耦的 `Campus3DEngine` 与双端壳架构契约

### 5.1 零框架引擎接口 (`packages/engine`)
`packages/engine` 仅依赖 `maplibre-gl`、`three`、`pmtiles`（零 React/Vue 耦合），随时可嵌入任意第三方主站：

```ts
export type DeviceTier = 'desktop-high' | 'desktop-medium' | 'mobile-medium' | 'mobile-low';
export type SemanticLayerMode = 'original' | 'wifi' | 'wired' | 'cellular_5g';
export type CoverageState = 'full' | 'partial' | 'uncovered' | 'unknown' | 'out_of_scope';

export interface Campus3DEngineOptions {
  container: HTMLElement;
  blueprintUrl: string;             // '/data/spatial/spatial_blueprint.json'
  styleUrl: string;                 // '/map/style.daylight.json'
  initialMode?: 'city' | 'isolated_sandbox';
  deviceTier?: DeviceTier | 'auto';
  reducedMotion?: boolean;
}

export interface Campus3DEngine {
  // 视图与空间导航（G01 / G03）
  flyToCity(): Promise<void>;
  enterSite(siteId: string, campusId: string, month: string): Promise<void>;
  enterIsolatedDemo(zoneCampusId?: string, month?: string): Promise<void>;
  switchColocatedCampus(campusId: string, month: string): Promise<void>; // 零模型重载切换业务档案
  focusBuilding(buildingId: string, opts?: { angle?: 'front'|'back'|'left'|'right'|'top'|'auto'; orbit?: boolean }): Promise<void>;
  resetView(): void;
  setTopDownView(): void;
  setNorthUp(): void;

  // 语义图层、遮挡与剖切（G04 / G05 / G06 / G07）
  setSemanticLayer(mode: SemanticLayerMode): void;
  applyBuildingStates(states: Record<string, {
    coverage: CoverageState;
    hasSuggestion?: boolean;
    suggestionCount?: number;
    label?: string;
  }>): void;
  setLegendFilter(allowedStates: CoverageState[] | null): void;
  setOcclusionMode(mode: 'none' | 'xray_occluders' | 'isolate_selected'): void;
  setFloorSlice(buildingId: string, state: { exploded: boolean; activeFloorId?: string | null }): void;
  setTimelineMonth(month: string): void;

  // 事件总线与生命周期
  on(event: 'buildingHover' | 'buildingSelect' | 'candidatePick' | 'siteReady' | 'cameraChange' | 'metrics', cb: Function): () => void;
  getDiagnostics(): { fps: number; drawCalls: number; triangles: number; geometries: number; textures: number; activeSiteId: string | null };
  resize(): void;
  dispose(): void;
}
```

### 5.2 五大王炸空间交互特效规格
1. **一镜俯冲（City → Corridor → Campus → Building）**：MapLibre `flyTo` 曲线平滑过渡至校区，阈值 `zoom ≥ 14.5` 时平滑淡入高精度 Three.js 场景并同步隐藏校内 OSM 简易体块；`prefers-reduced-motion` 开启时直接切换无眩晕。
2. **X-Ray 遮挡透视 + 猩红描边 + 360° 地面轨道环（对标北极星图 4）**：
   - 自动检测相机到选中楼包围盒视线上的前排遮挡楼（射线相交 + 深度排序），一键切换「淡化挡楼」时：前排挡楼切换为**半透明磨砂玻璃材质（opacity `0.18–0.24`）+ 细白建筑棱线框（`EdgesGeometry` `#FFFFFF`）**，且关闭其拾取防误触；
   - 目标宿舍保持 100% 写实原貌，叠加清晰**联通红轮廓描边（`#E60012`）**与楼底贴地**渐变呼吸 360° 轨道光环**，自动切入绕楼中心 360° 轨道模式（受包围盒最小半径约束，防穿地/穿墙）。
3. **语义浅层叠色 + 双重编码符号 + 独立现场建议角标（对标北极星图 3 & G05）**：
   - 默认原貌模式无叠色；切至有线 / Wi-Fi 时，基于纯净 BaseColor 按 `mix(baseColor, semanticTint, 0.36)` 施加清透浅层叠色（保留 `aoMap` 立体明暗与真实窗框反光），并同步挂接顶面图形+文字双重编码徽章：
     - `full` 全覆盖：`#10B981` + `✓`
     - `partial` 部分覆盖：`#F59E0B` + `◐`
     - `uncovered` 未覆盖：`#EF4444` + `×`
     - `unknown` 待核：`#3B82F6` + `?`
     - `out_of_scope` 不在服务范围：`#9CA3AF` + `—`
   - 手机 5G 信号独立图层展示，不覆盖有线/Wi-Fi 结论。
   - **现场待验收建议**仅显示独立的暖橙色气泡浮标（`#F97316`「待验收建议」），**绝对禁止改变建筑本身的正式覆盖底色**。
4. **共址零重载切换（G01 #4 / T28）**：同一 `site_id` 下切换不同 `campus_id` 时，保留 Three.js 几何与纹理实例零卸载，仅原子替换应服务楼栋集合、覆盖着色、建议角标与账号写权限状态。
5. **按月时光轴回放 & G07 抽屉剖切（对标北极星图 5 & G06/G07）**：
   - 时光轴支持逐月播放/暂停/拖动，保持相机与目标楼不变，无数据月明确显示「当期待核」（严禁跨月插值），回放态全局锁只读；
   - 河财郑东、河农龙子湖模型支持「展开楼层」。按楼栋外壳和模型层数生成结构示意，缺层数时标注估算，单层校门分门体与门顶。楼层高亮只用于定位，整栋验收数据不推算到楼层。
   - 授权图纸仍使用 `g07_slice_authorized` 区分。结构示意不改变授权状态。隔离沙盘数据保留用于回归，桌面和 H5 的导航、校区搜索及待核查列表只显示真实校区。

### 5.3 同源双端壳分离架构与操作映射（G03）
- **同一本机局域网源服务**（如 `http://<LAN-IP>:3000`）：
  - `/` -> **PC 桌面看台壳 (`packages/desktop-shell`)**：顶栏搜索与月份选择、轻透明左上 KPI 概览卡、底部原貌/有线/Wi-Fi/5G 切换胶囊与遮挡工具条、右侧可折叠楼卡（**严格按 v1.1 展示月度 8 类设备规划/实装与差额、正式验收依据日期、现场建议审核与共址切换，严禁抄北极星图 3 右侧虚构的“实时在线率/接入终端数”**）、按月时光轴。
  - `/m/` -> **独立手机 H5 现场壳 (`packages/mobile-shell`)**：100% 全屏 3D 画布 + 极简顶栏搜索 + 底部三段式可收起详情抽屉（禁止拖动抽屉带动镜头）+ 常驻「复位 / 返回 / 俯视 / 名单选楼」浮动按钮 + 认领与提交现场核验建议闭环（绝不塞入桌面复杂批量导入表）。
- **操作映射**：
  - PC：地图左拖平移、右拖旋转俯仰、滚轮指针缩放；单楼模式左拖 360° 绕楼、右拖平移；`Esc` 先退隔离再退单楼；支持正北/正俯视/四向视角按钮及列表 `Tab/Enter`。
  - 手机 H5：单指拖动（单楼模式提示单指绕楼）、双指缩放旋转、双指同向上下改俯仰；轻触选楼（拖动结束不误触）。

---

## 6. 合规红线与 v1.1 业务数据映射

1. **三键严格隔离**：`school_id`（学校主体）≠ `site_id`（物理三维校址）≠ `campus_id`（学校×校址业务档案）；楼栋使用稳定 `building_id`。
2. **8 类月度设备标准键**（与 `docs/03` 严格一致，配对展示 `planned` / `installed` / `diff = installed - planned`）：
   - `ap`（AP 维护数量）、`onu`（ONU 维护数量）、`switch`（交换机维护数量）、`ac`（AC 维护数量）、`gateway`（出口网关）、`bras`（BRAS）、`firewall`（防火墙）、`server`（服务器）；另单列无规划列的 `landline_count`（固话）与 `wired_count`（有线宽带）以及 `broadband_accounts`（宽带用户数，非实时在线人数）。
3. **正式验收与现场建议双轨隔离（D26）**：员工手机/PC 提交现场建议只写 `coverage_suggestion`（触发独立橙色角标），绝不修改正式覆盖色；仅管理员正式验收发布事务可更新 `coverage` 与正式汇总计数（如东苑 `6/10 -> 7/10`、合计 `20/24 -> 21/24`）。
4. **隔离演示库防污染**：`site-demo-isolated`（东苑 10 / 北辰 8 / 西湖 6）`wgs84_origin = null`，强制带「隔离测试库 · 虚构业务沙盘」标识，绝不混入郑州市真实校址地图坐标与正式统计分母。

---

## 7. 工程目录规划与 5 阶段硬门禁

```text
ucanxiaoyuanwang/
├── 3D_CONTRACT.md                   # 本文档（唯一 3D 技术与视觉契约）
├── docs/                            # v1.1 产品、合规、台账与联合验收规范
├── data/spatial/
│   ├── spatial_blueprint.json       # Stage 0 统一空间总蓝图（已落盘）
│   ├── campuses/                    # 河农 / 河财 / 河大 / 隔离演示沙盘规范化数据
│   └── verification/                # Stage 0 50% 透明卫星叠图与定量审计报告
├── public/
│   ├── map/                         # 郑州离线 PMTiles + 本地字形/精灵图/日景样式（已验证零外网）
│   └── assets/                      # Stage 1/2 离线 GLB / PBR 纹理 / HDRI / WASM 解码器
├── packages/
│   ├── engine/                      # 零框架原生 TS Campus3DEngine（MapLibre + Three.js）
│   ├── api/                         # 本机局域网同源服务（HTTP 206 Range + SQLite + v1.1 API）
│   ├── desktop-shell/               # PC 桌面看台极简 UI 壳
│   └── mobile-shell/                # 独立手机 H5 现场极简 UI 壳
└── tools/
    ├── map-pipeline/                # Stage 0 离线底图提取与零外网 Playwright 验证
    ├── georef/                      # Stage 0 真实 OSM/Esri Z18 地理校准与叠图脚本
    └── blender-pipeline/            # Stage 1/2 Blender 5.3.1 批量与地标精雕生产线
```

### 5 阶段硬门禁签收表
| 阶段 | 核心交付 | 硬过关指标 |
|---|---|---|
| **Stage 0（当前）** | 郑州离线 `PMTiles` + 本地字形/精灵图、`spatial_blueprint.json`、`3D_CONTRACT.md`、河财纠偏与双校 50% 卫星叠图 | 离线底图 Chromium `0` 外网请求 / `0` 404；河农 & 河财 50% 卫星叠图目检过关；`building_id` 全域唯一 |
| **Stage 1（垂直黄金样板）** | 河农龙子湖 + 隔离演示沙盘跑穿 `MapLibre + Three.js` 实机渲染 + PC/H5 同源双壳 | 真实 Playwright 桌面/H5 截图；实测包体/DrawCall/FPS 数据达标；选楼/切层/切端打通 |
| **Stage 2（多 Agent 并发车间）** | 常规精细宿舍/楼群量产、T1 地标单栋精修（附实拍 50% 叠图）、G07 6 层抽屉剖切、全套 5 大交互特效 + 河财郑东（余力扩河大龙子湖） | 逐栋四向近景无穿模/贴纸窗；X-Ray/叠色/建议角标/共址/时光轴/剖切全通 |
| **Stage 3（异构只读 Critic 终审）** | 独立只读跨模型 Critic Playwright 桌面 6 机位 + 390px 手机 H5 2 机位对照 5 张北极星 + G01–G08 逐项挑刺打回 | P0/P1 缺陷清零；同一模块连改 2 轮不达标则推倒换架构重写 |
| **Stage 4（断公网与真机封板）** | 断公网冷启动验证 + 连续切校 10 次 `dispose()` 显存压测 + 实体手机局域网验证 + T28–T52 验收清单 | 外网请求 `0`；连续切校 10 次内存无泄漏；实体手机触控流畅 ≥24 FPS |
