# fetch.py : download every Ontario place name (official and previously official) from NRCan's Geographical Names API
import json,time,urllib.request
out=open('on_names.jsonl','w');skip=0;n=0
while True:
  u=f'https://geogratis.gc.ca/services/geoname/en/geonames.json?province=35&num=1000&skip={skip}'
  for k in range(4):
    try:d=json.load(urllib.request.urlopen(u,timeout=120));break
    except Exception as e:print('retry',skip,e,flush=True);time.sleep(10*(k+1))
  items=d['items']
  for i in items:
    out.write(json.dumps({'id':i['id'],'n':i['name'],'c':i['concise']['code'],'s':i['status']['code'],'lat':i['latitude'],'lng':i['longitude'],'loc':i.get('location'),'b':i.get('bbox'),'g':i['generic']['code'] if i.get('generic') else None})+'\n')
  n+=len(items);print(skip,len(items),n,flush=True)
  if len(items)<1000:break
  skip+=1000;time.sleep(1)
