# build_owners.py <out.json> : join McGill 1877 owner records to Ontario lot fabric polygons (Garafraxa pilot)
import json,re,sys,collections
TWP={('Wellington','Garafraxa West'):'GARAFRAXA',('Wellington','Garafraxa East'):'GARAFRAXA'}
R={'I':1,'V':5,'X':10,'L':50,'C':100}
def roman(s):
  s=s.strip().upper()
  if s.isdigit():return int(s)
  if not re.fullmatch('[IVXLC]+',s) or s in ('C','L'):return s     # lettered concessions (A-F) and gores
  v=0
  for a,b in zip(s,s[1:]+' '):v+=-R[a] if b!=' ' and R[a]<R.get(b,0) else R[a]
  return v
fab=json.load(open('/tmp/claude-0/s/786938536169/scratchpad/lots/garafraxa.geojson'))
own=collections.defaultdict(list);nolot=0;unmatched=collections.Counter()
for l in open('/tmp/claude-0/s/786938536169/scratchpad/atlas/recs.jsonl'):
  p=json.loads(l)
  for con,lot,size in p['lots']:
    c=roman(con);lt=re.match(r'\d+',lot.strip())
    if not lt:unmatched['badlot']+=1;continue
    own[('GARAFRAXA',f'CON {c}',f'LOT {int(lt.group())}')].append({'n':(p['first']+' '+p['last']).strip(),'t':p['twp'],'y':p['year'],**({'o':p['occ']} if p['occ'] else {})})
  if not p['lots']:nolot+=1
def rnd(ring):return [[round(x,5),round(y,5)] for x,y in ring]
lots=[];used=set()
for f in fab['features']:
  pr=f['properties'];k=('GARAFRAXA',pr['CONCESSION'] or '',pr['LOT_IDENT'] or '');g=f['geometry']
  rings=[g['coordinates'][0]] if g['type']=='Polygon' else [pg[0] for pg in g['coordinates']]
  o=own.get(k,[]);used.add(k)
  lots.append({'c':(pr['CONCESSION'] or '').replace('CON ',''),'l':(pr['LOT_IDENT'] or '').replace('LOT ',''),'g':[rnd(r) for r in rings],**({'o':o} if o else {})})
miss=[k for k in own if k not in used]
json.dump({'twp':'Garafraxa','src':'Owners: Canadian County Atlas Digital Project, McGill University (1877 atlas). Lots: Ontario Geographic Lot Fabric (Open Government Licence – Ontario)','lots':lots},open(sys.argv[1],'w'),separators=(',',':'))
print('lots',len(lots),'with owners',sum('o' in x for x in lots),'| people without lot',nolot,'| owner keys not found in fabric',len(miss),miss[:8],dict(unmatched))
