# upload.py <workdir> : send the regions build.py kept on disk to the R2 bucket oldground-maps as y1954/<name>.pmtiles.
import glob, os, sys
sys.argv = [sys.argv[0], sys.argv[1], '--no-upload']
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build.py')).read().split('fp_f =')[0]
exec(src)
for f in sorted(glob.glob(f'{W}/regions/9-*.pmtiles')):
    key = f'{PREFIX}/{os.path.basename(f)}'; print('upload', key, put(key, f), flush=True)
