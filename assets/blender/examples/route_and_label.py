"""Shows: motion scaled to the voice's length, wheels turned by route(), a label that faces a moving camera.

The timeline is written for 180 frames and at() scales it to --frames; the colour change, the turn and
the label share one moment, so they stay together at any length.
This is contract and timing, not a quality bar or a style to match; scenery is written per film.
"""
import math

import dvkit as k

args = k.parse_args()
end = args.frames or 180
k.reset(30, end)


def at(frame):
    return max(1, round(frame * end / 180))


GREY, ACCENT = '#c9ccd1', '#ff7a3d'
R, SPLIT, GAP, SPEED, BEND, TAIL = 0.8, 2.5, 4.5, 0.13, 5, 12
STEP = BEND * math.pi / 24
k.world('#4a4e55')
k.light('SUN', (0, 0, 10), (40, 0, 30), 3, '#ffffff', math.radians(6))
rail, hub = k.mat('rail', '#8b9097'), k.mat('hub', '#3a3d43')

branch = [(SPLIT + BEND * math.sin(a), -BEND * (1 - math.cos(a)), -a) for a in (i * math.pi / 24 for i in range(9))]
bx, by, ba = branch[-1]
branch.append((bx + TAIL * math.cos(ba), by + TAIL * math.sin(ba), ba))
straight = [(-30, 0, 0), (30, 0, 0)]
for line in (straight, branch):
    for (x0, y0, _), (x1, y1, _) in zip(line, line[1:]):
        k.beam((x0, y0, -0.08), (x1, y1, -0.08), 0.14, rail)

for i in range(5):
    m = k.mat(f'wheel_{i}', GREY, 0.35)
    root = k.empty(f'root_{i}')
    wheel = k.empty(f'wheel_{i}', (0, 0, R), parent=root)
    k.cyl(R, 0.7, (0, 0, 0), m, rot=(math.pi / 2, 0, 0), parent=wheel, bevel=0.08)
    for a in (0, math.pi / 2):
        k.box((1.1, 0.76, 0.16), (0, 0, 0), hub, 0.03, wheel, rot=(0, a, 0))
    x0 = -GAP * (i + 1)
    keys = [(1, x0, 0, 0), (end, x0 + SPEED * 179, 0, 0)]
    if i == 2:
        split = 1 + (SPLIT - x0) / SPEED
        keys[1:] = [(at(split + n * STEP / SPEED), *p) for n, p in enumerate(branch[:-1])]
        keys.append((at(split + (8 * STEP + TAIL) / SPEED), *branch[-1]))
        paint = m.node_tree.nodes['Principled BSDF'].inputs['Base Color']
        for frame, color in ((split - 8, GREY), (split, ACCENT)):
            paint.default_value = k.rgb(color)
            paint.keyframe_insert('default_value', frame=at(frame))
    with k.interpolation('LINEAR'):
        k.route(root, [wheel], keys, radius=R)

note = k.label("One takes the other way", (SPLIT, 0, 3.4), size=0.8)
k.pop(note, at(split), at(split + 14))
k.orbit_camera((3, -1.2, 0.9), (0, -19, 8), 30, -34, -14, end)
k.render(args, end)
