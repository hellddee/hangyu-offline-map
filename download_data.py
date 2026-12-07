import json
import sys
import urllib.request
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('data')
imagery = root / '湖南-Sentinel2'
terrain = root / '湖南-Copernicus-GLO30'
imagery.mkdir(parents=True, exist_ok=True)
terrain.mkdir(parents=True, exist_ok=True)
manifest_path = Path(__file__).with_name('imagery-manifest.json')
manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
(imagery / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')

def download(url, target):
    if target.exists() and target.stat().st_size:
        print('Skip', target.name, flush=True)
        return
    print('Download', target.name, flush=True)
    part = target.with_suffix('.part')
    urllib.request.urlretrieve(url, part)
    part.replace(target)

for entry in manifest:
    download(entry['url'], imagery / (entry['id'] + '.tif'))
for lat in range(24, 31):
    for lon in range(108, 115):
        name = f'Copernicus_DSM_COG_10_N{lat:02}_00_E{lon:03}_00_DEM'
        download(f'https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif', terrain / (name + '.tif'))
