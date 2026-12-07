from contextlib import ExitStack
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'offline_deps'))
import rasterio
from rasterio.merge import merge
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
DATA=Path(sys.argv[1]) if len(sys.argv)>1 else Path('data')
out=DATA/'processed'
out.mkdir(exist_ok=True)
for folder,name,bands,res in [('\u6e56\u5357-Sentinel2','imagery-overview.tif',3,.001),('\u6e56\u5357-Copernicus-GLO30','terrain-overview.tif',1,.001)]:
    target=out/name
    if target.exists():
        with rasterio.open(target) as existing:
            if existing.driver == 'GTiff' and existing.overviews(1):
                continue
        target.rename(target.with_suffix('.failed'))
    with ExitStack() as stack:
        paths=sorted((DATA/folder).glob('*.tif'))
        if bands==3:
            manifest=json.loads((DATA/folder/'manifest.json').read_text(encoding='utf-8-sig'))
            clouds={f['id']:f['cloud'] for f in manifest}
            paths.sort(key=lambda p:clouds[p.stem])
        sources=[]
        for path in paths:
            src=stack.enter_context(rasterio.open(path))
            sources.append(src if src.crs.to_epsg() == 4326 else stack.enter_context(WarpedVRT(src,crs='EPSG:4326',resampling=Resampling.bilinear)))
        print('Preparing',name,flush=True)
        merge(sources,bounds=(108,24,115,31),res=res,nodata=0,method='first',
              resampling=Resampling.bilinear,mem_limit=64,dst_path=target,
              dst_kwds={'driver':'GTiff','tiled':True,'blockxsize':256,'blockysize':256,'compress':'deflate','BIGTIFF':'IF_SAFER'})
    with rasterio.open(target,'r+') as dst:
        dst.build_overviews([2,4,8,16,32,64],Resampling.average)
    print('Complete',name,target.stat().st_size,flush=True)



