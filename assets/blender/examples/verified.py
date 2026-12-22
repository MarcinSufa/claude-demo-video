"""Example shot: the road edges glow green, one truck drives in, a check badge pops up, the camera pushes in.

Motion is written on the reference 100-frame timeline and scaled by at() to the scene's length.
"""
import math

import dvkit as k
import delivery_props as d

args = k.parse_args()
end = args.frames or 100
k.reset(30, end)


def at(frame):
    return max(1, min(end, round(frame * end / 100)))


d.palette()
d.stage()
d.island()
d.road()
d.plant()
jib = d.building_with_crane()
k.key(jib, 1, rz=math.radians(-35))
k.key(jib, end, rz=math.radians(5))
d.scatter(7)
for y in (-4.3, 4.3):
    k.box((25, 0.16, 0.05), (0, y, 0.1), d.M['glow'], 0)

START, ARRIVE, LA = -10.5, 7.6, -2.3
ARR_F = at(62)
t, t_spin, t_w = d.truck('one', '#f08a24', cab='#f2f3f5')
k.route(t, t_w, [(1, START, LA, 0), (ARR_F, ARRIVE, LA, 0)])
d.spin_drum(t_spin, 1, end, 3)

badge, glow = d.badge()
k.key(badge, ARR_F, s=0)
k.key(badge, at(69), s=1.18)
k.key(badge, at(74), s=1)
for f, e in ((1, 0), (ARR_F, 0), (at(70), 1500), (end, 1200)):
    glow.energy = e
    glow.keyframe_insert('energy', frame=f)
for f in range(at(74), end + 1, 4):
    badge.location.z = 9.2 + 0.25 * math.sin((f - at(74)) / 30 * 2 * math.pi * 0.7)
    badge.keyframe_insert('location', index=2, frame=f)

cam, aim = k.orbit_camera((0, 0, 2.2), (0, -46, 29), 36, -3, 3, end)
cam.data.keyframe_insert('lens', frame=1)
aim.keyframe_insert('location', frame=1)
cam.data.lens = 46
cam.data.keyframe_insert('lens', frame=end)
aim.location = (6, -1.5, 2.6)
aim.keyframe_insert('location', frame=end)
k.render(args, end)
