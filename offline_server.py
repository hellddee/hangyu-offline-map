import json
import re
import sys
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'offline_deps'))
import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, transform_bounds, reproject
from rasterio.vrt import WarpedVRT
from threading import BoundedSemaphore
from rasterio.windows import from_bounds as window_from_bounds

DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('F:/') / '\u79bb\u7ebf\u5730\u56fe\u6570\u636e'
EXTENT = 20037508.342789244
LON_LAT = 'EPSG:4326'
MERCATOR = 'EPSG:3857'
CACHE = DATA / 'map-cache-v4'
RENDER_SLOTS = BoundedSemaphore(3)


def catalog(folder, crs):
    entries = []
    for path in sorted(folder.glob('*.tif')):
        with rasterio.open(path) as source:
            entries.append((path, transform_bounds(source.crs, crs, *source.bounds)))
    if not entries:
        raise SystemExit(f'No GeoTIFF files: {folder}')
    return entries


imagery_folder = DATA / '\u6e56\u5357-Sentinel2'
manifest = json.loads((imagery_folder / 'manifest.json').read_text(encoding='utf-8-sig'))
cloud = {entry['id']: entry['cloud'] for entry in manifest}
imagery = sorted(catalog(imagery_folder, MERCATOR), key=lambda entry: cloud[entry[0].stem])
terrain = catalog(DATA / '\u6e56\u5357-Copernicus-GLO30', LON_LAT)
terrain_overview = [entry for entry in catalog(DATA / 'processed', LON_LAT) if entry[0].name == 'terrain-overview.tif']
overview = [entry for entry in catalog(DATA / 'processed', MERCATOR) if entry[0].name == 'imagery-overview.tif']


def overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


@lru_cache(maxsize=256)
def image_tile(z, x, y):
    span = 2 * EXTENT / (1 << z)
    west, north = -EXTENT + x * span, EXTENT - y * span
    bounds = west, north - span, west + span, north
    transform = from_bounds(*bounds, 256, 256)
    rgb = np.zeros((3, 256, 256), dtype=np.uint8)
    filled = np.zeros((256, 256), dtype=bool)
    sources = overview if z <= 11 else imagery
    for path, area in sources:
        if not overlaps(bounds, area):
            continue
        tile = np.zeros_like(rgb)
        with rasterio.open(path) as source:
            native_bounds = transform_bounds(MERCATOR, source.crs, *bounds)
            window = window_from_bounds(*native_bounds, transform=source.transform)
            pixels = source.read([1, 2, 3], window=window, out_shape=(3, 512, 512),
                                 boundless=True, fill_value=0, resampling=Resampling.bilinear)
            reproject(pixels, tile, src_transform=from_bounds(*native_bounds, 512, 512),
                      src_crs=source.crs, dst_transform=transform, dst_crs=MERCATOR,
                      src_nodata=0, dst_nodata=0, resampling=Resampling.bilinear)
        valid = ~filled & np.any(tile, axis=0)
        rgb[:, valid] = tile[:, valid]
        filled |= valid
        if filled.all():
            break
    output = BytesIO()
    Image.fromarray(np.dstack((rgb.transpose(1, 2, 0), filled.astype(np.uint8) * 255))).save(output, format='PNG')
    return output.getvalue()


@lru_cache(maxsize=512)
def terrain_tile(z, x, y):
    span = 180 / (1 << z)
    west, north = -180 + x * span, 90 - y * span
    step = span / 32
    bounds = west - step / 2, north - span - step / 2, west + span + step / 2, north + step / 2
    heights = np.full((33, 33), np.nan, dtype=np.float32)
    sources = terrain_overview if z <= 9 else terrain
    for path, area in sources:
        if not overlaps(bounds, area):
            continue
        with rasterio.open(path) as source:
            window = window_from_bounds(*bounds, transform=source.transform)
            tile = source.read(1, window=window, out_shape=(33, 33), boundless=True,
                               fill_value=-32767, resampling=Resampling.bilinear).astype("float32")
            tile[tile == -32767] = np.nan
        valid = np.isfinite(tile)
        heights[valid] = tile[valid]
    return np.nan_to_num(heights).astype('<f4').tobytes()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/':
            self.path = '/offline.html'
            return super().do_GET()
        match = re.fullmatch(r'/(imagery|terrain)/(\d{1,2})/(\d{1,7})/(\d{1,7})', path)
        if not match:
            if path in ('/offline.html', '/offline.js') or path.startswith('/vendor/cesium/') or path == '/vendor/m350/geographic.glb':
                return super().do_GET()
            return self.send_error(404)
        kind, *coordinates = match.groups()
        z, x, y = map(int, coordinates)
        if z > (16 if kind == 'imagery' else 18) or x >= (1 << (z + (kind == 'terrain'))) or y >= (1 << z):
            return self.send_error(404)
        try:
            image = kind == 'imagery'
            cache_path = CACHE / kind / str(z) / str(x) / str(y)
            if cache_path.exists():
                payload = cache_path.read_bytes()
            else:
                with RENDER_SLOTS:
                    payload = image_tile(z, x, y) if image else terrain_tile(z, x, y)
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    cache_path.write_bytes(payload)
        except Exception as error:
            self.log_error('%s', error)
            return self.send_error(500, 'Tile rendering failed')
        self.send_response(200)
        self.send_header('Content-Type', 'image/png' if image else 'application/octet-stream')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 8103), Handler) as server:
        print(f'http://127.0.0.1:8103/ | {len(imagery)} imagery / {len(terrain)} terrain', flush=True)
        server.serve_forever()







