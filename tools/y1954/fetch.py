# fetch.py <workdir> : download U of T's 1954 southern Ontario air photo sheets (jpg + world file), nearest to home first.
# Sheet codes come from <workdir>/codes.json (read from U of T's index pages). Resumable: finished sheets are skipped.
import json, math, os, sys, time, urllib.request, urllib.error
W = sys.argv[1]; os.makedirs(f'{W}/raw', exist_ok=True)
B = 'https://maps.library.utoronto.ca/datapub/Ontario/APS_1954/'
HOME = (43.85, -80.25)   # East Garafraxa
codes = json.load(open(f'{W}/codes.json'))
d = lambda c: math.hypot(int(c[:3]) / 10 + .05 - HOME[0], (int(c[4:]) / 10 + .05 - abs(HOME[1])) * .72)
for c in sorted(codes, key=d):
    jpg, jgw = f'{W}/raw/{c}.jpg', f'{W}/raw/{c}.jgw'
    jp2 = f'{W}/raw/{c}.jp2'   # some sheets have no world file: U of T's rectified JPEG 2000 copy (NAD83 UTM, georeferenced) is used instead
    if ((os.path.exists(jgw) and os.path.exists(jpg)) or os.path.exists(jp2)) or os.path.exists(f'{W}/raw/{c}.missing'): continue
    files = (('jgw', jgw), ('jpg', jpg))
    try:
        urllib.request.urlopen(B + c + '.jgw', timeout=180).read()
    except urllib.error.HTTPError as e:
        if e.code == 300:   # no plain world file: a rotated one (.jgwx), else the rectified JPEG 2000 copy
            try:
                urllib.request.urlopen(B + c + '.jgwx', timeout=180).read(); files = (('jgwx', jgw), ('jpg', jpg))
            except Exception:
                files = (('jp2.aux.xml', jp2 + '.aux.xml'), ('jp2', jp2))
    except Exception:
        pass
    for tries in range(4):
        try:
            for ext, out in files:
                data = urllib.request.urlopen(B + c + '.' + ext, timeout=180).read()
                if ext == 'jpg' and data[:2] != b'\xff\xd8': raise ValueError('not a jpeg')
                if ext == 'jp2' and data[4:8] != b'jP  ': raise ValueError('not a jpeg 2000')
                open(out + '.part', 'wb').write(data); os.replace(out + '.part', out)
            print(c, 'ok', flush=True); break
        except urllib.error.HTTPError as e:
            if e.code in (300, 404):   # U of T answers 300 for a file it doesn't have
                open(f'{W}/raw/{c}.missing', 'w').write(f'{ext} {e.code}\n'); print(c, 'missing', ext, flush=True); break
            print(c, 'retry', e, flush=True); time.sleep(20 * (tries + 1))
        except Exception as e:
            print(c, 'retry', e, flush=True); time.sleep(20 * (tries + 1))
    time.sleep(1)
print('all done', flush=True)
