# deploy.py : upload the app's changed files to the R2 bucket oldground-app (compares MD5 with R2's ETags)
# and delete files that are gone. Publishes the last commit (HEAD), not uncommitted edits. Run from anywhere; needs the Cloudflare API token (injected by the session proxy
# here, or set CLOUDFLARE_API_TOKEN). Skips .git, tools, README.md.
import hashlib,json,os,sys,urllib.request,urllib.parse,concurrent.futures as cf
ACC='945f84fb275cc95d5117aaaeb01afe26';B='oldground-app'
API=f'https://api.cloudflare.com/client/v4/accounts/{ACC}/r2/buckets/{B}/objects'
import subprocess,tempfile,atexit,shutil
REPO=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'))
# publish exactly what is committed (HEAD), never half-finished edits in the working tree
ROOT=tempfile.mkdtemp();atexit.register(shutil.rmtree,ROOT,True)
subprocess.run(f'git -C "{REPO}" archive HEAD | tar -x -C "{ROOT}"',shell=True,check=True)
SKIP={'.git','tools','README.md','.github','OldGround-app-section.mp4'}
TOK=os.environ.get('CLOUDFLARE_API_TOKEN')
def req(method,url,data=None,ctype=None):
  h={}
  if TOK:h['Authorization']='Bearer '+TOK
  if ctype:h['Content-Type']=ctype
  return json.load(urllib.request.urlopen(urllib.request.Request(url,data=data,method=method,headers=h),timeout=120))
remote={};cursor=None
while True:
  d=req('GET',API+'?per_page=1000'+(f'&cursor={cursor}' if cursor else ''))
  for o in d['result']:remote[o['key']]=o.get('etag')
  cursor=(d.get('result_info') or {}).get('cursor')
  if not cursor or not d['result']:break
local={}
for dp,dn,fn in os.walk(ROOT):
  dn[:]=[x for x in dn if x not in SKIP and not x.startswith('.')]
  for f in fn:
    if f in SKIP or f.startswith('.'):continue
    p=os.path.join(dp,f);k=os.path.relpath(p,ROOT).replace(os.sep,'/');local[k]=p
TYPES={'html':'text/html','js':'text/javascript','css':'text/css','json':'application/json','png':'image/png','jpg':'image/jpeg','svg':'image/svg+xml','webp':'image/webp'}
def up(k):
  data=open(local[k],'rb').read()
  req('PUT',API+'/'+urllib.parse.quote(k),data,TYPES.get(k.rsplit('.',1)[-1],'application/octet-stream'));return k
todo=[k for k in local if remote.get(k)!=hashlib.md5(open(local[k],'rb').read()).hexdigest()]
gone=[k for k in remote if k not in local]
# upload everything but the entry files first, then index.html and sw.js last, so a phone never sees a new shell before its files
first=[k for k in todo if k not in('index.html','sw.js')];last=[k for k in todo if k in('index.html','sw.js')]
with cf.ThreadPoolExecutor(8) as ex:list(ex.map(up,first))
for k in last:up(k)
for k in gone:req('DELETE',API+'/'+urllib.parse.quote(k))
print(f'uploaded {len(todo)}, deleted {len(gone)}, unchanged {len(local)-len(todo)}')
