# 航语离线三维地图

完整本地地图展示网站：输入经纬度定位、俯视与倾斜、无人机模型、升空绕圆航线预览。Cesium 引擎和模型在 vendor 内，不依赖 CDN；不含独立训练场景或真实飞机控制代码。

## 启动

先将仓库中的 `vendor-cesium.zip` 和 `vendor-m350.zip` 解压到本目录，保留 ZIP 内的 vendor/cesium、vendor/m350 目录结构。然后安装 Python 3.12，在本目录执行：

```powershell
python -m pip install -r requirements.txt
python offline_server.py "F:\离线地图数据"
```

浏览器打开 http://127.0.0.1:8103/ 。不能直接双击 HTML。安装依赖和下载数据时需要联网，完成后地图可离线运行。仓库不包含数十 GB 的地图数据。

## 下载地图数据

本系统不是读取通用 XYZ 图片包，而是读取 GeoTIFF，启动后按需生成影像和地形瓦片。不能把任意地图网站的缓存直接放进来。

### 湖南影像

`imagery-manifest.json` 是当前湖南数据的公开下载地址清单，包含云量和范围，不含密钥。运行：

```powershell
python download_data.py "F:\离线地图数据"
```

脚本下载清单中的 Sentinel-2 真彩色 GeoTIFF 与湖南附近 49 个高程块。已存在且非空的文件会跳过；下载中断留下 .part，重试会重新下载该文件。空间至少预留 30 GB。已有文件未经校验时请移走后重新下载。

### 其他地区影像

在 [Copernicus Browser](https://browser.dataspace.copernicus.eu/) 选择范围、Sentinel-2 L2A、日期和云量；也可通过 [Earth Search STAC](https://earth-search.aws.element84.com/v1) 查询 Sentinel-2 集合，取产品的 `visual` 真彩色 COG 地址。具体集合与资产以服务返回为准。

将三个波段的 RGB GeoTIFF 保存为 `湖南-Sentinel2/<id>.tif`，编辑该目录 manifest.json：每项包含 `id`（与文件名一致，不含 .tif）、`url`、`cloud`。当前服务的目录名沿用湖南，即使换区也需匹配或修改服务中的目录路径。选择跨日期、跨轨道的影像补足空洞；低云量不等于完整覆盖。单波段、普通 JPG 和 Sentinel SAFE 文件需先转换为 RGB GeoTIFF。

### 其他地区高程

[Copernicus DEM 官方开放数据说明](https://registry.opendata.aws/copernicus-dem/) 提供 GLO-30 和 GLO-90，按 1°×1° 分块。使用公开 GLO-30 桶：

```powershell
aws s3 ls s3://copernicus-dem-30m/ --no-sign-request
```

选择目标位置对应的块，用 `aws s3 cp s3://copernicus-dem-30m/<块目录>/<块文件>.tif <本地目录> --no-sign-request` 下载。也可参考 download_data.py 里的公开 HTTPS 地址。遵守各数据源许可和署名要求，勿批量抓取不允许离线使用的商业地图。

## 数据目录与预处理

```text
离线地图数据/
  湖南-Sentinel2/manifest.json
  湖南-Sentinel2/<id>.tif
  湖南-Copernicus-GLO30/*.tif
  processed/imagery-overview.tif
  processed/terrain-overview.tif
```

下载后执行 `python prepare_offline.py "F:\离线地图数据"` 生成低级别总览图，然后启动。首次预处理需要时间；已有完整总览图会跳过。

换到其他省份时，还需修改 prepare_offline.py 的 bounds、前端 offline.js 中覆盖范围及 offline.html 中经纬度输入范围。仅下载其他地区数据不会自动扩大当前湖南地图范围。

## 显示限制

这是卫星影像叠加高程的三维地形，不是照片级三维建筑。缺少影像处使用低清全球底图。当前湖南原始数据约23.58 GiB；另制演示包用约100米影像与原始30米地形，体积约2.90 GB，该数据包不在仓库中。

服务仅绑定 127.0.0.1；不要直接暴露到公网。第三方引擎许可见 vendor/cesium/LICENSE.md，地图数据许可见其来源。
