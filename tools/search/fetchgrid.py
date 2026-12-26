# fetchgrid.py : re-fetch the zone in 0.25-degree squares (the API's paging over a whole province skips records)
import json,time,urllib.request
seen=set(json.loads(l)['id'] for l in open('on_names.jsonl'))
out=open('on_names.jsonl','a');added=0;big=[]
def get(u):
  for k in range(4):
    try:return json.load(urllib.request.urlopen(u,timeout=120))
    except Exception as e:time.sleep(5*(k+1))
  return {'items':[]}
cells=[(round(-83.3+0.25*i,2),round(41.9+0.25*j,2)) for i in range(24) for j in range(16)]
for w,s in cells:
  skip=0
  while True:
    d=get(f'https://geogratis.gc.ca/services/geoname/en/geonames.json?bbox={w},{s},{w+0.25},{s+0.25}&num=1000&skip={skip}')
    for i in d['items']:
      if i['id'] in seen:continue
      seen.add(i['id']);added+=1
      out.write(json.dumps({'id':i['id'],'n':i['name'],'c':i['concise']['code'],'s':i['status']['code'],'lat':i['latitude'],'lng':i['longitude'],'loc':i.get('location'),'b':i.get('bbox'),'g':i['generic']['code'] if i.get('generic') else None})+'\n')
    if len(d['items'])<1000:break
    big.append((w,s));skip+=1000
  time.sleep(0.3)
out.close();print('added',added,'cells needing paging',big,flush=True)
