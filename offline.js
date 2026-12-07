'use strict';
const C = Cesium;
const status = document.querySelector('#status');
const lat = document.querySelector('#lat');
const lon = document.querySelector('#lon');
const terrain = new C.CustomHeightmapTerrainProvider({
  width: 33,
  height: 33,
  callback: async (x, y, level) => {
    const response = await fetch('/terrain/' + level + '/' + x + '/' + y);
    if (!response.ok) throw new Error('高程瓦片读取失败');
    return new Float32Array(await response.arrayBuffer());
  }
});

terrain.getTileDataAvailable = (x, y, level) => level <= 14;
const imagery = new C.UrlTemplateImageryProvider({
  url: '/imagery/{z}/{x}/{y}', maximumLevel: 16,
  rectangle: C.Rectangle.fromDegrees(108, 24, 115, 31)
});
let firstImageReady = false;
const requestImage = imagery.requestImage.bind(imagery);
imagery.requestImage = (...args) => {
  const result = requestImage(...args);
  if (!result) return result;
  return Promise.resolve(result).then(image => {
    if (args[2] >= 10) firstImageReady = true;
    return image;
  });
};
const viewer = new C.Viewer('map', {
  baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl('/vendor/cesium/Assets/Textures/NaturalEarthII/')),
  terrainProvider: terrain,
  creditContainer: document.querySelector('#credits'),
  baseLayerPicker: false, geocoder: false, timeline: false, animation: false,
  homeButton: false, sceneModePicker: false, navigationHelpButton: false,
  fullscreenButton: false, infoBox: false, selectionIndicator: false,
  requestRenderMode: false, skyBox: false
});
const hunanLayer = viewer.imageryLayers.addImageryProvider(imagery);
const hunanExtent = C.Rectangle.fromDegrees(108, 24, 115, 31);
function updateMapCoverage() {
  const visible = viewer.camera.computeViewRectangle(viewer.scene.globe.ellipsoid);
  hunanLayer.show = !!visible &&
    visible.west >= hunanExtent.west && visible.east <= hunanExtent.east &&
    visible.south >= hunanExtent.south && visible.north <= hunanExtent.north;
  viewer.scene.requestRender();
}
viewer.camera.moveEnd.addEventListener(updateMapCoverage);
viewer.scene.renderError.addEventListener((scene, error) => { status.textContent = error.message; });
viewer.scene.globe.baseColor = C.Color.fromCssColorString('#344655');
const marker = viewer.entities.add({
  model: {
    uri: '/vendor/m350/geographic.glb',
    scale: 1,
    minimumPixelSize: 0,
    maximumScale: 1,
    heightReference: C.HeightReference.CLAMP_TO_GROUND,
    runAnimations: false
  },
  point: {
    pixelSize: 9, color: C.Color.CYAN, outlineColor: C.Color.WHITE,
    outlineWidth: 2, heightReference: C.HeightReference.CLAMP_TO_GROUND,
    distanceDisplayCondition: new C.DistanceDisplayCondition(80, Number.POSITIVE_INFINITY),
    disableDepthTestDistance: Number.POSITIVE_INFINITY
  },
  label: {
    text: '无人机', font: '14px sans-serif', showBackground: true,
    pixelOffset: new C.Cartesian2(0, -28), fillColor: C.Color.WHITE,
    heightReference: C.HeightReference.CLAMP_TO_GROUND,
    disableDepthTestDistance: Number.POSITIVE_INFINITY
  }
});
const loading = document.querySelector('#loading');
let firstLoadFinished = false;
const mapProgress = document.querySelector('#map-progress');
viewer.scene.globe.maximumScreenSpaceError = 4;
viewer.scene.globe.tileLoadProgressEvent.addEventListener(pending => {
  mapProgress.textContent = pending ? '正在加载地图细节 · ' + pending + ' 块待处理' : '';
});
viewer.scene.postRender.addEventListener(() => {
  if (firstLoadFinished || (hunanLayer.show && !firstImageReady)) return;
  const canvas = viewer.scene.canvas;
  const ray = viewer.camera.getPickRay(new C.Cartesian2(canvas.clientWidth / 2, canvas.clientHeight / 2));
  if (ray && viewer.scene.globe.pick(ray, viewer.scene)) {
    firstLoadFinished = true;
    loading.hidden = true;
  }
});
let target;
let routeEntity;
function view(pitch) {
  viewer.camera.lookAt(target, new C.HeadingPitchRange(0, C.Math.toRadians(pitch), 9000));
  viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
  viewer.scene.requestRender();
}
function locate() {
  const latitude = lat.valueAsNumber;
  const longitude = lon.valueAsNumber;
  target = C.Cartesian3.fromDegrees(longitude, latitude);
  marker.position = target;
  if (routeEntity) viewer.entities.remove(routeEntity);
  routeEntity = null;
  view(-45);
  updateMapCoverage();
  status.textContent = '已定位 ' + latitude.toFixed(5) + ', ' + longitude.toFixed(5);
}
document.querySelector('form').addEventListener('submit', event => {
  event.preventDefault();
  locate();
});
document.querySelector('#top').onclick = () => view(-90);
document.querySelector('#tilt').onclick = () => view(-45);
imagery.errorEvent.addEventListener(() => { status.textContent = '部分影像瓦片读取失败'; });
terrain.errorEvent.addEventListener(() => { status.textContent = '部分高程瓦片读取失败'; });
locate();









document.querySelector('#aircraft-close').onclick = async () => {
  const samples = await C.sampleTerrain(terrain, 12, [C.Cartographic.fromDegrees(lon.valueAsNumber, lat.valueAsNumber)]);
  target = C.Cartesian3.fromDegrees(lon.valueAsNumber, lat.valueAsNumber, samples[0].height || 0);
  viewer.camera.lookAt(target, new C.HeadingPitchRange(0, C.Math.toRadians(-25), 12));
  viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
  updateMapCoverage();
};
document.querySelector('#route-preview').onclick = async () => {
  if (!document.querySelector('form').reportValidity()) return;
  const latitude = lat.valueAsNumber;
  const longitude = lon.valueAsNumber;
  const altitude = document.querySelector('#route-altitude').valueAsNumber;
  const radius = document.querySelector('#route-radius').valueAsNumber;
  status.textContent = '正在生成航线预览';
  try {
    const heights = await C.sampleTerrain(terrain, 12, [C.Cartographic.fromDegrees(longitude, latitude)]);
    const ground = heights[0].height;
    if (!Number.isFinite(ground)) throw new Error('起飞点地形高度不可用');
    if (latitude !== lat.valueAsNumber || longitude !== lon.valueAsNumber) return;
    const origin = C.Cartesian3.fromDegrees(longitude, latitude, ground);
    const frame = C.Transforms.eastNorthUpToFixedFrame(origin);
    const positions = [origin];
    for (let i = 0; i <= 120; i++) {
      const angle = i / 120 * Math.PI * 2;
      positions.push(C.Matrix4.multiplyByPoint(frame, new C.Cartesian3(
        radius * (1 - Math.cos(angle)), radius * Math.sin(angle), altitude
      ), new C.Cartesian3()));
    }
    if (routeEntity) viewer.entities.remove(routeEntity);
    routeEntity = viewer.entities.add({
      polyline: {
        positions, width: 6,
        material: new C.PolylineOutlineMaterialProperty({
          color: C.Color.CYAN, outlineColor: C.Color.fromCssColorString('#123f59'), outlineWidth: 2
        }),
        depthFailMaterial: C.Color.CYAN.withAlpha(.6)
      }
    });
    target = origin;
    marker.position = origin;
    viewer.camera.viewBoundingSphere(C.BoundingSphere.fromPoints(positions),
      new C.HeadingPitchRange(0, C.Math.toRadians(-35), Math.max(altitude * 3, radius * 4)));
    viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
    updateMapCoverage();
    status.textContent = '航线预览 · 升高 ' + altitude + ' 米 → 半径 ' + radius + ' 米绕圆一周';
  } catch (error) {
    status.textContent = '航线预览失败 · ' + error.message;
  }
};

