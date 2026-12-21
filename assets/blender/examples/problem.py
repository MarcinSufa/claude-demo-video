"""Example shot: two red trucks drive in and vanish, one teal truck takes their place and leaves.

Motion is written on the reference 240-frame timeline and scaled by at() to the scene's length.
"""
import math

import dvkit as k
import delivery_props as d

args = k.parse_args()
end = args.frames or 240
k.reset(30, end)


def at(frame):
    return max(1, min(end, round(frame * end / 240)))


d.palette()
d.stage()
d.island()
d.road()
d.plant()
jib = d.building_with_crane()
k.key(jib, 1, rz=math.radians(-35))
k.key(jib, end, rz=math.radians(5))
d.scatter(7)

START, ARRIVE, LA, LB = -10.5, 8.6, -2.3, 2.3
a, a_spin, a_w = d.truck('red_a', d.RED)
k.route(a, a_w, [(at(14), START, LA, 0), (at(92), ARRIVE, LA, 0)])
b, b_spin, b_w = d.truck('red_b', d.RED)
k.route(b, b_w, [(at(22), START, LB, 0), (at(100), ARRIVE, LB, 0)])
for t, sp, f in ((a, a_spin, 104), (b, b_spin, 108)):
    k.key(t, 1, s=1)
    k.key(t, at(f), s=1)
    k.key(t, at(f + 7), s=1.08)
    k.key(t, at(f + 14), s=0)
    d.spin_drum(sp, 1, at(120), 3)

c, c_spin, c_w = d.truck('teal', d.TEAL)
k.key(c, 1, s=0)
k.key(c, at(124), s=0)
k.key(c, at(132), s=1.12)
k.key(c, at(137), s=1)
turn = [(at(190 + i * 3), ARRIVE + 2.3 * math.sin(i * math.pi / 6), -2.3 * math.cos(i * math.pi / 6), i * math.pi / 6)
        for i in range(1, 7)]
k.route(c, c_w, [(at(124), START, LA, 0), (at(140), START, LA, 0), (at(182), ARRIVE, LA, 0), (at(190), ARRIVE, LA, 0)]
        + turn + [(at(238), START, LB, math.pi)])
d.spin_drum(c_spin, 1, end, 6)

note = k.label("Two loads for one order", (-3, 0, 9.5), size=2)
k.key(note, 1, s=0)
k.key(note, at(96), s=0)
k.key(note, at(110), s=1)

k.orbit_camera((0, 0, 2.2), (0, -46, 29), 36, -7, 7, end)
k.render(args, end)
