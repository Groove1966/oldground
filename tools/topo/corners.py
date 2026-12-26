"""Find the neatline corners of a scanned NTS topo sheet.
From each image edge inward: skip the outer frame group, cross the label gap, and take the
first strong line group after it (the neatline). Corner = intersection of fitted edge lines."""
import sys, json, numpy as np
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
DS = 2  # work at half size

def strong_positions(dark, axis, seg_slices, thresh=0.55):
    """For each segment, return sorted positions (rows if axis=0) where the line is strongly dark."""
    out = []
    for sl in seg_slices:
        part = dark[:, sl] if axis == 0 else dark[sl, :].T
        frac = part.mean(axis=1)
        out.append(np.where(frac > thresh)[0])
    return out

def groups(pos, gap=6):
    if len(pos) == 0: return []
    g = [[pos[0]]]
    for p in pos[1:]:
        if p - g[-1][-1] <= gap: g[-1].append(p)
        else: g.append([p])
    return [(min(x), max(x)) for x in g]

def edge_line(dark, side):  # returns candidate lines, innermost first
    H, W = dark.shape
    horiz = side in ('top', 'bottom')
    L = W if horiz else H
    n = 14
    cuts = np.linspace(0.2 * L, 0.8 * L, n + 1).astype(int)
    cand = []  # (position measured inward from the edge, segment index)
    for i in range(n):
        sl = slice(cuts[i], cuts[i + 1])
        part = dark[:, sl] if horiz else dark[sl, :].T   # here 'dark' is the grey image
        prof = part.mean(axis=1); N = len(prof)
        band = int(0.22 * N)
        f = prof[:band] if side in ('top', 'left') else prof[::-1][:band]
        base = np.percentile(f, 75)          # paper colour
        for a, b in groups(np.where(f < base - 45)[0], gap=3):
            cand.append(((a + b) / 2.0, i))
    if not cand: raise RuntimeError(side + ': no lines')
    cand.sort()
    # cluster positions; keep only lines that run across most of the sheet
    clusters = [[cand[0]]]
    for c in cand[1:]:
        if c[0] - clusters[-1][-1][0] <= 4: clusters[-1].append(c)
        else: clusters.append([c])
    full = [cl for cl in clusters if len({i for _, i in cl}) >= 12]
    if not full: raise RuntimeError(f'{side}: no full-width lines')
    grps = [[full[0]]]
    for cl in full[1:]:
        if min(p for p, _ in cl) - max(p for p, _ in grps[-1][-1]) <= 40 // DS: grps[-1].append(cl)
        else: grps.append([cl])
    out = []
    for gi, gp in enumerate(grps):
        mem = [c for cl in gp for c in cl]
        pts = []
        for i in range(n):
            ps = [p for p, j in mem if j == i]
            if not ps: continue
            c = (min(ps) + max(ps)) / 2.0
            if side in ('bottom', 'right'): c = (H if horiz else W) - 1 - c
            pts.append(((cuts[i] + cuts[i + 1]) / 2.0, c))
        if len(pts) < 8: continue
        pts = np.array(pts)
        med = np.median(pts[:, 1]); keep = np.abs(pts[:, 1] - med) < 15
        if keep.sum() < 8: continue
        a_, b_ = np.polyfit(pts[keep, 0], pts[keep, 1], 1)
        resid = np.abs(np.polyval([a_, b_], pts[keep, 0]) - pts[keep, 1]).max()
        out.append((a_, b_, int(keep.sum()), float(resid)))
    if not out: raise RuntimeError(f'{side}: no usable lines')
    return out[::-1]   # innermost first

def intersect(h, v):
    # h: y = a1 x + b1 ; v: x = a2 y + b2
    a1, b1 = h[:2]; a2, b2 = v[:2]
    y = (a1 * b2 + b1) / (1 - a1 * a2); x = a2 * y + b2
    return x, y

def find(path, viz=None, expect=None):
    im = Image.open(path).convert('L')
    W0, H0 = im.size
    small = im.resize((W0 // DS, H0 // DS), Image.BILINEAR)
    g = np.asarray(small, dtype=np.float32)
    dark = g
    cands = {s: edge_line(dark, s) for s in ('top', 'bottom', 'left', 'right')}
    best = None
    import itertools
    for it in itertools.product(*[range(len(cands[s])) for s in ('top', 'bottom', 'left', 'right')]):
        L = {s: cands[s][k] for s, k in zip(('top', 'bottom', 'left', 'right'), it)}
        tl = intersect(L['top'], L['left']); tr = intersect(L['top'], L['right'])
        bl = intersect(L['bottom'], L['left']); br = intersect(L['bottom'], L['right'])
        w = ((tr[0] - tl[0]) + (br[0] - bl[0])) / 2; h = ((bl[1] - tl[1]) + (br[1] - tr[1])) / 2
        if w <= 0 or h <= 0: continue
        err = abs(h / w / expect - 1) if expect else 0
        score = err + 0.002 * sum(it)          # small preference for innermost lines
        if best is None or score < best[0]: best = (score, err, L, (tl, tr, bl, br), it)
    if best is None: raise RuntimeError('no valid rectangle')
    _, err, lines, (tl, tr, bl, br), pick = best
    corners = {k: (v[0] * DS, v[1] * DS) for k, v in dict(tl=tl, tr=tr, bl=bl, br=br).items()}
    q = {s: dict(n=lines[s][2], resid_px=round(lines[s][3] * DS, 1)) for s in lines}
    q['shape_err_pct'] = round(err * 100, 2); q['pick'] = list(pick)
    if viz:
        v = Image.open(path).convert('RGB'); v.thumbnail((1400, 1400)); s = v.size[0] / W0
        d = ImageDraw.Draw(v)
        P = [corners[k] for k in ('tl', 'tr', 'br', 'bl')]
        d.line([(x * s, y * s) for x, y in P + [P[0]]], fill=(255, 0, 0), width=2)
        for x, y in P: d.ellipse([x * s - 6, y * s - 6, x * s + 6, y * s + 6], outline=(255, 0, 0), width=2)
        v.save(viz)
    return dict(size=[W0, H0], corners=corners, quality=q)

if __name__ == '__main__':
    # usage: corners.py image.jpg [viz.jpg] [expected_h_over_w]
    r = find(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != '-' else None, float(sys.argv[3]) if len(sys.argv) > 3 else None)
    if r['quality']['shape_err_pct'] > 0.8:
        print(json.dumps(r)); sys.stderr.write('SHAPE_CHECK_FAILED\n'); sys.exit(3)
    print(json.dumps(r))
