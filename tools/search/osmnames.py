# osmnames.py <base-z14.pmtiles> <out.json> : named roads, trails and landmarks from our OpenStreetMap base map, for search
# One entry per name per connected stretch (3 km grid cells joined when they touch), placed on the road itself.
import gzip,json,math,sys,collections,re,mapbox_vector_tile as mvt
from pmtiles.reader import Reader,MmapSource,all_tiles
W,S,E,N=-83.3,41.9,-77.4,45.7
ROADT={('major_road','motorway'):'Highway',('major_road','trunk'):'Highway',('major_road','primary'):'Highway or county road',
  ('major_road','secondary'):'County or regional road',('major_road','tertiary'):'Road',('minor_road','residential'):'Road',
  ('minor_road','unclassified'):'Road',('highway','motorway'):'Highway'}
TRAIL={'footway','path','cycleway','track','bridleway'}
POI={'cemetery':'Cemetery','grave_yard':'Cemetery','place_of_worship':'Church or place of worship','school':'School','post_office':'Post office',
  'townhall':'Town hall','community_centre':'Community hall','library':'Library','museum':'Museum','memorial':'Memorial','monument':'Monument',
  'ruins':'Ruins','archaeological_site':'Historic site','castle':'Historic site','historic':'Historic site','fairground':'Fairground',
  'park':'Park','nature_reserve':'Nature reserve','picnic_site':'Picnic site','beach':'Beach','camp_site':'Campground','marina':'Marina'}
types=[];tix={}
def ti(lbl,rank):
  if lbl not in tix:tix[lbl]=len(types);types.append((lbl,rank))
  return tix[lbl]
def ll(z,x,y,px,py,ext):
  X=(x+px/ext)/2**z;Y=(y+py/ext)/2**z
  return math.degrees(math.atan(math.sinh(math.pi*(1-2*Y)))),X*360-180
pts=collections.defaultdict(list)   # (name,typeidx) -> [(lat,lng)]
pois={}
r=Reader(MmapSource(open(sys.argv[1],'rb')));n=0
for (z,x,y),data in all_tiles(r.get_bytes):
  t=mvt.decode(gzip.decompress(data),default_options={'y_coord_down':True});n+=1
  for ft in t.get('roads',{}).get('features',[]):
    p=ft['properties'];nm=(p.get('name') or '').strip()
    if not nm or re.fullmatch(r'[\d/ ]+',nm):continue
    k=p.get('kind');d=p.get('kind_detail')
    if k=='path':
      if d not in TRAIL:continue
      lbl='Trail'
    else:
      lbl=ROADT.get((k,d))
      if not lbl:continue
    g=ft['geometry'];lines=[g['coordinates']] if g['type']=='LineString' else g['coordinates']
    ext=t['roads'].get('extent',4096)
    for line in lines:
      for c in (line[0],line[len(line)//2],line[-1]):
        pts[(nm,lbl)].append(ll(z,x,y,c[0],c[1],ext))
  for ft in t.get('pois',{}).get('features',[]):
    p=ft['properties'];nm=(p.get('name') or '').strip();k=p.get('kind')
    if not nm or k not in POI or ft['geometry']['type']!='Point':continue
    ext=t['pois'].get('extent',4096);c=ft['geometry']['coordinates'];la,lo=ll(z,x,y,c[0],c[1],ext)
    pois[(nm.lower(),POI[k],round(la,3),round(lo,3))]=(nm,POI[k],la,lo)
print('tiles',n,'road names',len(pts),'pois',len(pois),flush=True)
out=[];RANK={'Highway':1,'Highway or county road':1,'County or regional road':1,'Road':2,'Trail':2}
for (nm,lbl),ps in pts.items():
  cells=collections.defaultdict(list)
  for la,lo in ps:
    if S<=la<=N and W<=lo<=E:cells[(int(la/0.03),int(lo/0.03))].append((la,lo))
  seen=set()
  for c0 in cells:
    if c0 in seen:continue
    stack=[c0];grp=[];seen.add(c0)
    while stack:
      c=stack.pop();grp+=cells[c]
      for dx in(-1,0,1):
        for dy in(-1,0,1):
          nb=(c[0]+dx,c[1]+dy)
          if nb in cells and nb not in seen:seen.add(nb);stack.append(nb)
    mla=sum(p[0] for p in grp)/len(grp);mlo=sum(p[1] for p in grp)/len(grp)
    best=min(grp,key=lambda p:(p[0]-mla)**2+((p[1]-mlo)*.72)**2)
    s=min(p[0] for p in grp);w=min(p[1] for p in grp);n_=max(p[0] for p in grp);e=max(p[1] for p in grp)
    out.append([nm,round(best[0],5),round(best[1],5),ti(lbl,RANK[lbl]),0,None,[round(s,4),round(w,4),round(n_,4),round(e,4)]])
for nm,lbl,la,lo in pois.values():
  if S<=la<=N and W<=lo<=E:out.append([nm,round(la,5),round(lo,5),ti(lbl,1 if lbl in('Cemetery','Church or place of worship','School','Historic site','Ruins') else 2),0])
json.dump({'src':'© OpenStreetMap contributors (ODbL), via Protomaps','types':types,'names':out},open(sys.argv[2],'w'),separators=(',',':'),ensure_ascii=False)
print(len(out),'entries',collections.Counter(types[o[3]][0] for o in out).most_common())
