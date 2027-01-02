# rectcheck.py <corners.json>... : how close the found neatline corners are to a true rectangle.
# A real map frame is a rectangle (at most slightly rotated in the scanner), so opposite sides match in length and
# corners are square. A corner that locked onto a grid line or label breaks that. Prints: id len% angle° verdict
import sys, json, math
def check(c):
    tl, tr, bl, br = (c[k] for k in ('tl', 'tr', 'bl', 'br'))
    v = lambda a, b: (b[0] - a[0], b[1] - a[1]); n = lambda a: math.hypot(*a)
    top, bot, left, right = v(tl, tr), v(bl, br), v(tl, bl), v(tr, br)
    lp = max(abs(n(top) - n(bot)) / n(top), abs(n(left) - n(right)) / n(left)) * 100
    ang = lambda a, b: abs(90 - math.degrees(math.acos((a[0] * b[0] + a[1] * b[1]) / (n(a) * n(b)))))
    ad = max(ang(top, left), ang(top, right), ang(bot, left), ang(bot, right))
    return lp, ad
if __name__ == '__main__':
    for f in sys.argv[1:]:
        lp, ad = check(json.load(open(f))['corners'])
        print(f.split('/')[-1].replace('.corners.json', ''), f'{lp:.2f}', f'{ad:.3f}', 'ok' if lp < 1.2 and ad < 0.8 else 'BAD')
