# lotlines.py <out_dir> : per-township lot outlines (no names) for the Lot lines layer, from Ontario's lot fabric
import json,os,sys,re,collections
from osgeo import ogr
ogr.UseExceptions()
out=sys.argv[1];os.makedirs(out,exist_ok=True)
ds=ogr.Open('src/LIO-2026-12-10/GEOGRAPHIC_LOT_FABRIC.shp');ly=ds.GetLayer();ly.SetSpatialFilterRect(-83.3,41.9,-77.4,45.7)
tw=collections.defaultdict(list)
def key(s,pre):s=(s or '').strip().upper();return re.sub('^'+pre+r'\s*','',s)
for f in ly:
  t=(f.GetField('GEOG_TWP') or '').strip().upper()
  if not t:continue
  g=f.GetGeometryRef().SimplifyPreserveTopology(0.00004)
  polys=[g] if g.GetGeometryName()=='POLYGON' else [g.GetGeometryRef(i) for i in range(g.GetGeometryCount())]
  for pg in polys:
    r=pg.GetGeometryRef(0)
    if r is None or r.GetPointCount()<4:continue
    tw[t].append([key(f.GetField('CONCESSION'),'CON'),key(f.GetField('LOT_IDENT'),'LOT'),[[round(r.GetX(i),5),round(r.GetY(i),5)] for i in range(r.GetPointCount())]])
tot=0
for t,lots in tw.items():
  fn=re.sub('[^a-z0-9]+','-',t.lower()).strip('-');json.dump(lots,open(f'{out}/{fn}.json','w'),separators=(',',':'));tot+=os.path.getsize(f'{out}/{fn}.json')
print(len(tw),'townships',sum(len(v) for v in tw.values()),'outlines',tot//1048576,'MB')
