"""dvkit -- optional helpers for a Blender shot script: materials, primitives, keys, camera, render.

A shot script runs as `blender -b -P shot.py -- <out_dir> --pct N --samples N [--frames N] [--still 15,30]`
(render-blender.py builds that line and puts this folder and the shot's own folder on sys.path):

    import dvkit as k
    args = k.parse_args()
    end = args.frames or 120
    k.reset(30, end)
    ... build and key the scene at fractions of end ...
    k.orbit_camera((0, 0, 2), (0, -40, 25), 36, -5, 5, end)
    k.render(args, end)

A shot needs none of this: any script that keeps the contract works, see examples/plain_bpy.py.
Every look setting here is a default to replace, and plain bpy mixes in freely. Whatever else the
shot sets on the scene (motion blur, denoising, compositing, depth of field) render() does not touch.
Props and scenery are written per film, beside the shot, never here.
"""
import argparse
import contextlib
import math
import os
import sys

import bpy
from mathutils import Vector


def parse_args(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="shot")
    ap.add_argument("out", nargs="?", default="render")
    ap.add_argument("--frames", type=int)
    ap.add_argument("--pct", type=int, default=100)
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--still", type=lambda s: [int(f) for f in s.split(",")])
    args = ap.parse_args(argv)
    args.out = os.path.abspath(args.out)
    return args


def reset(fps: int, end: int):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    sc = bpy.context.scene
    sc.render.fps, sc.frame_start, sc.frame_end = fps, 1, end


def rgb(h, a=1.0):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (a,)


MATS = {}


def mat(name, color, rough=0.5, metal=0.0, emit=0.0, coat=0.0, coat_rough=0.08, inputs=None):
    """inputs: any other Principled BSDF input by name, for example {'Transmission Weight': 1.0}."""
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = rgb(color)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    if coat:
        p.inputs['Coat Weight'].default_value = coat
        p.inputs['Coat Roughness'].default_value = coat_rough
    if emit:
        p.inputs['Emission Color'].default_value = rgb(color)
        p.inputs['Emission Strength'].default_value = emit
    for socket, value in (inputs or {}).items():
        p.inputs[socket].default_value = value
    MATS[name] = m
    return m


def finish(ob, m, bevel, parent, segments=3):
    ob.data.materials.append(m)
    if bevel:
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        b = ob.modifiers.new('bevel', 'BEVEL')
        b.width, b.segments, b.limit_method, b.harden_normals = bevel, segments, 'ANGLE', True
        ob.data.shade_smooth()
    if parent:
        ob.parent = parent
    return ob


def box(size, loc, m, bevel=0.06, parent=None, rot=(0, 0, 0), segments=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    ob = bpy.context.object
    ob.scale = size
    return finish(ob, m, bevel, parent, segments)


def cyl(r, depth, loc, m, rot=(0, 0, 0), parent=None, verts=48, bevel=0.04, segments=2):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    ob = bpy.context.object
    finish(ob, m, 0, parent)
    if bevel:
        b = ob.modifiers.new('bevel', 'BEVEL')
        b.width, b.segments, b.limit_method, b.harden_normals = bevel, segments, 'ANGLE', True
        ob.data.shade_smooth()
    return ob


def cone(r1, r2, depth, loc, m, rot=(0, 0, 0), parent=None, verts=48, smooth=True):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    ob = bpy.context.object
    finish(ob, m, 0, parent)
    if smooth:
        ob.data.shade_smooth()
    return ob


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.location, e.rotation_euler = loc, rot
    e.parent = parent
    return e


def beam(p0, p1, t, m, parent=None):
    a, b = Vector(p0), Vector(p1)
    d = b - a
    bpy.ops.mesh.primitive_cube_add(size=1, location=(a + b) / 2)
    ob = bpy.context.object
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = d.to_track_quat('Z', 'Y')
    ob.scale = (t, t, d.length)
    ob.data.materials.append(m)
    ob.parent = parent
    return ob


def label(text: str, loc, size: float = 0.5, color=(1, 1, 1), m=None, font=None, extrude=0.04,
          face_camera=True, shadow=False):
    """m replaces the plain glowing material, font is a font file, extrude is a share of size."""
    cu = bpy.data.curves.new('label', 'FONT')
    cu.body, cu.size, cu.align_x, cu.align_y = text, size, 'CENTER', 'CENTER'
    cu.extrude = size * extrude
    if font:
        cu.font = bpy.data.fonts.load(os.path.abspath(font))
    if m is None:
        m = bpy.data.materials.new('label')
        p = m.node_tree.nodes['Principled BSDF']
        p.inputs['Base Color'].default_value = (*color, 1)
        p.inputs['Emission Color'].default_value = (*color, 1)
        p.inputs['Emission Strength'].default_value = 1.0
    cu.materials.append(m)
    ob = bpy.data.objects.new('label', cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.visible_shadow = shadow
    if face_camera:
        c = ob.constraints.new('TRACK_TO')
        c.name, c.track_axis, c.up_axis = 'face camera', 'TRACK_Z', 'UP_Y'
    return ob


@contextlib.contextmanager
def interpolation(kind='LINEAR'):
    """Keys inserted inside get this interpolation instead of Blender's ease in and out."""
    prefs = bpy.context.preferences.edit
    old, prefs.keyframe_new_interpolation_type = prefs.keyframe_new_interpolation_type, kind
    try:
        yield
    finally:
        prefs.keyframe_new_interpolation_type = old


def key(ob, frame, loc=None, rz=None, s=None):
    if loc is not None:
        ob.location = loc
        ob.keyframe_insert('location', frame=frame)
    if rz is not None:
        ob.rotation_euler.z = rz
        ob.keyframe_insert('rotation_euler', index=2, frame=frame)
    if s is not None:
        ob.scale = (s, s, s)
        ob.keyframe_insert('scale', frame=frame)


def pop(ob, start, stop, size=1.0, overshoot=1.15):
    """Hidden until start, overshoots, rests at size from stop on."""
    key(ob, 1, s=0)
    key(ob, start, s=0)
    key(ob, start + 0.6 * (stop - start), s=overshoot * size)
    key(ob, stop, s=size)


def route(root, wheels, keys, radius=0.58, z=0.0):
    """Drive root along (frame, x, y, heading) keys and turn its wheels by the distance covered."""
    dist, prev = 0.0, None
    for f, x, y, rz in keys:
        key(root, f, (x, y, z), rz)
        if prev:
            dist += math.hypot(x - prev[0], y - prev[1])
        prev = (x, y)
        for w in wheels:
            w.rotation_euler.y = dist / radius
            w.keyframe_insert('rotation_euler', index=1, frame=f)


def world(color, strength=1.0):
    w = bpy.data.worlds.new('w')
    bpy.context.scene.world = w
    bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = rgb(color)
    bg.inputs['Strength'].default_value = strength


def light(kind, loc, rot, energy, color, size):
    d = bpy.data.lights.new(kind, kind)
    d.energy, d.color = energy, rgb(color)[:3]
    if kind == 'SUN':
        d.angle = size
    elif kind == 'AREA':
        d.size = size
    else:
        d.shadow_soft_size = size
    o = bpy.data.objects.new(kind, d)
    bpy.context.scene.collection.objects.link(o)
    o.location, o.rotation_euler = loc, [math.radians(v) for v in rot]
    return o


def orbit_camera(target, rig_loc, lens: float, from_deg: float, to_deg: float, end: int,
                 easing='LINEAR'):
    sc = bpy.context.scene
    aim = empty('target', target)
    rig = empty('rig')
    cd = bpy.data.cameras.new('cam')
    cd.lens = lens
    cam = bpy.data.objects.new('cam', cd)
    sc.collection.objects.link(cam)
    cam.parent = rig
    cam.location = rig_loc
    tc = cam.constraints.new('TRACK_TO')
    tc.target, tc.track_axis, tc.up_axis = aim, 'TRACK_NEGATIVE_Z', 'UP_Y'
    sc.camera = cam
    with interpolation(easing):
        key(rig, 1, rz=math.radians(from_deg))
        key(rig, end, rz=math.radians(to_deg))
    return cam, aim


def _eevee(r):
    try:
        r.engine = 'BLENDER_EEVEE'
    except TypeError:
        r.engine = 'BLENDER_EEVEE_NEXT'


def render(args, end: int, engine=None, size=(1920, 1080), view='AgX', look='AgX - Medium High Contrast',
           raytracing=True):
    """engine None is EEVEE; any other name is used as given. view or look None keeps what the shot set."""
    sc = bpy.context.scene
    sc.frame_end = end
    for ob in sc.objects:
        c = ob.constraints.get('face camera')
        if c:
            c.target = sc.camera
    r = sc.render
    if engine:
        r.engine = engine
    else:
        _eevee(r)
    r.resolution_x, r.resolution_y = size
    r.resolution_percentage = args.pct
    r.image_settings.file_format = 'PNG'
    if r.engine == 'CYCLES':
        sc.cycles.samples = args.samples
    else:
        sc.eevee.taa_render_samples = args.samples
        try:
            sc.eevee.use_raytracing = raytracing
        except AttributeError:
            pass
    if view:
        sc.view_settings.view_transform = view
    if look:
        try:
            sc.view_settings.look = look
        except TypeError:
            pass
    os.makedirs(args.out, exist_ok=True)
    if args.still:
        for f in args.still:
            sc.frame_set(f)
            r.filepath = os.path.join(args.out, 's%04d.png' % f)
            bpy.ops.render.render(write_still=True)
    else:
        r.filepath = os.path.join(args.out, 'f')
        bpy.ops.render.render(animation=True)
