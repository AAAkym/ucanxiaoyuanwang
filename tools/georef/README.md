# 三校地理数据核验

在仓库根目录执行。依赖 Python 3.12、uv 及思源黑体 CN Bold 或 Noto Sans CJK Bold。原始资料保留在本机的 `private/campus-sources` 下。生成阶段可以离线重复运行。

```sh
set -e
uv venv private/georef-cache/.venv
PY=private/georef-cache/.venv/bin/python
uv pip install --python "$PY" -r tools/georef/requirements.txt
export PYTHONDONTWRITEBYTECODE=1
"$PY" tools/georef/fetch.py
"$PY" tools/georef/build.py
"$PY" tools/georef/render.py
"$PY" tools/georef/verify.py
```

## 数据与复核

- `fetch.py` 使用 Overpass 的完整几何和 Esri 原生 Z18 瓦片，缓存已存在时复用。JSON 旁的 QL 文件和拼图旁的 JSON 分别记录查询及瓦片范围。拼图和原始 OSM 的 SHA-256 在审计报告内。刷新上游资料前先保存旧缓存，重做屋顶描绘、关联及目视核验。
- `geometry.py` 处理 WGS84 和局部米制坐标。数组顺序为经度、纬度或东、北。采用原点处的 WGS84 椭球曲率半径进行局部一阶展开。闭环包含重复端点，内院另存于 `holes_wgs84` 和 `holes_enu`。河大取校界包围盒中心附近的整齐锚点 113.8144° E、34.8185° N。
- `traces.py` 记录手工读取的可见屋顶与水岸像素，原点在整幅拼图左上角。像素回投使用精确 Web Mercator 逆变换。遮挡、屋顶视差以及 OSM 轮廓简化都会带来差异。影像核验不等同于地面测绘。
- `build.py` 仅将真实地理数据写入建筑轮廓。农大 `osm_parent_footprints` 保存已拆分的原始院落，不要与 `buildings` 同时绘制。财大校界外或跨界门体在 `gates` 中单列。路网按校界裁切，另对两处穿楼路段裁切，原始记录见审计的 `road_clip`。农大南北门下保留通行道路。
- 财大使用十个名称控制点拟合仿射模型。按最近三栋、IoU 和名称顺序审核，怡苑三栋独立检查。原始偏移统计使用 web 文件自带的经纬度。v21 对比图按原点和局部米数回投。不得用此模型生成新建筑。候选和冲突见 `review_required`、`metadata_confidence` 和审计 `joins`。照片链接相对于财大原始资料目录，原始说明保留归属疑问。统计中的 matched 表示带源记录的轮廓数，含候选，允许一条记录对应多栋。
- `render.py` 使用 128/255 填充，图例位于影像外。财大对比图的实线轮廓与原始示意投影同图显示。审计里的屋顶抽查采用可见屋顶包围盒中心与 OSM 包围盒中心之差，和控制点的配准残差分开报告。
- `verify.py` 独立读取输出与原始快照，检查坐标往返、源轮廓、拓扑、校界、照片路径与 PNG。真实数据来自 © OpenStreetMap contributors（ODbL）与 Esri World Imagery。卫星叠图用于内部核验。
