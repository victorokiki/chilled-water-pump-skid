"""Render the skid with Blender:  blender --background --factory-startup --python cad/render.py -- [view] [samples]

Views: iso (default), front, rear. Writes cad/render-<view>.png from cad/pump-skid.glb.
"""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
view = args[0] if args else "iso"
samples = int(args[1]) if len(args) > 1 else 64

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(HERE / "pump-skid.glb"))

# glTF arrives Y-up and in metres; Blender converts it to Z-up. Find the model's bounds.
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
hi = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
centre, size = (lo + hi) / 2, (hi - lo).length

# Slightly glossy paint and steel.
for mat in bpy.data.materials:
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.use_nodes else None
    if bsdf:
        bsdf.inputs["Roughness"].default_value = 0.45
        bsdf.inputs["Metallic"].default_value = 0.35

# Floor
bpy.ops.mesh.primitive_plane_add(size=size * 6, location=(centre.x, centre.y, lo.z))
floor = bpy.context.object
fm = bpy.data.materials.new("floor")
fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.82, 0.83, 0.85, 1)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
floor.data.materials.append(fm)

# Lights: a big soft key, a fill and a rim
for loc, energy, sz in (((3, -4, 5), 900, 4), ((-4, -2, 3), 300, 5), ((-1, 5, 4), 500, 3)):
    bpy.ops.object.light_add(type="AREA", location=centre + Vector(loc))
    light = bpy.context.object
    light.data.energy, light.data.size = energy, sz
    light.rotation_euler = (centre - light.location).to_track_quat("-Z", "Y").to_euler()

world = bpy.data.worlds.new("world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.95, 0.96, 0.97, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
bpy.context.scene.world = world

# Camera. In Blender the model's X runs along the skid, -Y towards the front (the glTF Z axis flips to -Y).
directions = {"iso": (1.0, -1.25, 0.8), "front": (0.15, -1.0, 0.35), "rear": (-0.9, 1.1, 0.7)}
d = Vector(directions[view]).normalized()
aim = centre - Vector((0, 0, (hi.z - lo.z) * 0.12))
bpy.ops.object.camera_add(location=aim + d * size * 1.72)
cam = bpy.context.object
cam.data.lens = 50
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
bpy.context.scene.camera = cam

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1600, 1100
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
scene.render.filepath = str(HERE / f"render-{view}.png")
bpy.ops.render.render(write_still=True)
print("wrote", scene.render.filepath)
