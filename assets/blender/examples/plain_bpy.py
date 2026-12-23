"""Shows: the shot contract in plain bpy, without the kit. Any script that keeps it works.

It takes <out_dir> --pct --samples [--frames] [--still], keys motion at fractions of the length it is
given, and writes f0001.png and on, or s0060.png per still. Engine, look and scene are up to the shot.
This is contract and timing, not a quality bar or a style to match; scenery is written per film.
"""
import argparse
import math
import os
import sys

import bpy

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--frames', type=int, default=90)
ap.add_argument('--pct', type=int, default=100)
ap.add_argument('--samples', type=int, default=48)
ap.add_argument('--still', default='')
args = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])
end = args.frames

sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, end
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, args.pct
sc.render.image_settings.file_format = 'PNG'
sc.eevee.taa_render_samples = args.samples

cube, camera, lamp = (bpy.data.objects[n] for n in ('Cube', 'Camera', 'Light'))
colour = cube.active_material.node_tree.nodes['Principled BSDF'].inputs['Base Color']
for share, turn, value in ((0, 0, (0.4, 0.4, 0.4, 1)), (0.5, 60, (0.4, 0.4, 0.4, 1)), (0.7, 84, (1, 0.2, 0.05, 1)),
                           (1, 120, (1, 0.2, 0.05, 1))):
    frame = max(1, round(share * end))
    cube.rotation_euler.z = math.radians(turn)
    cube.keyframe_insert('rotation_euler', index=2, frame=frame)
    colour.default_value = value
    colour.keyframe_insert('default_value', frame=frame)

out = os.path.abspath(args.out)
if args.still:
    for frame in map(int, args.still.split(',')):
        sc.frame_set(frame)
        sc.render.filepath = os.path.join(out, f's{frame:04d}.png')
        bpy.ops.render.render(write_still=True)
else:
    sc.render.filepath = os.path.join(out, 'f')
    bpy.ops.render.render(animation=True)
