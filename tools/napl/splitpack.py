# splitpack.py <xyz_tile_dir> <outdir> <item>
# For air photo mosaics too big to upload as one file (over ~300 MB): packs zooms up to 16 into <outdir>/<item>.pmtiles
# and cuts zoom 17 into pieces <outdir>/<item>/17-<x>>5>-<y>>5>.pmtiles (32 x 32 tiles each, a few MB to tens of MB).
# If zooms up to 16 are still too big for one upload, zoom 16 is cut into pieces the same way (16-<x>>5>-<y>>5>).
# The map server reads the main file first and falls back to the piece for zoom 16 or 17.
import os, sys, math
from pmtiles.writer import write
from pmtiles.tile import zxy_to_tileid, TileType, Compression

src, outdir, item = sys.argv[1:4]
S = 5
tiles = []
for z in os.listdir(src):
    if not z.isdigit(): continue
    for x in os.listdir(f'{src}/{z}'):
        for f in os.listdir(f'{src}/{z}/{x}'):
            if f.endswith('.webp'): tiles.append((int(z), int(x), int(f[:-5])))

def lon(x, z): return x / 2**z * 360 - 180
def lat(y, z): return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 2**z))))

def pack(ts, out, name):
    zs = [t[0] for t in ts]; minz, maxz = min(zs), max(zs)
    top = [t for t in ts if t[0] == maxz]
    x0 = min(t[1] for t in top); x1 = max(t[1] for t in top) + 1
    y0 = min(t[2] for t in top); y1 = max(t[2] for t in top) + 1
    W, E, N, Sb = lon(x0, maxz), lon(x1, maxz), lat(y0, maxz), lat(y1, maxz)
    with write(out) as w:
        for tid, (z, x, y) in sorted((zxy_to_tileid(*t), t) for t in ts):
            with open(f'{src}/{z}/{x}/{y}.webp', 'rb') as fh: w.write_tile(tid, fh.read())
        w.finalize({'tile_type': TileType.WEBP, 'tile_compression': Compression.NONE, 'min_zoom': minz, 'max_zoom': maxz,
                    'min_lon_e7': int(W * 1e7), 'min_lat_e7': int(Sb * 1e7), 'max_lon_e7': int(E * 1e7), 'max_lat_e7': int(N * 1e7),
                    'center_zoom': minz, 'center_lon_e7': int((W + E) / 2 * 1e7), 'center_lat_e7': int((Sb + N) / 2 * 1e7)},
                   {'name': name, 'format': 'webp', 'attribution': 'National Air Photo Library, Natural Resources Canada (Open Government Licence - Canada)'})

os.makedirs(f'{outdir}/{item}', exist_ok=True)
size = lambda t: os.path.getsize(f'{src}/{t[0]}/{t[1]}/{t[2]}.webp')
cut = 16 if sum(size(t) for t in tiles if t[0] < 17) > 260_000_000 else 17   # lowest zoom that goes into pieces
pack([t for t in tiles if t[0] < cut], f'{outdir}/{item}.pmtiles', item)
pieces = {}
for t in tiles:
    if t[0] >= cut: pieces.setdefault((t[0], t[1] >> S, t[2] >> S), []).append(t)
for (z, a, b), ts in sorted(pieces.items()):
    if not os.path.exists(f'{outdir}/{item}/{z}-{a}-{b}.pmtiles'): pack(ts, f'{outdir}/{item}/{z}-{a}-{b}.pmtiles', f'{item} {z}-{a}-{b}')
print(item, 'main', os.path.getsize(f'{outdir}/{item}.pmtiles'), 'bytes +', len(pieces), f'pieces from zoom {cut}, largest',
      max(os.path.getsize(f'{outdir}/{item}/{f}') for f in os.listdir(f'{outdir}/{item}')), 'bytes')
