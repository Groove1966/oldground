# build.py <workdir> [--final] [--no-upload] : turn U of T's 1954 air photo sheets into map tiles.
# Each sheet: trim the photo border, place it with its world file (UTM 17, NAD83: checked against today's
# imagery, NAD27 sits ~160 m south), then warp the mosaic to Web Mercator and pack one PMTiles file per
# zoom-9 region (zooms 9-15, WebP). Uploads to the R2 bucket oldground-maps as y1954/9-<x>-<y>.pmtiles.
# A region is built once every sheet touching it is downloaded (or known missing), or with --final.
import io, json, math, os, sys, glob, subprocess, collections, urllib.request, ssl, time
from PIL import Image
from pmtiles.writer import Writer
from pmtiles.tile import zxy_to_tileid, TileType, Compression
Image.MAX_IMAGE_PIXELS = None

W = sys.argv[1]; FINAL = '--final' in sys.argv; UPLOAD = '--no-upload' not in sys.argv; ONE = '--one' in sys.argv   # --one: build just the first region (for testing)
ACC = '945f84fb275cc95d5117aaaeb01afe26'; BUCKET = 'oldground-maps'; PREFIX = 'y1954'
SRS = 'EPSG:26917'; ZMAX = 15; CELLZ = 11; CELL = 256 * 2 ** (ZMAX - CELLZ)   # 4096 px cells at zoom 15
R = 6378137 * math.pi
os.makedirs(f'{W}/crop', exist_ok=True); os.makedirs(f'{W}/tmp', exist_ok=True)
ca = '/root/.ccr/ca-bundle.crt' if os.path.exists('/root/.ccr/ca-bundle.crt') else None
ctx = ssl.create_default_context(cafile=ca)
state_f = f'{W}/built.json'; state = json.load(open(state_f)) if os.path.exists(state_f) else {}
codes = json.load(open(f'{W}/codes.json'))
run = lambda *a: subprocess.run(a, check=True, capture_output=True)

def border(path):
    """Crop box (l, t, r, b) inside the white/black frame of a scanned sheet."""
    im = Image.open(path).convert('L'); w, h = im.size; k = 8
    sm = im.resize((w // k, h // k)); px = sm.load(); sw, sh = sm.size
    def ok(vals):
        m = sum(vals) / len(vals); sd = (sum((v - m) ** 2 for v in vals) / len(vals)) ** .5
        return 25 < m < 230 and sd > 18
    def scan(n, line):
        run_ = 0
        for i in range(n // 3):
            run_ = run_ + 1 if ok(line(i)) else 0
            if run_ >= 3: return i - 2
        return 0
    mid = lambda a, n: range(n // 6, n - n // 6, 2)
    t = scan(sh, lambda i: [px[x, i] for x in mid(0, sw)])
    b = scan(sh, lambda i: [px[x, sh - 1 - i] for x in mid(0, sw)])
    l = scan(sw, lambda i: [px[i, y] for y in mid(0, sh)])
    r = scan(sw, lambda i: [px[sw - 1 - i, y] for y in mid(0, sh)])
    m = 3; mx, my = int(w * .012), int(h * .012)   # past the frame edge: the grey edge strip is often slightly crooked
    return (l + m) * k + mx, (t + m) * k + my, w - (r + m) * k - mx, h - (b + m) * k - my, w, h

def prep(c):
    out = f'{W}/crop/{c}.tif'
    if os.path.exists(out): return out
    jp2 = f'{W}/raw/{c}.jp2'
    if os.path.exists(jp2):   # U of T's rectified copy: grey 0-255, 256 = outside the photo; already in NAD83 UTM (zone 17 or 18)
        png = f'{W}/tmp/{c}.png'
        run('gdal_translate', '-q', '-of', 'PNG', '-b', '1', '-ot', 'Byte', jp2, png)
        l, t, r, b, w, h = border(png); os.remove(png)
        if r - l < w * .6 or b - t < h * .6: l, t, r, b = int(w * .03), int(h * .03), int(w * .97), int(h * .97)
        vrt = f'{W}/tmp/{c}.vrt'; u16 = f'{W}/tmp/{c}.u16.tif'
        run('gdal_translate', '-q', '-of', 'VRT', '-b', '1', '-a_nodata', '256', '-srcwin', str(l), str(t), str(r - l), str(b - t), jp2, vrt)
        run('gdalwarp', '-q', '-overwrite', '-of', 'GTiff', '-t_srs', SRS, '-r', 'cubic', '-srcnodata', '256', '-dstnodata', '0', vrt, u16)
        run('gdal_translate', '-q', '-of', 'GTiff', '-ot', 'Byte', '-a_nodata', '0', '-co', 'COMPRESS=DEFLATE', '-co', 'TILED=YES', u16, out + '.part')
        os.remove(vrt); os.remove(u16)
    else:
        l, t, r, b, w, h = border(f'{W}/raw/{c}.jpg')
        if r - l < w * .6 or b - t < h * .6: l, t, r, b = int(w * .03), int(h * .03), int(w * .97), int(h * .97)   # odd frame: plain trim
        # 0 is kept for "no photo": photo values become 1..255
        run('gdal_translate', '-q', '-of', 'GTiff', '-a_srs', SRS, '-b', '1', '-scale', '0', '255', '1', '255', '-a_nodata', '0',
            '-srcwin', str(l), str(t), str(r - l), str(b - t), '-co', 'COMPRESS=DEFLATE', '-co', 'TILED=YES', f'{W}/raw/{c}.jpg', out + '.part')
    os.replace(out + '.part', out)
    if os.path.exists(out + '.part.msk'): os.remove(out + '.part.msk')
    return out

def footprint(c):
    """Web Mercator bbox of a sheet from its world file (or, for a JPEG 2000 sheet, its placed crop)."""
    if os.path.exists(f'{W}/raw/{c}.jp2'):
        info = json.loads(subprocess.run(['gdalinfo', '-json', prep(c)], capture_output=True, text=True, check=True).stdout)
        cc = info['cornerCoordinates']; x0, y0 = cc['upperLeft']; x1, y1 = cc['lowerRight']
        px, py, w, h = (x1 - x0) / 1000, (y1 - y0) / 1000, 1000, 1000
    else:
        px, _, _, py, x0, y0 = map(float, open(f'{W}/raw/{c}.jgw').read().split())
        w, h = Image.open(f'{W}/raw/{c}.jpg').size
    pts = '\n'.join(f'{x} {y}' for x, y in ((x0, y0), (x0 + px * w, y0), (x0, y0 + py * h), (x0 + px * w, y0 + py * h)))
    o = subprocess.run(['gdaltransform', '-s_srs', SRS, '-t_srs', 'EPSG:3857'], input=pts, capture_output=True, text=True, check=True).stdout.split('\n')
    xs, ys = zip(*[tuple(map(float, l.split()[:2])) for l in o if l.strip()])
    return min(xs), min(ys), max(xs), max(ys)

fp_f = f'{W}/footprints.json'; fps = json.load(open(fp_f)) if os.path.exists(fp_f) else {}
have = [c for c in codes if (os.path.exists(f'{W}/raw/{c}.jgw') and os.path.exists(f'{W}/raw/{c}.jpg')) or os.path.exists(f'{W}/raw/{c}.jp2')]
for c in have:
    if c not in fps: fps[c] = footprint(c)
json.dump(fps, open(fp_f, 'w'))
done_dl = set(have) | {c for c in codes if os.path.exists(f'{W}/raw/{c}.missing')}

TS = 2 * R / 2 ** CELLZ   # zoom-11 cell size in metres
cell_of = lambda x, y: (int((x + R) // TS), int((R - y) // TS))
# which sheets touch which zoom-11 cell; which cells make up which zoom-9 region
touch = collections.defaultdict(set)
for c in codes:
    if c not in fps: continue
    x0, y0, x1, y1 = fps[c]; a, b = cell_of(x0, y1); cc, d = cell_of(x1, y0)
    for i in range(a, cc + 1):
        for j in range(b, d + 1): touch[(i, j)].add(c)
regions = collections.defaultdict(list)
for cl in touch: regions[(cl[0] // 4, cl[1] // 4)].append(cl)

# sheets not yet downloaded could touch a region: estimate from the sheet grid (each code ~0.1 deg square)
def guess_bbox(c):
    lat, lon = int(c[:3]) / 10, -int(c[4:]) / 10
    m = lambda lo, la: (lo * R / 180, math.log(math.tan(math.pi / 4 + math.radians(la) / 2)) * 6378137)
    (x0, y0), (x1, y1) = m(lon - .45, lat - .05), m(lon + .05, lat + .25)   # generous: sheet 437.802 spans 43.73-43.87 N, 80.51-80.24 W
    return x0, y0, x1, y1
pending = collections.defaultdict(set)
for c in codes:
    if c in done_dl: continue
    x0, y0, x1, y1 = guess_bbox(c); a, b = cell_of(x0, y1); cc, d = cell_of(x1, y0)
    for i in range(a // 4, cc // 4 + 1):
        for j in range(b // 4, d // 4 + 1): pending[(i, j)].add(c)

def webp(im):
    b = io.BytesIO(); im.save(b, 'WEBP', quality=70, method=4); return b.getvalue()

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

def render_cell(cl, sheets):
    """Warp the sheets touching one zoom-11 cell into a 4096 px greyscale+alpha image."""
    x0 = cl[0] * TS - R; y1 = R - cl[1] * TS
    srcs = [prep(c) for c in sorted(sheets)]
    vrt = f'{W}/tmp/c.vrt'; tif = f'{W}/tmp/c.tif'; png = f'{W}/tmp/c.png'
    run('gdalbuildvrt', '-q', '-overwrite', '-srcnodata', '0', vrt, *srcs)
    run('gdalwarp', '-q', '-overwrite', '-t_srs', 'EPSG:3857', '-te', str(x0), str(y1 - TS), str(x0 + TS), str(y1),
        '-ts', str(CELL), str(CELL), '-r', 'cubic', '-dstalpha', '-multi', '-wo', 'NUM_THREADS=ALL_CPUS', vrt, tif)
    run('gdal_translate', '-q', '-of', 'PNG', tif, png)
    im = Image.open(png); im.load()
    return im.convert('LA') if im.mode != 'LA' else im

def solid(t):  # tile fully opaque -> RGB (smaller), fully empty -> None
    lo, hi = t.getchannel('A').getextrema()
    if hi == 0: return None
    return t.convert('RGB') if lo == 255 else t.convert('RGBA')

built = 0
for reg in sorted(regions, key=lambda r: math.hypot(r[0] - 141.6, r[1] - 186.9)):   # home (East Garafraxa) first
    sheets = set().union(*(touch[cl] for cl in regions[reg]))
    if pending.get(reg) and not FINAL: continue
    sig = ','.join(sorted(sheets))
    if state.get(f'{reg[0]}-{reg[1]}') == sig: continue
    tiles = {}; z11 = {}
    for cl in sorted(regions[reg]):
        im = render_cell(cl, touch[cl])
        if im.getchannel('A').getextrema()[1] == 0: continue
        for z in range(ZMAX, CELLZ - 1, -1):
            n = 2 ** (z - CELLZ); sc = im if n * 256 == CELL else im.resize((256 * n, 256 * n), Image.LANCZOS)
            for i in range(n):
                for j in range(n):
                    t = solid(sc.crop((i * 256, j * 256, i * 256 + 256, j * 256 + 256)))
                    if t is None: continue
                    tiles[zxy_to_tileid(z, cl[0] * n + i, cl[1] * n + j)] = webp(t)
                    if z == CELLZ: z11[cl] = t
    level = z11
    for z in (10, 9):
        up = collections.defaultdict(dict)
        for (x, y), t in level.items(): up[(x // 2, y // 2)][(x % 2, y % 2)] = t
        level = {}
        for (x, y), q in up.items():
            c = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
            for (i, j), t in q.items(): c.paste(t.convert('RGBA'), (i * 256, j * 256))
            t = solid(c.resize((256, 256), Image.LANCZOS))
            if t is None: continue
            level[(x, y)] = t; tiles[zxy_to_tileid(z, x, y)] = webp(t)
    if not tiles: state[f'{reg[0]}-{reg[1]}'] = sig; continue
    out = f'{W}/regions/9-{reg[0]}-{reg[1]}.pmtiles'; os.makedirs(f'{W}/regions', exist_ok=True)
    with open(out, 'wb') as fh:
        w = Writer(fh)
        for tid in sorted(tiles): w.write_tile(tid, tiles[tid])
        n = 2 ** 9; x0, y0 = reg
        lon = lambda x: x / n * 360 - 180
        lat = lambda y: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
        w.finalize({'tile_type': TileType.WEBP, 'tile_compression': Compression.NONE, 'min_zoom': 9, 'max_zoom': ZMAX,
                    'min_lon_e7': int(lon(x0) * 1e7), 'max_lon_e7': int(lon(x0 + 1) * 1e7),
                    'min_lat_e7': int(lat(y0 + 1) * 1e7), 'max_lat_e7': int(lat(y0) * 1e7),
                    'center_zoom': 12, 'center_lon_e7': int(lon(x0 + .5) * 1e7), 'center_lat_e7': int(lat(y0 + .5) * 1e7)},
                   {'attribution': '1954 air photos: Hunting Survey Corporation; scanned and georeferenced by the University of Toronto Map & Data Library'})
    mb = os.path.getsize(out) / 1048576
    if UPLOAD:
        put(f'{PREFIX}/9-{reg[0]}-{reg[1]}.pmtiles', out); os.remove(out)
    state[f'{reg[0]}-{reg[1]}'] = sig; json.dump(state, open(state_f, 'w')); built += 1
    if ONE: print(f'region 9-{reg[0]}-{reg[1]}: {len(sheets)} sheets, {len(tiles)} tiles, {mb:.0f} MB'); break
    print(f'region 9-{reg[0]}-{reg[1]}: {len(sheets)} sheets, {len(tiles)} tiles, {mb:.0f} MB {"uploaded" if UPLOAD else "kept"}', flush=True)
json.dump(state, open(state_f, 'w'))
print(f'built {built} regions; {sum(1 for r in regions if state.get(f"{r[0]}-{r[1]}"))}/{len(regions)} regions done', flush=True)
