# mkcat.py : add the NRCan National Air Photo Library series (open data, OGL-Canada) to the app's topos.json as kind "photo".
# Reads NRCan's STAC catalogue for the napl-* collections in Ontario; marks an item ready ("r":1) once build.sh has published it
# (listed in catalogue.json's "ready" or the build folder's done.txt). Rerun after each build.
import json, os, urllib.request
ROOT = os.path.join(os.path.dirname(__file__), '..', '..'); CAT = os.path.join(os.path.dirname(__file__), 'catalogue.json')
DONE = '/tmp/claude-0/s/786938536169/scratchpad/napl/done.txt'
SERIES = {'napl-markham': 'Markham', 'napl-ottawa': 'Ottawa'}     # the Ontario series NRCan has published so far
c = json.load(open(CAT)) if os.path.exists(CAT) else {'ready': []}
ready = set(c['ready']) | ({l.strip() for l in open(DONE) if l.strip()} if os.path.exists(DONE) else set())
items = []
for col, town in SERIES.items():
    with urllib.request.urlopen(f'https://datacube.services.geo.ca/stac/api/collections/{col}/items?limit=100') as r:
        for f in json.load(r)['features']:
            w, s, e, n = f['bbox']; y = int(f['properties']['datetime'][:4])
            items.append({'id': f['id'], 't': town, 'y': y, 'sc': 0, 'k': 'photo', 'mz': 17, 'b': [round(s, 4), round(w, 4), round(n, 4), round(e, 4)], **({'r': 1} if f['id'] in ready else {})})
json.dump({'ready': sorted(ready), 'items': items}, open(CAT, 'w'), indent=1)
p = os.path.join(ROOT, 'topos.json'); d = json.load(open(p))
d['maps'] = [m for m in d['maps'] if m.get('k') != 'photo'] + items
d['maps'].sort(key=lambda m: (m['t'], m['y']))
json.dump(d, open(p, 'w'), separators=(',', ':'))
print(len(items), 'air photo years,', sum('r' in m for m in items), 'ready')
