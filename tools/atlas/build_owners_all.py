# build_owners_all.py <recs.jsonl>... : join McGill county-atlas owner records to the app's lot outlines (atlas/lotlines/<twp>.json)
# and write atlas/owners/<twp>.json plus atlas/owners/index.json. Re-run any time more records arrive.
import json,re,sys,os,collections
ROOT=os.path.join(os.path.dirname(__file__),'..','..');LOT=os.path.join(ROOT,'atlas','lotlines');OUT=os.path.join(ROOT,'atlas','owners')
# McGill township name -> lot file (default: lower-case, spaces to hyphens)
TWP={'Garafraxa East':'garafraxa','Garafraxa West':'garafraxa','Luther West':'luther','Luther East':'luther','Gwillimbury East':'east-gwillimbury',
     'Gwillimbury North':'north-gwillimbury','Gwillimbury West':'west-gwillimbury','Scarboro':'scarborough','King North':'king','King South':'king',
     'York North':'york','York South East':'york','York South West':'york',
     'Chinguacousy North':'chinguacousy','Chinguacousy South':'chinguacousy','Toronto North':'toronto','Toronto South':'toronto',
     'Dumfries North':'dumfries','Trafalgar North':'trafalgar','Trafalgar South':'trafalgar','Esquesing North':'esquesing','Esquesing South':'esquesing'}
R={'I':1,'V':5,'X':10,'L':50,'C':100}
def num(s):
  s=s.strip().upper()
  if s.isdigit():return int(s)
  if re.fullmatch('[IVXL]+',s):
    v=0
    for a,b in zip(s,s[1:]+' '):v+=-R[a] if b!=' ' and R[a]<R.get(b,0) else R[a]
    return v
  return s            # lettered concessions (A-F), gores, broken fronts
def side(t):
  t=t.upper()
  if 'EAST OF YONGE' in t or re.search(r'\bE\b',t):return 'E'
  if 'WEST OF YONGE' in t or re.search(r'\bW\b',t):return 'W'
  if 'RYAN' in t:return 'R'
  if re.search(r'NORTH? OF DUNDAS',t) or re.search(r'\bN(DS)?\b',t):return 'N'   # Trafalgar, Nelson
  if 'SOUTH OF DUNDAS' in t or re.search(r'\bS(DS)?\b',t):return 'S'
  if 'EASTERN DIVIS' in t:return 'E'      # Wellesley
  if 'WESTERN DIVIS' in t or t.strip()=='WEST':return 'W'
  m=re.search(r'\bBLOCK ([AB])\b',t)     # Wilmot blocks A and B
  if m:return m.group(1)
  if 'OLD SURVEY' in t:return 'O'
  if 'HUMBER' in t or re.search(r'\bFH\b',t):return 'H'
  if 'BAY' in t or re.search(r'\bC?B\b',t):return 'B'
  return ''
def ckey(c):
  c=c.strip().upper()
  if 'OWEN SOUND' in c or c in ('EOSR','WOSR','WSOR','ESOR'):return ('OSR','E' if c.startswith('E') else 'W')   # Arthur: either side of the Owen Sound Road
  # Waterloo County surveys
  if c in ('GCT','GERMAN COMPANY TRACT'):return ('GCT','')
  if c in ('BB','BRANTS BLOCK'):return ('BB','')        # Nelson
  if c in ('BF','BROKEN FRONT'):return ('BF','')
  m2=re.fullmatch(r'([BES])R([NS])',c) or re.fullmatch(r'GERMAN BLOCK (N|S)\w* OF (B|E|S)\w* ROAD',c)   # Wilmot German Block, north/south of Bleams, Erbs, Snyders roads
  if m2:
    a1,a2=m2.groups();road,ns=(a1,a2) if a1 in 'BES' and len(c)==3 else (a2,a1)
    return ('GB'+road,ns)
  if c in ('BOS','BEASLEYS OLD SURVEY'):return ('BOS','')
  if c in ('BNS','BEASLEYS NEW SURVEY'):return ('BNS','')
  m1=re.fullmatch(r'([IVXL]+)([EWAB])',c)   # compact labels like VIIIW (Wellesley) or IIIA (Wilmot)
  if m1:return (num(m1.group(1)),m1.group(2))
  m0=re.fullmatch(r'DIVISION ([A-G])\b.*',c)
  if m0:return (m0.group(1),'')            # Guelph township divisions with no concession number
  m=re.match(r'(\d+|[IVXL]+|[A-F])\b(.*)',c)
  if not m:return (c,'')
  return (num(m.group(1)),side(m.group(2)))
# owners by (file, con key, lot number)
own=collections.defaultdict(list);years=collections.defaultdict(collections.Counter);names=collections.defaultdict(set);skipped=collections.Counter()
for path in sys.argv[1:]:
  for l in open(path):
    p=json.loads(l);f=TWP.get(p['twp'],p['twp'].lower().replace(' ','-'))
    if not os.path.exists(os.path.join(LOT,f+'.json')):skipped['no lot file: '+p['twp']]+=1;continue
    names[f].add(p['twp']);years[f][p['year']]+=1
    for con,lot,size in p['lots']:
      lt=re.match(r'\d+',lot.strip())
      if not lt:skipped['odd lot']+=1;continue
      k=ckey(con)
      if p['twp']=='King North' and k[1]=='':k=(k[0],'R')   # King North is Ryan's Survey
      own[(f,k,int(lt.group()))].append({'n':(p['first']+' '+p['last']).strip(),'t':p['twp'],'y':p['year'],**({'o':p['occ']} if p['occ'] else {})})
os.makedirs(OUT,exist_ok=True);index=[];stats=[]
for f in sorted({k[0] for k in own}|set(names)):
  rows=json.load(open(os.path.join(LOT,f+'.json')))
  byn=collections.defaultdict(set)
  for c,lt,ring in rows:
    k=ckey(c)
    byn[k[0]].add(k[1])
  def resolve(k):            # owner con key -> lot-file con key
    n,sd=k
    if sd in byn.get(n,()):return k
    if sd=='' and len(byn.get(n,()))==1:return (n,next(iter(byn[n])))
    if sd=='':
      c=byn.get(n,set())-{'R','O'}
      if len(c)==1:return (n,next(iter(c)))
    if sd and byn.get(n)=={''}:return (n,'')
    return None
  want=collections.defaultdict(list);miss=0
  for (ff,k,lot),os_ in own.items():
    if ff!=f:continue
    r=resolve(k)
    if r is None:miss+=len(os_);continue
    want[(r,lot)]+=os_
  lots=[];hit=set();b=[90,180,-90,-180]
  for c,lt,ring in rows:
    m=re.match(r'\d+',str(lt));key=(ckey(c),int(m.group())) if m else None
    o=want.get(key) if key else None
    if o:hit.add(key)
    for x,y in ring:b=[min(b[0],y),min(b[1],x),max(b[2],y),max(b[3],x)]
    lots.append({'c':c.title() if c else '','l':str(lt),'g':[[[round(x,5),round(y,5)] for x,y in ring]],**({'o':o} if o else {})})
  miss+=sum(len(v) for k,v in want.items() if k not in hit)
  yr=years[f].most_common(1)[0][0] if years[f] else None
  twp=f.replace('-',' ').title()
  json.dump({'twp':twp,'year':yr,'src':f'Owners: Canadian County Atlas Digital Project, McGill University ({yr} atlas). Lots: Ontario Geographic Lot Fabric (Open Government Licence – Ontario)','lots':lots},
            open(os.path.join(OUT,f+'.json'),'w'),separators=(',',':'))
  index.append({'id':f,'twp':twp,'y':yr,'b':[round(v,3) for v in b],'n':sum('o' in x for x in lots)})
  stats.append(f"{twp}: {len(lots)} lots, {sum('o' in x for x in lots)} with owners, {miss} owner-lots unmatched")
json.dump(index,open(os.path.join(OUT,'index.json'),'w'),separators=(',',':'))
print('\n'.join(stats));print('skipped',dict(skipped))
