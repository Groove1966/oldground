import sys,json,subprocess
from PIL import Image,ImageDraw
Image.MAX_IMAGE_PIXELS=None
img,sheet,out=sys.argv[1:4]
exp=subprocess.check_output(['./expect.sh',sheet]).decode().strip()
r=json.loads(subprocess.run(['python3','corners.py',img,'-',exp],capture_output=True,text=True).stdout.splitlines()[0])
im=Image.open(img);o=Image.new('RGB',(960,240))
for i,k in enumerate(['tl','tr','bl','br']):
  x,y=r['corners'][k];m=im.crop((int(x)-120,int(y)-120,int(x)+120,int(y)+120)).convert('RGB');d=ImageDraw.Draw(m)
  d.line([(105,120),(135,120)],fill=(255,0,0),width=2);d.line([(120,105),(120,135)],fill=(255,0,0),width=2);o.paste(m,(i*240,0))
o.save(out)
