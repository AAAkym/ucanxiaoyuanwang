# 郑州离线底图

## 接入

部署时将仓库的 `public/map/` 原样挂载到站点 `/map/`。PMTiles 需支持 HTTP 单区间请求，响应须为 206，带 Content-Range，禁用该文件的 HTTP 压缩与内容改写。应用自行打包 MapLibre GL JS、CSS 和 pmtiles。已验证版本见本目录的 package-lock.json。

```js
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { Protocol } from 'pmtiles';

const protocol = new Protocol();
maplibregl.addProtocol('pmtiles', protocol.tile); // 每个应用注册一次
const { loadDaylightStyle } = await import(/* @vite-ignore */ '/map/offline.js');
const map = new maplibregl.Map({
  container: 'map',
  style: await loadDaylightStyle(),
  localIdeographFontFamily: false
});
```

MapLibre 5 在调用 transformRequest 之前要求 sprite 为绝对 URL。加载器将根路径补全为当前页面的同源地址。样式中的 `pmtiles:///map/zhengzhou.pmtiles` 由 Protocol 解析为同源路径。保留可见的 OSM 署名，许可与来源见 `public/map/NOTICE.txt`。

灰蓝图钉使用 OSM 高校 POI，位置仅供识别，不能推断联通服务状态。建筑层 ID 为 `urban-blocks`，缺失高度时按 16 米示意，后续可按校区多边形过滤。上游 4.15.2 没有独立 transit，构建脚本从 roads 和 pois 复制真实轨道及站点几何，原图层保留。报告中的要素数包含分级、跨瓦片重复，不能当作独立建筑或站点数。

## 复核与更新

在仓库根目录运行。完整构建需要联网下载数据、依赖及构建工具。已安装依赖后，直接执行验收脚本全程使用本机文件和回环地址。

```sh
# 当前包，已准备好工具与依赖
node tools/map-pipeline/verify_offline_map.mjs

# 新环境仅安装工具和 npm 依赖并验收当前包
tools/map-pipeline/build_offline_map.sh --verify-only

# 最新可用日构建，或指定仍可下载的历史版本
tools/map-pipeline/build_offline_map.sh
BUILD_KEY=20261222.pmtiles tools/map-pipeline/build_offline_map.sh
```

Linux x86_64，Node 22+、npm、bash、curl、tar、sha256sum、uv 和 Chromium。默认使用 Playwright 缓存的 chromium-1259，可用环境变量 CHROMIUM 指定可执行文件。完整构建会创建临时 Python 3.12 环境，使用 Arch 的 noto-fonts、noto-fonts-cjk、adobe-source-han-sans-cn-fonts 及所需文字的 Noto 字体，具体路径见 glyphs.py。go-pmtiles 1.31.2 下载在本目录 bin/，不需要部署。

字形来自全部瓦片的 name、name:zh、郑州高校候选底册、常用校园建筑词、GB2312 汉字及拉丁和标点区段。两套 PBF 各自独立，样式中每次只引用一个字体栈。添加新的罕见地名时需重建字形。CampusHan-Regular.woff2 是可选网页字体子集，验收关闭本机汉字回退。截图仅证明报告记录的两个镜头，不能替代未来新增图层的验收。

验收启动临时回环 HTTP 服务，拦截并拒绝其他来源，记录浏览器请求和 Range 响应。脚本同时检查归档、全部字形分段、两套图集、城市与三校标签、湖名和建筑渲染。成功报告及截图在 public/map/verification/。
