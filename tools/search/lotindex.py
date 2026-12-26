# lotindex.py <out_dir> : per-township lot index (concession, lot -> centre + extent) from Ontario's lot fabric, for the zone
import json,os,sys,re,collections
from osgeo import ogr
out=sys.argv[1];os.makedirs(out,exist_ok=True)
ds=ogr.Open('src/LIO-2026-12-10/GEOGRAPHIC_LOT_FABRIC.shp');ly=ds.GetLayer();ly.SetSpatialFilterRect(-83.3,41.9,-77.4,45.7)
tw=collections.defaultdict(dict);ext=collections.defaultdict(lambda:[90,180,-90,-180])
def key(s,pre):
  s=(s or '').strip().upper();s=re.sub('^'+pre+r'\s*','',s);return s
for f in ly:
  t=(f.GetField('GEOG_TWP') or '').strip().upper();c=key(f.GetField('CONCESSION'),'CON');l=key(f.GetField('LOT_IDENT'),'LOT')
  if not t or not l:continue
  g=f.GetGeometryRef();w,e,s,n=g.GetEnvelope();ce=g.Centroid()
  k=f'{c}|{l}';r=[round(ce.GetY(),5),round(ce.GetX(),5),round(s,5),round(w,5),round(n,5),round(e,5)]
  if k in tw[t]:  # lot split in pieces: merge extents, keep the centre of the bigger box
    o=tw[t][k];r=[o[0],o[1],min(o[2],r[2]),min(o[3],r[3]),max(o[4],r[4]),max(o[5],r[5])]
  tw[t][k]=r;x=ext[t];x[0]=min(x[0],s);x[1]=min(x[1],w);x[2]=max(x[2],n);x[3]=max(x[3],e)
idx={}
for t,lots in tw.items():
  fn=re.sub('[^a-z0-9]+','-',t.lower()).strip('-')
  json.dump(lots,open(f'{out}/{fn}.json','w'),separators=(',',':'))
  idx[t]={'f':fn,'b':[round(v,4) for v in ext[t]],'n':len(lots)}
json.dump(idx,open(f'{out}/index.json','w'),separators=(',',':'))
print(len(idx),'townships',sum(v['n'] for v in idx.values()),'lots')
