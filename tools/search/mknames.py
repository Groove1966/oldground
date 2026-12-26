# mknames.py <in.jsonl> <out.json> : compact place-name list for the app's search (zone only)
import json,sys,collections
W,S,E,N=-83.3,41.9,-77.4,45.7
# code -> (plain label, rank: lower shows first among equal matches)
TYPES={'CITY':('City',0),'TOWN':('Town',0),'VILG':('Village',0),'HAM':('Hamlet',0),'UNP':('Hamlet or crossroads',0),
 'LTM':('Municipality',1),'STM':('Municipality',1),'UTM':('County or region',1),'MUN1':('Municipality',1),'MUN2':('Municipality or township',1),
 'GEOG':('Geographic township',1),'IR':('First Nation reserve',1),'RAIL':('Railway feature (station, siding)',1),'ROAD':('Road feature',2),
 'PARK':('Conservation area or park',2),'MIL':('Military area',2),'RIV':('River or creek',2),'RIVF':('River feature',2),'FALL':('Falls',2),
 'LAKE':('Lake or pond',2),'SPRG':('Spring',2),'CHAN':('Channel',2),'RAP':('Rapids',2),'BAY':('Bay',2),'CAPE':('Point or cape',2),
 'BCH':('Beach',2),'SHL':('Shoal',2),'ISL':('Island',2),'CLF':('Cliff',2),'MTN':('Hill',2),'VALL':('Valley',2),'PLN':('Plain',2),
 'CAVE':('Cave',2),'FOR':('Forest',2),'VEGL':('Swamp or marsh',2),'MISC':('Feature',3),'HYDR':('Dam or canal',2),'RECR':('Recreational site',3),
 'RES':('Resource site (mine, quarry)',2),'CAMP':('Campsite',3),'SITE':('Site',3),'AIR':('Airfield',3),'MAR':('Marine feature',3)}
codes=list(TYPES);ix={c:i for i,c in enumerate(codes)}
seen=set();out=[];cnt=collections.Counter()
for l in open(sys.argv[1]):
  r=json.loads(l)
  if r['c'] not in TYPES or r['lat'] is None:continue
  if not(S<=r['lat']<=N and W<=r['lng']<=E):continue
  prev=1 if r['s']!='official' else 0
  k=(r['n'].lower(),round(r['lat'],2),round(r['lng'],2),r['c'])
  if k in seen:continue
  seen.add(k);out.append([r['n'],round(r['lat'],5),round(r['lng'],5),ix[r['c']],prev]);cnt[r['s']]+=1
json.dump({'src':'Natural Resources Canada, Canadian Geographical Names Database (Open Government Licence - Canada)','types':[TYPES[c] for c in codes],'names':out},open(sys.argv[2],'w'),separators=(',',':'),ensure_ascii=False)
print(len(out),'names',dict(cnt))
