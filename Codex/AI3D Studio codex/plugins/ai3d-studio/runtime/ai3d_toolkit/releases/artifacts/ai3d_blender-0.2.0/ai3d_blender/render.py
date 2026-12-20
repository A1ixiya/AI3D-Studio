"""Reusable studio camera/light/render helpers for P2."""
from __future__ import annotations
import math
from pathlib import Path
import bpy
from mathutils import Vector


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def make_camera(name, location, target, *, lens=58.0, col=None):
    data = bpy.data.cameras.new(name + "_data")
    data.type = "PERSP"
    data.lens = lens
    data.clip_start = 0.05
    data.clip_end = 1000
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    obj.location = location
    look_at(obj, target)
    return obj


def make_area(name, location, target, *, energy, color=(1, 1, 1), size=4.0, shape="DISK", col=None):
    data = bpy.data.lights.new(name + "_data", "AREA")
    data.energy = energy
    data.color = color
    data.shape = shape
    data.size = size
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    obj.location = location
    look_at(obj, target)
    return obj


def dark_studio_world(color=(0.0025, 0.004, 0.007), strength=0.22):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength


def configure_still(scene, width=900, height=675, samples=40, engine="CYCLES"):
    scene.render.engine = engine
    if engine == "CYCLES":
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 6
        scene.cycles.glossy_bounces = 4
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.0
    scene.render.use_file_extension = True


def render_still(scene, camera, filepath, *, width=900, height=675, samples=40, engine="CYCLES"):
    configure_still(scene, width, height, samples, engine)
    scene.camera = camera
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return path
