# cornerline.py <qa dir> <id>... : check each found corner really sits where two frame lines meet.
# Uses the QA crops (240x240, corner at the centre). From the corner, follow the direction to each neighbouring
# corner for 100 px: a real frame line is dark along nearly all of it (within 8 px sideways). Prints: id worst% verdict
import sys, json, math
import numpy as np
from PIL import Image
def arm(g, u, paper):
    hits = 0; N = 0
    for t in range(6, 106, 2):
        N += 1; cx, cy = 120 + u[0] * t, 120 + u[1] * t
        best = 255
        for s in range(-8, 9):          # allow 8 px sideways (corners are found at half resolution)
            x, y = int(round(cx - u[1] * s)), int(round(cy + u[0] * s))
            if 0 <= x < 240 and 0 <= y < 240: best = min(best, g[y, x])
        hits += best < paper - 60
    return hits / N
def check(qa, i):
    c = json.load(open(f'{qa}/{i}.corners.json'))['corners']
    im = np.asarray(Image.open(f'{qa}/{i}.jpg').convert('L'), dtype=np.float32)
    nb = {'tl': ('tr', 'bl'), 'tr': ('tl', 'br'), 'bl': ('br', 'tl'), 'br': ('bl', 'tr')}
    worst = 1
    for k, key in enumerate(('tl', 'tr', 'bl', 'br')):
        g = im[:, k * 240:(k + 1) * 240]
        g2 = g.copy(); g2[117:124, :] = 255; g2[:, 117:124] = 255   # ignore the red crosshair the QA image draws
        paper = np.percentile(g2, 80)
        for o in nb[key]:
            d = (c[o][0] - c[key][0], c[o][1] - c[key][1]); n = math.hypot(*d); u = (d[0] / n, d[1] / n)
            gg = g.copy(); worst = min(worst, arm(gg, u, paper))
    return worst
if __name__ == '__main__':
    qa = sys.argv[1]
    for i in sys.argv[2:]:
        w = check(qa, i); print(i, f'{w*100:.0f}', 'ok' if w >= 0.8 else 'BAD')
