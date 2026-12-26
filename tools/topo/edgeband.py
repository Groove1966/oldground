# edgeband.py <jpg> <corners.json|-> [expected] : ink density just outside vs just inside each neatline edge
import sys,json,subprocess
from PIL import Image
import numpy as np
Image.MAX_IMAGE_PIXELS=None
jpg=sys.argv[1]
if sys.argv[2]=='-': c=json.loads(subprocess.run(['python3','corners.py',jpg,'-',sys.argv[3]],capture_output=True,text=True).stdout.splitlines()[0])['corners']
else: c=json.load(open(sys.argv[2]))['corners']
im=Image.open(jpg).convert('L');a=np.asarray(im.reduce(2)).astype(int);c={k:(v[0]/2,v[1]/2) for k,v in c.items()}
paper=np.percentile(a,75)
ink=(a<paper-50)
def band(p,q,nx,ny,d0,d1):  # sample a band offset along normal (nx,ny) from segment p->q, between d0 and d1 px
    L=int(np.hypot(q[0]-p[0],q[1]-p[1]));vals=[]
    for t in np.linspace(.08,.92,200):
        x=p[0]+(q[0]-p[0])*t;y=p[1]+(q[1]-p[1])*t
        for d in range(d0,d1,3):
            xi,yi=int(x+nx*d),int(y+ny*d)
            if 0<=yi<a.shape[0] and 0<=xi<a.shape[1]: vals.append(ink[yi,xi])
    return float(np.mean(vals)) if vals else 1.0
E={'top':(c['tl'],c['tr'],0,-1),'bottom':(c['bl'],c['br'],0,1),'left':(c['tl'],c['bl'],-1,0),'right':(c['tr'],c['br'],1,0)}
r={k:(round(band(p,q,nx,ny,12,60),3),round(band(p,q,-nx,-ny,12,60),3)) for k,(p,q,nx,ny) in E.items()}
print(json.dumps({'out':{k:v[0] for k,v in r.items()},'in':{k:v[1] for k,v in r.items()}}))
