# scrape_county.py <county> [township ...] : fetch every McGill county-atlas record for a county (or some of its townships), one a second,
# into recs_<county>.jsonl in the current folder. Safe to stop and re-run: records already fetched are skipped.
import re,sys,json,time,os,html,urllib.request,urllib.parse
county=sys.argv[1];twps=set(sys.argv[2:]);out=f'recs_{county.replace(" ","_")}.jsonl'
done=set()
if os.path.exists(out):
  for l in open(out):
    try:done.add(json.loads(l)['pid'])
    except Exception:pass
def get(u):
  for k in range(4):
    try:
      r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'OldGround personal map tool'}),timeout=60);return r.read().decode('latin-1')
    except Exception:time.sleep(5*(k+1))
  return ''
lst=get('https://digital.library.mcgill.ca/countyatlas/printresults.php?lstCounty='+urllib.parse.quote(county))
people=[]
for r in re.findall(r'<TR>(.*?)</TR>',lst,re.S|re.I):
  cells=[html.unescape(re.sub('<[^>]+>','',c)).strip() for c in re.findall(r'<TD[^>]*>(.*?)</TD>',r,re.S|re.I)]
  m=re.search(r'PersonID=(\d+)',r)
  if m and len(cells)>=7 and (not twps or cells[3] in twps):people.append(dict(pid=m.group(1),last=cells[0],first=cells[1],county=cells[2],twp=cells[3],town=cells[4],occ=cells[5],born=cells[6]))
todo=[p for p in people if p['pid'] not in done]
print(county,len(people),'people,',len(todo),'to fetch',flush=True)
with open(out,'a') as f:
  for i,p in enumerate(todo):
    t=get('https://digital.library.mcgill.ca/countyatlas/showrecord.php?PersonID='+p['pid'])
    if not t:continue
    txt=html.unescape(re.sub(r'<[^>]+>','|',t));txt=re.sub(r'\s*\|\s*','|',txt)
    y=re.search(r'Atlas Date\|+(\d{4})',txt);p['year']=int(y.group(1)) if y else None
    seg=txt.split('Lot size',1)[1].split('Copyright',1)[0] if 'Lot size' in txt else ''
    p['lots']=re.findall(r'\|([IVXLC]+|\d+|[A-Z][A-Za-z ]*),\s*([\w\- ]+?)\|([\d.]*)\|',seg)
    p['nomap']='Map not available' in txt
    f.write(json.dumps(p)+'\n');f.flush()
    if i%200==0:print(county,i,'/',len(todo),flush=True)
    time.sleep(1)
print(county,'done',flush=True)
