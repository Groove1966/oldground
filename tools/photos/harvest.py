# harvest.py <workdir> [workers] [centres.json] : copy Ontario's SWOOP 2020 air photos (open data, OGL-Ontario) at "field" detail (zoom 16)
# Fetches 2048 px pieces (8x8 map tiles) from Geospatial Ontario's imagery data service, nearest to home first.
# Resumable: pieces already saved are skipped. Needs <workdir>/centres.json (Web Mercator centres of the 1 km photo squares).
import json, math, os, sys, time, threading, urllib.request, urllib.parse, ssl, queue

W = sys.argv[1]; CENTRES = next((a for a in sys.argv[2:] if a.endswith('.json')), f'{sys.argv[1]}/centres.json'); NW = next((int(a) for a in sys.argv[2:] if a.isdigit()), 2)
SVC = 'https://ws.geoservices.lrc.gov.on.ca/arcgis5/rest/services/AerialImagery/GEO_Imagery_Data_Service_2018to2022/ImageServer/exportImage?'
Z, K = 16, 8                       # zoom 16, pieces of 8x8 tiles = 2048 px
R = 6378137 * math.pi; TS = 2 * R / 2 ** Z; PS = TS * K
HOME = (-80.25, 43.85)              # East Garafraxa
ca = os.environ.get('SSL_CERT_FILE') or ('/root/.ccr/ca-bundle.crt' if os.path.exists('/root/.ccr/ca-bundle.crt') else None)
ctx = ssl.create_default_context(cafile=ca)
os.makedirs(f'{W}/pieces', exist_ok=True)

def merc(lng, lat): return lng * R / 180, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
pieces = set()
for x, y in json.load(open(CENTRES)):
    for dx in (-600, 600):
        for dy in (-600, 600):
            pieces.add((int((x + dx + R) // PS), int((R - (y + dy)) // PS)))
hx, hy = merc(*HOME)
order = sorted(pieces, key=lambda p: ((p[0] + .5) * PS - R - hx) ** 2 + (R - (p[1] + .5) * PS - hy) ** 2)
todo = queue.Queue()
for p in order:
    if not any(os.path.exists(f'{W}/pieces/{p[0]}_{p[1]}.{e}') for e in ('jpg', 'png', 'none')): todo.put(p)
total, left = len(order), todo.qsize()
print(f'{total} pieces, {total - left} done, {left} to go', flush=True)
lock = threading.Lock(); done = [0]; t0 = time.time()

def fetch(p):
    x0 = p[0] * PS - R; y1 = R - p[1] * PS
    q = dict(bbox=f'{x0:.2f},{y1 - PS:.2f},{x0 + PS:.2f},{y1:.2f}', bboxSR=3857, imageSR=3857, size=f'{256*K},{256*K}',
             format='jpgpng', compressionQuality=85, bandIds='0,1,2', noData=0,
             mosaicRule=json.dumps({"mosaicMethod": "esriMosaicNorthwest", "where": "Project='SWOOP2020'"}), f='image')
    req = urllib.request.Request(SVC + urllib.parse.urlencode(q), headers={'User-Agent': 'OldGround-tiler/1.0'})
    with urllib.request.urlopen(req, context=ctx, timeout=120) as r:
        return r.headers.get('Content-Type', ''), r.read()

def worker():
    while True:
        try: p = todo.get_nowait()
        except queue.Empty: return
        for k in range(5):
            try:
                ct, d = fetch(p)
                if 'json' in ct or 'text' in ct: raise RuntimeError(d[:120])
                ext = 'png' if d[:4] == b'\x89PNG' else 'jpg'
                if len(d) < 6000 and ext == 'png': ext = 'none'; d = b''   # empty piece outside the flight
                tmp = f'{W}/pieces/{p[0]}_{p[1]}.tmp'; open(tmp, 'wb').write(d); os.replace(tmp, f'{W}/pieces/{p[0]}_{p[1]}.{ext}')
                break
            except Exception as e:
                time.sleep(10 * (k + 1))
        else:
            with lock: open(f'{W}/failed.txt', 'a').write(f'{p[0]} {p[1]}\n')
        with lock:
            done[0] += 1
            if done[0] % 25 == 0:
                rate = done[0] / (time.time() - t0)
                print(f'{done[0]}/{left} this run · {rate*3600:.0f}/h · about {(left-done[0])/rate/3600:.1f} h left', flush=True)

ts = [threading.Thread(target=worker) for _ in range(NW)]
[t.start() for t in ts]; [t.join() for t in ts]
print('harvest finished', flush=True)
