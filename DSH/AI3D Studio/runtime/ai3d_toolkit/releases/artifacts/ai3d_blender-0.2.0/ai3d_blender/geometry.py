"""P2 pilot geometry primitives. Pure Blender API; explicit collections and names."""
from __future__ import annotations
import math
from collections.abc import Sequence
import bpy
import bmesh
from mathutils import Matrix, Vector


def collection(name: str):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _finish(name, bm, material, col, smooth=True, recalc=True):
    if recalc:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if material is not None:
        mesh.materials.append(material)
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = len(poly.vertices) <= 4
    return obj


def lathe_solid(name, profile: Sequence[tuple[float, float]], material, col, *, segments=96,
                location=(0, 0, 0), rotation=(0, 0, 0), smooth=True):
    """Closed solid of revolution: open (x, radius) profile, caps at both ends. Axis local +X."""
    if len(profile) < 2 or min(r for _, r in profile) <= 0:
        raise ValueError("lathe_solid needs >=2 profile points and positive radii")
    bm = bmesh.new()
    rings = []
    for x, r in profile:
        ring = [bm.verts.new((x, r * math.cos(2 * math.pi * i / segments), r * math.sin(2 * math.pi * i / segments))) for i in range(segments)]
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    obj = _finish(name, bm, material, col, smooth=smooth)
    obj.location, obj.rotation_euler = location, rotation
    return obj


def revolve_closed(name, cross_section: Sequence[tuple[float, float]], material, col, *, segments=96,
                   location=(0, 0, 0), rotation=(0, 0, 0), smooth=True):
    """Closed ring-like solid from a closed (x, radius) polygon, all radii > 0. Axis local +X."""
    if len(cross_section) < 3 or min(r for _, r in cross_section) <= 0:
        raise ValueError("revolve_closed needs >=3 positive-radius points")
    bm = bmesh.new()
    rings = []
    for x, r in cross_section:
        rings.append([bm.verts.new((x, r * math.cos(2 * math.pi * i / segments), r * math.sin(2 * math.pi * i / segments))) for i in range(segments)])
    n = len(rings)
    for k in range(n):
        a, b = rings[k], rings[(k + 1) % n]
        for i in range(segments):
            j = (i + 1) % segments
            bm.faces.new((a[i], a[j], b[j], b[i]))
    obj = _finish(name, bm, material, col, smooth=smooth)
    obj.location, obj.rotation_euler = location, rotation
    return obj


def chamfer_ring(name, x, width, r_in, r_out, material, col, *, chamfer=0.025, segments=96):
    if not (0 < r_in < r_out and width > 0):
        raise ValueError("invalid ring radii/width")
    x0, x1 = x - width / 2, x + width / 2
    c = min(chamfer, width * 0.22, (r_out - r_in) * 0.22)
    return revolve_closed(name, [(x0 + c, r_in), (x0, r_in + c), (x0, r_out - c), (x0 + c, r_out),
                                 (x1 - c, r_out), (x1, r_out - c), (x1, r_in + c), (x1 - c, r_in)],
                          material, col, segments=segments)


def torus_x(name, x, major_radius, minor_radius, material, col, *, segments=96, tube_segments=10, location=(0, 0, 0)):
    profile = [(x + minor_radius * math.cos(2 * math.pi * k / tube_segments),
                major_radius + minor_radius * math.sin(2 * math.pi * k / tube_segments)) for k in range(tube_segments)]
    return revolve_closed(name, profile, material, col, segments=segments, location=location)


def box(name, size, location, material, col, *, rotation=(0, 0, 0), bevel=0.0, bevel_segments=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=list(bm.verts))
    obj = _finish(name, bm, material, col, smooth=False)
    obj.location, obj.rotation_euler = location, rotation
    if bevel > 0:
        mod = obj.modifiers.new("EdgeBevel", "BEVEL")
        mod.width = min(bevel, min(size) * 0.24)
        mod.segments = bevel_segments
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(35)
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def mesh_object(name, verts, faces, material, col, *, smooth=False):
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if material is not None:
        mesh.materials.append(material)
    for p in mesh.polygons:
        p.use_smooth = smooth
    return obj


def pipe(name, points, radius, material, col, *, cyclic=False, resolution=8, bevel_resolution=2):
    if len(points) < 2 or radius <= 0:
        raise ValueError("pipe needs >=2 points and positive radius")
    cu = bpy.data.curves.new(name + "_curve", "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = resolution
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_resolution
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for bp, co in zip(sp.bezier_points, points):
        bp.co = co
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    sp.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name, cu)
    col.objects.link(obj)
    cu.materials.append(material)
    return obj


def linked_copy(template, name, location=(0, 0, 0), rotation=(0, 0, 0), col=None):
    obj = bpy.data.objects.new(name, template.data)
    (col or template.users_collection[0]).objects.link(obj)
    obj.location, obj.rotation_euler = location, rotation
    return obj


def bolt_template(name, head_radius, head_height, material, col, *, include_washer=True):
    bm = bmesh.new()
    h = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=head_radius * 0.92,
                              radius2=head_radius, depth=head_height)
    bmesh.ops.translate(bm, verts=h["verts"], vec=(0, 0, head_height / 2))
    if include_washer:
        w = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=head_radius * 1.35,
                                  radius2=head_radius * 1.35, depth=head_height * 0.24)
        bmesh.ops.translate(bm, verts=w["verts"], vec=(0, 0, head_height * 0.12))
    return _finish(name, bm, material, col, smooth=False)


def radial_fin_template(name, axial_depth, tangential_thickness, r_base, radial_length, material, col):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(axial_depth, tangential_thickness, radial_length), verts=list(bm.verts))
    bmesh.ops.translate(bm, verts=list(bm.verts), vec=(0, 0, r_base + radial_length / 2))
    return _finish(name, bm, material, col, smooth=False)


def duplicate_ring(template, prefix, count, x, col=None, *, base_angle=0.0):
    """Linked copies rotated around global X at radial template (+Z). Returns all objects incl. template."""
    tmpl_col = col or template.users_collection[0]
    objects = [template]
    template.name = prefix + "_000"
    template.location = (x, 0, 0)
    template.rotation_euler = (base_angle, 0, 0)
    for i in range(1, count):
        objects.append(linked_copy(template, f"{prefix}_{i:03d}", (x, 0, 0), (base_angle + 2 * math.pi * i / count, 0, 0), tmpl_col))
    return objects
