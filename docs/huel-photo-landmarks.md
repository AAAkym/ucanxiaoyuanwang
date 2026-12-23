# 河财郑东校区实拍建模与核验

![南门至图书馆](huel-photo-landmarks/axis.png)

## 运行

在项目根目录使用 Node.js 22 或更新版本和 pnpm。桌面端打开 `http://127.0.0.1:3000/`，手机布局打开 `http://127.0.0.1:3000/m/`，选择「河财郑东」。运行时的模型、地图、字体、材质和 Draco 解码器都在仓库内。首次安装依赖需要包缓存或网络。

```sh
pnpm install --frozen-lockfile
pnpm build
HOST=127.0.0.1 pnpm serve
```

## 单体与空间依据

|实拍索引|主体|building_id|独立脚本|三角面|GLB 字节|AO 字节|
|---|---|---|---|---:|---:|---:|
|p02|文韬楼|huel-bldg-574058098|huel_wentao.py|19,691|654,384|175,382|
|p01|文锦楼|huel-bldg-574058100|huel_wenjin.py|18,268|617,876|172,574|
|p12|建树楼|huel-bldg-east-s|huel_jianshu.py|17,957|600,648|166,610|
|p00|行政办公楼|huel-bldg-574058097|huel_office.py|18,184|539,116|123,196|
|p17|第二食堂|huel-bldg-574058125|huel_canteen2.py|17,642|547,460|113,336|
|p19|第三食堂|huel-bldg-574058136|huel_canteen3.py|20,738|689,084|129,182|

空间边界使用校区文件的 ENU 米制外环与内院。解码后，六栋底板最低点均为 0 m，底板边界与数据轮廓的最大偏差为 0.074 mm。楼高、进深、遮挡处和背立面仍是根据照片与楼型估计的尺寸，不能据此认定实物测绘精度。

- p02 文韬楼和 p01 文锦楼的主门都在北侧道路旁。卫星图上，两处前场分别在西北、东北凹角，均对应各自轮廓下标 2（从 0 开始）。明德广场侧下标 22 保留窗墙和玻璃连廊。面对教一，博物馆和竖排楼名在左，坡道在右。面对教二，坡道在左，竖排楼名和「第二教学楼」在右。
- 两栋 GLB 根节点的 `entranceENU` 依次记录门框中点东、北坐标（米）和朝外的东、北单位向量。按实拍与轮廓拟合，教一门朝北偏西约 38°，教二门朝北偏东约 38°。地图「正面」取反向视线，方位角分别约 142°、218°。浏览器测试用解码后的玻璃门底边复核坐标、正背视角和画面留白。
- p12 在数据里有两个候选。校图标注位于带内院的南翼，平面配准后与两个质心分别相差 9.16 m 和 51.63 m。只将南翼作为建树楼建模，保留源数据的待核标记。
- p00 索引指向行政楼，画面无清晰楼名，具体归属待核。第三食堂顶字按所给字形「河南财经政法大学第三餐厅」制作，与实拍长题字存在差异。
- 河财底座保留 62 个建筑节点，运行时连同六个独立模型共 68 栋。已登记的旧地标仍通过引擎替换。空间数据中 42 栋宿舍全部合并在底座中，宿舍合计 137,473 个三角面。白色湖心亭、弘毅山六角亭和静态叠水共用现有环境材质。
- 河农龙子湖在原有三个独立地标的基础上新增了 11 个实拍单体。参见[河农龙子湖实拍建模与核验](henau-photo-landmarks.md)。

## 可重复核验

以下命令在已构建的工作区执行。浏览器脚本需要本机 RTX 4060、可用的 Chromium 和 WebGL 2，可用 `CHROMIUM_EXEC` 指定浏览器路径。它启动临时状态的本地 API，逐栋检查节点唯一性、解码顶点和贴图，切换 Wi-Fi 和有线，展开二楼再收回。环绕按实际渲染帧计数，两种视口分别测整校和近楼，单段 36.5 秒。H5 视口使用触控模拟与 DPR 3，性能反映桌面显卡。结果写入 `tools/blender-pipeline/.qa/t1/webgl.json`。

```sh
flock /tmp/blender_gpu.lock node tools/verify/photo_landmarks.mjs
```

重建需要授权的本地照片与校牌字形、地理配准资料、Fandol Kai、ImageMagick、Blender 5.3.1 以及流水线 Python 3.13 虚拟环境中的 Shapely、NumPy 和 OpenCV。原始照片和叠图留在本机。单体脚本在独立进程执行。先用 `-- --proof` 输出叠图及正、背、左、右、俯视图，检查构图后去掉该参数生成正式资产。下面以文韬楼为例。

```sh
set -e
pipe=tools/blender-pipeline
blender=/home/wang/.local/opt/blender-5.3.1-linux-x64/blender
"$pipe/.venv/bin/python" "$pipe/t1_landmarks/photo_audit.py"
flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$pipe/t1_landmarks/huel_wentao.py" -- --proof
flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$pipe/t1_landmarks/huel_wentao.py"
flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$pipe/t1_landmarks/check_footprints.py"
BLENDER_OUT_DIR="$PWD/public/assets/models" flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$pipe/build_huel_zhengdong.py"
```

每栋用 Cycles OptiX 40 spp 烘焙，线性 AO 经 OIDN RT 降噪后嵌入 1024² WebP，使用 UV1。加载时整栋按材质槽合批，共享一张运行时 AO 图集，剖切时按原始 UV1 取该楼的独立 AO。底座通过地标清单和节点的 `campusAO` 标志排除六栋。校牌使用独立的轮廓挤出和透明度裁切。

## 本次浏览器结果

Chromium WebGL 2，NVIDIA GeForce RTX 4060 Laptop GPU。下表按整校环绕期间的帧计数和峰值统计。两个视口均检测到 68 栋建筑，六栋新增单体各一个根节点，未发现页面错误或外部请求。展开二楼时桌面端最多 51 次绘制，H5 最多 39 次。

|视口|整校环绕 FPS|文韬楼环绕 FPS|整校峰值绘制次数|整校峰值三角面|静止 3 秒新增帧|
|---|---:|---:|---:|---:|---:|
|1440 × 900|60.00|60.01|51|650,475|0|
|390 × 844，DPR 3 模拟|60.00|60.01|45|298,110|0|

[完整计数与逐楼剖切检查](huel-photo-landmarks/webgl.json) · [Draco 回读与基底轮廓](huel-photo-landmarks/footprints.json)
