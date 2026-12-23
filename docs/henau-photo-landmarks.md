# 河农龙子湖实拍建模与核验

本次按空间台账的独立建筑编号制作 11 个单体。繁塔楼分为 5 区，第二实验楼分为南、中、北三翼。加上原来的 3 个地标，龙子湖现有 14 个独立模型。底座保留 81 个建筑节点，其中 3 个旧占位在加载时替换。浏览器实测共 92 栋，每个新增编号仅有一个根节点。未经单体照片核实的宿舍、家属区、食堂等沿用通用模型，细节待核。

## 资产与精度

各模型按 [ENU 原始轮廓](../data/spatial/campuses/henau-longzihu.json) 建模，使用公共材质和 Draco 压缩。Cycles OptiX 40 采样与 OIDN RT 降噪生成 UV1 上的 1024 × 1024 WebP 环境光遮蔽图。每个编号的独立入口脚本复用同一个导出器。

|单体|模型|入口|三角面|GLB 字节|AO 字节|底板偏差 mm|相机拟合 px|
|---|---|---|---:|---:|---:|---:|---:|
|繁塔楼A区|[henau-bldg-545129412](../public/assets/models/landmarks/henau-bldg-545129412.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_fanta_a.py)|16,844|523,844|124,534|0.068|6.36|
|繁塔楼B区|[henau-bldg-545129413](../public/assets/models/landmarks/henau-bldg-545129413.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_fanta_b.py)|11,652|379,924|105,470|0.067|12.24|
|繁塔楼C区|[henau-bldg-545129414](../public/assets/models/landmarks/henau-bldg-545129414.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_fanta_c.py)|13,268|417,364|98,450|0.060|12.24|
|繁塔楼D区|[henau-bldg-1079770663](../public/assets/models/landmarks/henau-bldg-1079770663.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_fanta_d.py)|11,820|371,948|92,880|0.074|12.24|
|繁塔楼E区|[henau-bldg-1079770664](../public/assets/models/landmarks/henau-bldg-1079770664.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_fanta_e.py)|16,876|523,644|123,896|0.094|5.29|
|第一实验楼|[henau-bldg-574091419](../public/assets/models/landmarks/henau-bldg-574091419.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_lab1.py)|24,816|740,988|155,566|0.090|15.09|
|第二实验楼(南)|[henau-bldg-1079679067](../public/assets/models/landmarks/henau-bldg-1079679067.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_lab2_s.py)|22,250|660,340|152,978|0.102|15.75|
|第二实验楼(中)|[henau-bldg-1079679065](../public/assets/models/landmarks/henau-bldg-1079679065.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_lab2_m.py)|15,304|483,280|132,194|0.101|15.75|
|第二实验楼(北)|[henau-bldg-1079679066](../public/assets/models/landmarks/henau-bldg-1079679066.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_lab2_n.py)|22,402|662,992|151,256|0.103|15.75|
|行政综合楼|[henau-bldg-574091418](../public/assets/models/landmarks/henau-bldg-574091418.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_admin.py)|20,622|620,952|130,786|0.082|12.77|
|运动馆|[henau-bldg-574091417](../public/assets/models/landmarks/henau-bldg-574091417.glb)|[脚本](../tools/blender-pipeline/t1_landmarks/henau_gym.py)|16,088|486,588|111,596|0.052|11.04|

[解码后轮廓检查](henau-photo-landmarks/footprints.json)从接地面提取最大连续结构底板，与 ENU 数据的边界计算双向 Hausdorff 距离。各底板最低点均为 0 m，外挑的台阶、柱廊、勒脚等另计。相机拟合列为各参考画面控制点的重投影均方根误差，同一画面中的分区共用一个相机。上述数值仅反映数据对齐与相机配准。现有照片不足以核定实物尺寸、立面进深或遮挡处。门窗、柱距及楼高按可见部分估算，无法辨认的牌匾留空。

## 实拍依据与校正

[映射与相机控制点](../tools/blender-pipeline/t1_landmarks/henau_audit.py)按编号、楼名和 ENU 质心检查对应关系。繁塔楼 A、E 区分别使用河南农业大学的[南立面](https://mek.henau.edu.cn/index.php?c=show&id=81)和[北立面](https://mek.henau.edu.cn/index.php?c=show&id=80)。运动馆使用[校方校园风光](https://www.henau.edu.cn/gaikuang/zjxy/xyfg.htm)中的田径场照片，同组湖畔照用于核实繁塔楼中段。

其余画面来自 Windmemories 2022 年 5 月 21 日的龙子湖航拍，采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。[繁塔楼 B 至 D 区](https://commons.wikimedia.org/wiki/File:20220521_Longzihu_Campus_of_Henan_Agricultural_University_01.jpg)、[行政综合楼](https://commons.wikimedia.org/wiki/File:20220521_Longzihu_Campus_of_Henan_Agricultural_University_02.jpg)、[第二实验楼三翼](https://commons.wikimedia.org/wiki/File:20220521_Longzihu_Campus_of_Henan_Agricultural_University_03.jpg)和[第一实验楼](https://commons.wikimedia.org/wiki/File:20220521_Longzihu_Campus_of_Henan_Agricultural_University_04.jpg)各有一张参考。第二实验楼使用 960 × 640 版本，远侧开间分辨率有限。参考图经裁切、等比缩放或与渲染图叠加，仅保留在本地核验目录。

### 首轮叠图后的调整

- **繁塔楼A区**　南面门廊向西校正，按入口两侧的不同开间重排竖窗，坡顶每边改为五扇老虎窗。
- **繁塔楼B区**　调整向南的楼梯间角亭、压低西侧窗列密度，抬高跨院拱廊檐口。
- **繁塔楼C区**　将山花入口改为方形鼓座下的大拱，增高主穹顶鼓座，东部改为低矮灰色穹顶。
- **繁塔楼D区**　校正北侧角亭与西墙分带，重排避开交叉屋脊的天窗并抬高拱廊。
- **繁塔楼E区**　向北面右侧调整门廊，重新分配两侧窗列与各五扇老虎窗，降低端部方亭。
- **第一实验楼**　四角塔向内收退，南北门廊加宽加深，降低并重排天窗，校正穹顶和塔尖。
- **第二实验楼(南)**　调整西端山花和穿院拱门的拱幅、起拱点，缩短与中翼相接的檐口。
- **第二实验楼(中)**　院内窗列改成 2＋9＋2 分组，增加中央采光格和坡面天窗。
- **第二实验楼(北)**　调整东端山花及穿院拱门进深，修正跨界檐口和老虎窗排列。
- **行政综合楼**　重新定位庭院底板，调整门廊两侧方亭高度差，补横廊老虎窗。
- **运动馆**　抬高屋脊并向北移，南侧附翼改为上四下五的开间，调整门厅和双塔窗距。

## 浏览器实测

[河农原始记录](henau-photo-landmarks/webgl.json)来自 RTX 4060 Laptop 和 Chromium WebGL 2。每个视口的整校、繁塔楼 C 区近景各环绕 36.5 秒，按引擎实际渲染帧计数。桌面与 H5 分次完成。H5 为同一块显卡上的触控模拟，DPR 3，手机硬件帧率待测。表中绘制次数和三角面取整校环绕峰值。

|校区与视口|整校 FPS|近景 FPS|绘制次数|三角面|静止新增帧|报错|外网请求|
|---|---:|---:|---:|---:|---:|---:|---:|
|河农桌面 1440 × 900|60.00|60.02|40|725,020|0|0|0|
|河农 H5 模拟 390 × 844|60.00|60.02|35|303,622|0|0|0|
|河财桌面回归|60.02|60.10|51|650,105|0|0|0|
|河财 H5 模拟回归|60.02|60.12|43|298,110|0|0|0|

河农静止观测 3 秒。[河财回归](henau-photo-landmarks/huel-regression.json)采用 2.5 秒短采样，静止观测 0.5 秒，近景为文韬楼。河财底座重建结果与原文件逐字节相同，原有 14 个独立地标的 SHA-256 全部未变。两校均检查逐栋二楼剖切和收回、描边恢复、UV1、Wi-Fi 和有线叠色及恢复原色。

## 重现

已有本地原图放在 `private/campus-sources/henau-longzihu/realphotos/`。照片文件名、裁切参数与相机控制点见映射脚本。使用项目虚拟环境、ImageMagick、Blender 5.3.1、Chromium 和可用的 RTX 4060。建模时先检查各自的首轮叠图，再修改对应设计脚本并运行正式烘焙。下列命令针对当前已修正的脚本，重跑预览会刷新本机的首轮对照文件。

```sh
set -e
pipe=tools/blender-pipeline
py="$pipe/.venv/bin/python"
src="$pipe/t1_landmarks"
blender=/home/wang/.local/opt/blender-5.3.1-linux-x64/blender
"$py" "$src/henau_audit.py"
for key in fanta_a fanta_b fanta_c fanta_d fanta_e lab1 lab2_s lab2_m lab2_n admin gym
do
  flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$src/henau_$key.py" -- --proof
  flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$src/henau_$key.py"
done
flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$src/check_footprints.py" -- --henau
BLENDER_OUT_DIR="$PWD/public/assets/models" flock /tmp/blender_gpu.lock "$blender" -b --factory-startup --python-exit-code 1 --python "$pipe/build_henau_longzihu.py"
pnpm build
flock /tmp/blender_gpu.lock node tools/verify/photo_landmarks.mjs --henau
flock /tmp/blender_gpu.lock node tools/verify/photo_landmarks.mjs --regression --smoke
"$py" "$src/henau_report.py"
```

打开本地 `tools/blender-pipeline/.qa/t1/henau/index.html`，切换建筑、WebGL 近景、50% 实拍叠图、原始参考、匹配视角、五向预览、首轮叠图和 AO。页面直接读取相邻目录中的文件。无需外部服务器。
