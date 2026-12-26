# dir2pmtiles.py <xyz_tile_dir> <out.pmtiles> [name]
# Pack a gdal2tiles --xyz WebP directory into one PMTiles v3 archive.
import os, sys, math
from pmtiles.writer import write
from pmtiles.tile import zxy_to_tileid, TileType, Compression

src, out = sys.argv[1], sys.argv[2]
name = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(src.rstrip('/'))
tiles = []
for z in os.listdir(src):
    if not z.isdigit(): continue
    for x in os.listdir(f'{src}/{z}'):
        for f in os.listdir(f'{src}/{z}/{x}'):
            if f.endswith('.webp'):
                tiles.append((int(z), int(x), int(f[:-5])))
zs = [t[0] for t in tiles]; minz, maxz = min(zs), max(zs)
top = [t for t in tiles if t[0] == maxz]
def lon(x, z): return x / 2**z * 360 - 180
def lat(y, z): return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 2**z))))
x0 = min(t[1] for t in top); x1 = max(t[1] for t in top) + 1
y0 = min(t[2] for t in top); y1 = max(t[2] for t in top) + 1
W, E, N, S = lon(x0, maxz), lon(x1, maxz), lat(y0, maxz), lat(y1, maxz)
ids = sorted((zxy_to_tileid(z, x, y), (z, x, y)) for z, x, y in tiles)
with write(out) as w:
    for tid, (z, x, y) in ids:
        with open(f'{src}/{z}/{x}/{y}.webp', 'rb') as fh:
            w.write_tile(tid, fh.read())
    h = {'tile_type': TileType.WEBP, 'tile_compression': Compression.NONE,
         'min_zoom': minz, 'max_zoom': maxz,
         'min_lon_e7': int(W * 1e7), 'min_lat_e7': int(S * 1e7),
         'max_lon_e7': int(E * 1e7), 'max_lat_e7': int(N * 1e7),
         'center_zoom': minz + 2, 'center_lon_e7': int((W + E) / 2 * 1e7), 'center_lat_e7': int((S + N) / 2 * 1e7)}
    w.finalize(h, {'name': name, 'format': 'webp', 'attribution': 'OCUL Historical Topographic Map Digitization Project (public domain)'})
print(name, len(tiles), 'tiles', os.path.getsize(out), 'bytes', f'{S:.4f},{W:.4f},{N:.4f},{E:.4f}')
