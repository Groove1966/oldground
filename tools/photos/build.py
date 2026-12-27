# build.py <workdir> [centres.json] [--final] : cut harvested 2020 photo pieces into map tiles and pack one PMTiles file per zoom-9 region
# (zooms 9-16, WebP). Uploads each region to the R2 bucket oldground-maps as ph2020/9-<x>-<y>.pmtiles.
# A region is (re)built when all of its pieces are fetched, or with --final when the harvest is over.
import io, json, os, sys, glob, collections, subprocess, urllib.request, ssl, time
from PIL import Image
from pmtiles.writer import Writer
from pmtiles.tile import zxy_to_tileid, TileType, Compression

W = sys.argv[1]; CENTRES = next((a for a in sys.argv[2:] if a.endswith('.json')), f'{sys.argv[1]}/centres.json'); FINAL = '--final' in sys.argv
ACC = '945f84fb275cc95d5117aaaeb01afe26'; BUCKET = 'oldground-maps'
K = 8; PER = 16                      # 8x8 z16 tiles per piece; 16x16 pieces per zoom-9 region
ca = '/root/.ccr/ca-bundle.crt' if os.path.exists('/root/.ccr/ca-bundle.crt') else None
ctx = ssl.create_default_context(cafile=ca)
state_f = f'{W}/built.json'; state = json.load(open(state_f)) if os.path.exists(state_f) else {}

# every piece the harvest wants, and which are fetched
import math
R = 6378137 * math.pi; PS = 2 * R / 2 ** 16 * K
want = collections.defaultdict(set)
for x, y in json.load(open(CENTRES)):
    for dx in (-600, 600):
        for dy in (-600, 600):
            p = (int((x + dx + R) // PS), int((R - (y + dy)) // PS)); want[(p[0] // PER, p[1] // PER)].add(p)
have = {}
for f in glob.glob(f'{W}/pieces/*_*.*'):
    b = os.path.basename(f); stem, ext = b.rsplit('.', 1)
    if ext in ('jpg', 'png', 'none'): have[tuple(map(int, stem.split('_')))] = f
failed = set()
if os.path.exists(f'{W}/failed.txt'):
    failed = {tuple(map(int, l.split())) for l in open(f'{W}/failed.txt') if l.strip()}

def webp(im):
    b = io.BytesIO(); im.save(b, 'WEBP', quality=72, method=4); return b.getvalue()
def empty(im): return im.mode == 'RGBA' and im.getchannel('A').getextrema()[1] == 0

def put(key, path):
    data = open(path, 'rb').read()
    req = urllib.request.Request(f'https://api.cloudflare.com/client/v4/accounts/{ACC}/r2/buckets/{BUCKET}/objects/{key}', data=data, method='PUT',
                                 headers={'Content-Type': 'application/octet-stream'})
    tok = os.environ.get('CLOUDFLARE_API_TOKEN')
    if tok and tok != 'dummy': req.add_header('Authorization', 'Bearer ' + tok)
    for k in range(5):
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=600) as r: return r.status
        except Exception as e:
            print('  upload retry', e, flush=True); time.sleep(15 * (k + 1))
    raise RuntimeError('upload failed ' + key)

built = 0
for reg, ps in sorted(want.items()):
    got = [p for p in ps if p in have]
    complete = all(p in have or p in failed for p in ps)
    if not got or not (complete or FINAL): continue
    sig = f'{len(got)}/{len(ps)}'
    if state.get(f'{reg[0]}-{reg[1]}') == sig: continue
    tiles = {}; z13 = {}
    for p in got:
        f = have[p]
        if f.endswith('.none'): continue
        im = Image.open(f); im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB')
        for z, n in ((16, 8), (15, 4), (14, 2), (13, 1)):
            sc = im if n == 8 else im.resize((256 * n, 256 * n), Image.LANCZOS)
            for i in range(n):
                for j in range(n):
                    t = sc.crop((i * 256, j * 256, i * 256 + 256, j * 256 + 256))
                    if empty(t): continue
                    tiles[zxy_to_tileid(z, p[0] * n + i, p[1] * n + j)] = webp(t)
                    if z == 13: z13[(p[0], p[1])] = t
    # zooms 12..9 from the zoom-13 tiles
    level = z13
    for z in (12, 11, 10, 9):
        up = collections.defaultdict(dict)
        for (x, y), t in level.items(): up[(x // 2, y // 2)][(x % 2, y % 2)] = t
        level = {}
        for (x, y), q in up.items():
            c = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
            for (i, j), t in q.items(): c.paste(t.convert('RGBA'), (i * 256, j * 256))
            t = c.resize((256, 256), Image.LANCZOS)
            if t.getchannel('A').getextrema()[0] == 255: t = t.convert('RGB')
            level[(x, y)] = t; tiles[zxy_to_tileid(z, x, y)] = webp(t)
    if not tiles: state[f'{reg[0]}-{reg[1]}'] = sig; continue
    out = f'{W}/regions/9-{reg[0]}-{reg[1]}.pmtiles'; os.makedirs(f'{W}/regions', exist_ok=True)
    with open(out, 'wb') as fh:
        w = Writer(fh)
        for tid in sorted(tiles): w.write_tile(tid, tiles[tid])
        n = 2 ** 9; x0, y0 = reg
        lon = lambda x: x / n * 360 - 180
        lat = lambda y: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
        w.finalize({'tile_type': TileType.WEBP, 'tile_compression': Compression.NONE, 'min_zoom': 9, 'max_zoom': 16,
                    'min_lon_e7': int(lon(x0) * 1e7), 'max_lon_e7': int(lon(x0 + 1) * 1e7),
                    'min_lat_e7': int(lat(y0 + 1) * 1e7), 'max_lat_e7': int(lat(y0) * 1e7),
                    'center_zoom': 12, 'center_lon_e7': int(lon(x0 + .5) * 1e7), 'center_lat_e7': int(lat(y0 + .5) * 1e7)},
                   {'attribution': 'Contains information licensed under the Open Government Licence – Ontario (SWOOP 2020)'})
    mb = os.path.getsize(out) / 1048576
    put(f'ph2020/9-{reg[0]}-{reg[1]}.pmtiles', out)
    state[f'{reg[0]}-{reg[1]}'] = sig; json.dump(state, open(state_f, 'w'))
    os.remove(out); built += 1
    print(f'region 9-{reg[0]}-{reg[1]}: {sig} pieces, {len(tiles)} tiles, {mb:.0f} MB uploaded', flush=True)
json.dump(state, open(state_f, 'w'))
print(f'built {built} regions; {sum(1 for r in want if state.get(f"{r[0]}-{r[1]}"))}/{len(want)} regions published', flush=True)
