"""delivery_props -- example subject for the shot kit: a floating diorama island with a road,
a batch plant, a building site with a tower crane, scattered trees and rocks, mixer trucks
and a glowing check badge. Copy and change it for your own subject; dvkit stays generic.

Call palette() first; every other prop takes its materials from it.
"""
import math
import random

import bpy

from dvkit import beam, box, cone, cyl, empty, finish, key, light, mat, rgb, world

RED, TEAL, GREEN = '#e8562a', '#2dd4bf', '#22c55e'
SX, PX = 17.5, -17.5
M = {}


def palette():
    M.update(
        soil=mat('soil', '#8a5a3a', 0.95), soil2=mat('soil2', '#6e4630', 0.95), grass=mat('grass', '#74b84a', 0.9),
        asphalt=mat('asphalt', '#3a3d44', 0.75), paint=mat('paint', '#f2f2ee', 0.6), concrete=mat('concrete', '#c4c6c8', 0.8),
        wall=mat('wall', '#dfe2e5', 0.6), steel=mat('steel', '#c3cad3', 0.4, 0.35), silo=mat('silo', '#d9dcdf', 0.45, 0.15),
        dark=mat('dark', '#1b1d22', 0.6), rubber=mat('rubber', '#141416', 0.8), glass=mat('glass', '#0d1622', 0.05, coat=1.0),
        lamp=mat('lamp', '#fff4d6', 0.3, emit=6.0), orange=mat('orange', '#f08a24', 0.5), yellow=mat('yellow', '#f2b705', 0.45),
        leaf=mat('leaf', '#5aa847', 0.85), leaf2=mat('leaf2', '#4a963f', 0.85), trunk=mat('trunk', '#6b4a34', 0.9),
        drum=mat('drum', '#e9ecef', 0.35, coat=0.6), rock=mat('rock', '#a39888', 0.9), dirt=mat('dirt', '#a77d55', 0.95),
        sand=mat('sand', '#c9a36b', 0.95), tuft=mat('tuft', '#3f8f36', 0.9), rim=mat('rim', TEAL, 0.4, emit=2.5),
        glow=mat('glow', GREEN, 0.3, emit=7.0), badge=mat('badge', '#0f3d24', 0.25, coat=1.0),
    )
    return M


def stage():
    world('#171b26')
    light('SUN', (0, 0, 30), (48, 0, 32), 3.6, '#ffe8cc', math.radians(6))
    light('SUN', (0, 0, 30), (70, 0, 200), 1.6, '#8fb7ff', math.radians(10))
    light('AREA', (0, -34, 26), (52, 0, 0), 9000, '#cfe0ff', 30)


def _edge(a):
    return 1 + 0.045 * math.sin(3 * a + 1.1) + 0.03 * math.sin(5 * a + 2.3) + 0.02 * math.sin(9 * a + 0.4)


def _slab(r, depth, z, m, bottom=1.0, verts=36):
    ob = cyl(r, depth, (0, 0, z), m, verts=verts, bevel=0)
    for v in ob.data.vertices:
        k = _edge(math.atan2(v.co.y, v.co.x)) * (bottom if v.co.z < 0 else 1)
        v.co.x, v.co.y = v.co.x * k, v.co.y * k
    ob.scale = (1, 0.62, 1)
    ob.data.shade_flat()
    return ob


def _rock(loc, r, m, sz=0.6):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r, location=loc,
                                          rotation=(random.uniform(0, 3), random.uniform(0, 3), random.uniform(0, 3)))
    ob = bpy.context.object
    ob.scale = (random.uniform(0.8, 1.3), random.uniform(0.8, 1.2), sz)
    ob.data.materials.append(m)
    return ob


def _tuft(x, y):
    for k in range(3):
        a = k * 2.1 + random.uniform(0, 0.5)
        cone(0.09, 0.0, random.uniform(0.35, 0.55), (x + 0.12 * math.cos(a), y + 0.12 * math.sin(a), 0.2), M['tuft'],
             rot=(0.25 * math.sin(a), 0.25 * math.cos(a), 0), verts=5)


def island():
    random.seed(7)
    _slab(24, 2.6, -1.45, M['soil'], bottom=0.93)
    _slab(24.15, 0.32, -0.15, M['grass'])
    for k in range(34):
        a = k / 34 * 2 * math.pi + random.uniform(-0.05, 0.05)
        rr = 24 * _edge(a) * random.uniform(0.955, 0.985)
        if math.sin(a) < 0.2:
            _rock((rr * math.cos(a), 0.62 * rr * math.sin(a), random.uniform(-2.2, -0.8)), random.uniform(0.25, 0.5), M['soil2'], 0.5)


def road():
    box((25, 8.4, 0.12), (0, 0, 0.06), M['asphalt'], 0.04)
    for x in [i * 2.6 - 10.4 for i in range(9)]:
        box((1.3, 0.16, 0.02), (x, 0, 0.13), M['paint'], 0)
    for y in (-4.05, 4.05):
        box((25, 0.12, 0.02), (0, y, 0.13), M['paint'], 0)


def plant():
    box((10, 9.5, 0.18), (PX + 0.5, 0.3, 0.09), M['concrete'], 0.05)
    box((5.0, 5.4, 3.8), (PX + 0.8, -1.6, 1.9), M['wall'], 0.08)
    for s in (-1, 1):
        box((3.1, 6.2, 0.22), (PX + 0.8 + s * 1.3, -1.6, 4.55), M['orange'], 0.05, rot=(0, math.radians(s * 32), 0))
    box((0.12, 1.8, 0.6), (PX + 3.31, -2.4, 2.9), M['glass'], 0.02)
    box((0.12, 1.6, 2.3), (PX + 3.31, -0.2, 1.15), M['dark'], 0.02)
    for i, sy in enumerate((2.2, 4.9)):
        sx = PX - 1.2 + i * 0.6
        cyl(1.3, 5.6, (sx, sy, 6.3), M['silo'], verts=24, bevel=0.03)
        cone(1.3, 0.35, 1.5, (sx, sy, 2.75), M['silo'], rot=(math.pi, 0, 0), verts=24)
        cone(1.3, 1.0, 0.4, (sx, sy, 9.3), M['silo'], verts=24)
        bpy.ops.mesh.primitive_torus_add(major_radius=1.38, minor_radius=0.05, location=(sx, sy, 9.9))
        bpy.context.object.data.materials.append(M['dark'])
        for k in range(8):
            ring = (sx + 1.38 * math.cos(k * math.pi / 4), sy + 1.38 * math.sin(k * math.pi / 4))
            beam((*ring, 9.5), (*ring, 9.9), 0.05, M['dark'])
        for z in (4.6, 6.3, 8.0):
            cyl(1.34, 0.1, (sx, sy, z), M['steel'], verts=24, bevel=0)
        for dx, dy in ((-0.9, -0.9), (0.9, -0.9), (-0.9, 0.9), (0.9, 0.9)):
            beam((sx + dx, sy + dy, 0.1), (sx + dx * 0.9, sy + dy * 0.9, 3.6), 0.14, M['steel'])
        beam((sx, sy, 2.0), (PX + 2.2, 0.6, 3.4), 0.3, M['orange'])
    box((3.4, 3.0, 0.9), (PX + 4.4, 3.3, 0.45), M['concrete'], 0.05)
    box((3.0, 2.6, 0.5), (PX + 4.4, 3.3, 0.7), M['sand'], 0.2)
    beam((PX + 3.0, -0.4, 2.6), (PX + 4.6, 2.4, 1.0), 0.35, M['orange'])
    box((0.5, 0.5, 0.5), (PX + 3.8, -4.4, 0.43), M['leaf2'], 0.05)


def building_with_crane():
    """Returns the crane's jib, an empty to key with key(jib, frame, rz=...)."""
    box((9.6, 10, 0.12), (SX, 0.3, 0.07), M['dirt'], 0.04)
    box((8.5, 9, 0.35), (SX + 0.4, 0.6, 0.18), M['concrete'], 0.06)
    for fl in range(3):
        z0 = 0.35 + fl * 2.3
        for cx in (-3.6, -1.2, 1.2, 3.6):
            for cy in (-3.4, 0.4, 4.2):
                box((0.42, 0.42, 2.1), (SX + 0.4 + cx, cy, z0 + 1.05), M['concrete'], 0.03)
        box((8.0, 8.6, 0.25), (SX + 0.4, 0.4, z0 + 2.2), M['concrete'], 0.04)
    for cx in (-3.6, -1.2, 1.2, 3.6):
        for cy in (-3.4, 0.4, 4.2):
            box((0.36, 0.36, 1.3), (SX + 0.4 + cx, cy, 7.6), M['concrete'], 0.03)

    cx, cy, h = SX - 6.2, 5.6, 10.0
    box((1.8, 1.8, 0.4), (cx, cy, 0.2), M['concrete'], 0.04)
    c = [(-0.45, -0.45), (0.45, -0.45), (0.45, 0.45), (-0.45, 0.45)]
    for dx, dy in c:
        beam((cx + dx, cy + dy, 0.3), (cx + dx, cy + dy, h), 0.12, M['yellow'])
    n = 9
    for k in range(n):
        z0, z1 = 0.3 + k * (h - 0.3) / n, 0.3 + (k + 1) * (h - 0.3) / n
        for j in range(4):
            (ax, ay), (bx, by) = c[j], c[(j + 1) % 4]
            beam((cx + ax, cy + ay, z0), (cx + bx, cy + by, z1), 0.06, M['yellow'])
            beam((cx + ax, cy + ay, z1), (cx + bx, cy + by, z1), 0.06, M['yellow'])
    box((1.3, 1.3, 1.0), (cx, cy, h + 0.5), M['yellow'], 0.04)
    box((0.8, 0.9, 0.7), (cx + 0.9, cy - 0.4, h + 0.35), M['glass'], 0.04)
    jib = empty('jib', (cx, cy, h + 1.2))
    L, R = 8.5, 3.2
    for y in (-0.3, 0.3):
        beam((-R, y, 0), (L, y, 0), 0.09, M['yellow'], jib)
    beam((-R, 0, 0.8), (L, 0, 0.8), 0.08, M['yellow'], jib)
    for k in range(15):
        x0, x1 = -R + k * (L + R) / 15, -R + (k + 1) * (L + R) / 15
        for y in (-0.3, 0.3):
            beam((x0, y, 0), (x1, 0, 0.8), 0.05, M['yellow'], jib)
    beam((0, 0, 1.0), (0, 0, 2.6), 0.14, M['yellow'], jib)
    beam((0, 0, 2.6), (L * 0.75, 0, 0.8), 0.04, M['dark'], jib)
    beam((0, 0, 2.6), (-R, 0, 0.8), 0.04, M['dark'], jib)
    box((1.6, 1.0, 1.0), (-R + 0.6, 0, -0.3), M['concrete'], 0.05, parent=jib)
    box((0.5, 0.7, 0.3), (L * 0.7, 0, -0.15), M['dark'], 0.02, parent=jib)
    beam((L * 0.7, 0, -0.2), (L * 0.7, 0, -4.4), 0.04, M['dark'], jib)
    box((1.0, 1.0, 0.6), (L * 0.7, 0, -4.7), M['concrete'], 0.04, parent=jib)
    for (ox, oy) in ((-4.6, -4.9), (-2.4, -4.9), (0.0, -4.9), (-5.4, -2.0), (-5.4, 2.0)):
        cone(0.3, 0.03, 0.75, (SX + ox, oy, 0.5), M['orange'], verts=12)
        cyl(0.2, 0.12, (SX + ox, oy, 0.4), M['paint'], verts=12, bevel=0)
    return jib


def scatter(seed: int):
    random.seed(seed)
    spots = []

    def free(x, y, gap):
        return not (abs(y) < 5.2 or (abs(x) > 12 and abs(y) < 8) or (9 < x < 19.5 and -10 < y < -4)
                    or any((x - u) ** 2 + (y - v) ** 2 < gap for u, v in spots))

    while len(spots) < 9:
        a, r = random.uniform(0, 2 * math.pi), random.uniform(0.55, 0.9)
        x, y = 24 * r * math.cos(a), 24 * 0.62 * r * math.sin(a)
        if free(x, y, 9):
            spots.append((x, y))
    for x, y in spots:
        s = random.uniform(0.8, 1.25)
        cyl(0.16 * s, 1.4 * s, (x, y, 0.7 * s), M['trunk'], verts=6, bevel=0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.05 * s, location=(x, y, 2.1 * s))
        finish(bpy.context.object, M[random.choice(('leaf', 'leaf2'))], 0, None)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.7 * s, location=(x + 0.4 * s, y - 0.3 * s, 1.6 * s))
        finish(bpy.context.object, M['leaf'], 0, None)
    k = 0
    while k < 36:
        a, r = random.uniform(0, 2 * math.pi), random.uniform(0.3, 0.95)
        x, y = 24 * r * math.cos(a), 24 * 0.62 * r * math.sin(a)
        if not free(x, y, 2):
            continue
        k += 1
        if k % 3 == 0:
            _rock((x, y, 0.05), random.uniform(0.25, 0.45), M['rock'])
        elif k % 3 == 1:
            _tuft(x, y)
        else:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.45, location=(x, y, 0.15))
            bpy.context.object.scale = (1.1, 1, 0.7)
            finish(bpy.context.object, M['leaf2'], 0, None)


def truck(name, color, cab=None):
    """Returns root (key its route and scale), spin (the drum, for spin_drum) and wheels (for route)."""
    body = mat('body_' + name, color, 0.28, coat=1.0)
    cabm = mat('cab_' + name, cab, 0.28, coat=1.0) if cab else body
    root = empty(name)
    box((6.6, 2.3, 0.45), (0, 0, 1.0), M['dark'], 0.05, root)
    box((2.0, 2.5, 2.1), (2.35, 0, 2.2), cabm, 0.18, root)
    box((0.1, 2.1, 0.95), (3.36, 0, 2.6), M['glass'], 0.03, root)
    box((1.1, 2.54, 0.75), (2.35, 0, 2.65), M['glass'], 0.03, root)
    box((0.3, 2.6, 0.45), (3.45, 0, 1.0), M['steel'], 0.05, root)
    for y in (-0.9, 0.9):
        box((0.06, 0.4, 0.22), (3.62, y, 1.35), M['lamp'], 0.02, root)
    box((0.6, 1.6, 0.7), (0.75, 0, 1.55), cabm, 0.05, root)
    box((0.8, 1.2, 0.18), (-3.6, 0, 1.95), M['steel'], 0.03, root, rot=(0, math.radians(25), 0))
    cyl(0.35, 1.0, (0.3, -1.25, 0.95), M['steel'], rot=(0, math.pi / 2, 0), parent=root, verts=24)
    tilt = empty(name + '_tilt', (-1.0, 0, 2.55), (0, math.radians(-12), 0), root)
    spin = empty(name + '_spin', parent=tilt)
    cyl(1.2, 2.3, (0, 0, 0), M['drum'], rot=(0, math.pi / 2, 0), parent=spin, verts=64, bevel=0)
    cone(1.2, 0.5, 1.2, (1.75, 0, 0), M['drum'], rot=(0, math.pi / 2, 0), parent=spin, verts=64)
    cone(1.2, 0.7, 0.8, (-1.55, 0, 0), M['drum'], rot=(0, -math.pi / 2, 0), parent=spin, verts=64)
    for i in range(64):
        a = i * 4 * math.pi / 64
        x = -1.5 + i * 3.0 / 64
        rr = 1.22 if abs(x) < 1.15 else 1.22 - (abs(x) - 1.15) * 0.6
        box((0.16, 0.36, 0.05), (x, rr * math.cos(a), rr * math.sin(a)), body, 0, spin, rot=(a + math.pi / 2, 0, 0))
    wheels = []
    for x in (2.3, -1.0, -2.3):
        for y in (-1.15, 1.15):
            w = empty(name + '_w', (x, y, 0.58), parent=root)
            cyl(0.58, 0.46, (0, 0, 0), M['rubber'], rot=(math.pi / 2, 0, 0), parent=w, verts=40, bevel=0.06)
            cyl(0.3, 0.48, (0, 0, 0), M['steel'], rot=(math.pi / 2, 0, 0), parent=w, verts=24, bevel=0.02)
            for k in range(4):
                a = k * math.pi / 2
                box((0.09, 0.5, 0.09), (0.18 * math.cos(a), 0, 0.18 * math.sin(a)), M['dark'], 0, w)
            wheels.append(w)
    return root, spin, wheels


def spin_drum(spin, f0, f1, turns):
    prefs = bpy.context.preferences.edit
    old, prefs.keyframe_new_interpolation_type = prefs.keyframe_new_interpolation_type, 'LINEAR'
    spin.rotation_euler.x = 0
    spin.keyframe_insert('rotation_euler', index=0, frame=f0)
    spin.rotation_euler.x = -turns * 2 * math.pi
    spin.keyframe_insert('rotation_euler', index=0, frame=f1)
    prefs.keyframe_new_interpolation_type = old


def badge():
    """A green check disc over the building site, hidden (scale 0). Returns the disc and its glow light."""
    b = empty('badge', (SX, -1.0, 9.2), (math.radians(8), 0, math.radians(-7)))
    cyl(1.5, 0.28, (0, 0, 0), M['badge'], rot=(math.pi / 2, 0, 0), parent=b, verts=64, bevel=0.06)
    cyl(1.62, 0.2, (0, 0.02, 0), M['glow'], rot=(math.pi / 2, 0, 0), parent=b, verts=64, bevel=0.03)
    box((0.62, 0.2, 0.26), (-0.42, -0.2, -0.12), M['glow'], 0.05, b, rot=(0, math.radians(45), 0))
    box((1.25, 0.2, 0.26), (0.28, -0.2, 0.12), M['glow'], 0.05, b, rot=(0, math.radians(-50), 0))
    bl = bpy.data.lights.new('badge_glow', 'POINT')
    bl.color, bl.shadow_soft_size, bl.energy = rgb(GREEN)[:3], 1.0, 0
    blo = bpy.data.objects.new('badge_glow', bl)
    bpy.context.scene.collection.objects.link(blo)
    blo.parent, blo.location = b, (0, -1.5, 0)
    key(b, 1, s=0)
    return b, bl
