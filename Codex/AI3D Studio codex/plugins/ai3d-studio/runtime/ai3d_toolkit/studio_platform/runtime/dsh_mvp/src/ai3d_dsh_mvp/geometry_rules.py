"""Pure-Python design rules shared by Blender workers and host QA (no bpy dependency)."""
from __future__ import annotations
import math

DESIGN_Z0 = 1.75
HOUSING_X_MIN = -3.58
HOUSING_X_MAX = 3.66
HOUSING_ENVELOPE_RADIUS = 1.485
REQUIRED_PIPE_CLEARANCE = 0.035


def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)


def sample_catmull_rom(control, per_segment=8):
    pts = [tuple(map(float, p)) for p in control]
    if len(pts) < 2:
        raise ValueError("route needs at least two control points")
    out = []
    for i in range(len(pts) - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(len(pts) - 1, i + 2)]
        for k in range(per_segment):
            t = k / float(per_segment)
            t2, t3 = t * t, t * t * t
            coeff = (
                (-t3 + 2 * t2 - t), (3 * t3 - 5 * t2 + 2),
                (-3 * t3 + 4 * t2 + t), (t3 - t2),
            )
            q = [0.0, 0.0, 0.0]
            for axis in range(3):
                q[axis] = 0.5 * (
                    coeff[0] * p0[axis] + coeff[1] * p1[axis] + coeff[2] * p2[axis] + coeff[3] * p3[axis]
                )
            out.append(tuple(q))
    out.append(pts[-1])
    return out


def radial_route(xs, radii, angles_deg, z0=DESIGN_Z0):
    """Points on a cylinder-like route around X. Angle 0 is top (+Z), positive turns toward front (-Y)."""
    pts = []
    for x, r, deg in zip(xs, radii, angles_deg):
        a = math.radians(float(deg))
        pts.append((float(x), -float(r) * math.sin(a), float(z0) + float(r) * math.cos(a)))
    return pts


def offset_route_radially(points, offset, z0=DESIGN_Z0):
    out = []
    for x, y, z in points:
        dy, dz = y, z - z0
        r = math.hypot(dy, dz)
        if r < 1e-12:
            dz, r = 1.0, 1.0
        scale = (r + float(offset)) / r
        out.append((float(x), dy * scale, z0 + dz * scale))
    return out


def pipe_clearance(points, tube_radius, required=REQUIRED_PIPE_CLEARANCE, z0=DESIGN_Z0):
    checked = []
    for index, (x, y, z) in enumerate(points):
        if HOUSING_X_MIN <= x <= HOUSING_X_MAX:
            radial = math.hypot(y, z - z0)
            clearance = radial - HOUSING_ENVELOPE_RADIUS - float(tube_radius)
            checked.append({"sample_index": index, "x": round(x, 6), "radial_distance_m": round(radial, 6), "surface_gap_m": round(clearance, 6)})
    worst = min(checked, key=lambda r: r["surface_gap_m"]) if checked else None
    violations = [r for r in checked if r["surface_gap_m"] + 1e-9 < required]
    return {
        "rule": "pipe_outer_surface_to_housing_envelope_clearance",
        "housing_envelope_radius_m_design": HOUSING_ENVELOPE_RADIUS,
        "tube_radius_m_design": round(float(tube_radius), 6),
        "required_clearance_m_design": float(required),
        "samples_checked": len(checked),
        "minimum_surface_gap_m": worst["surface_gap_m"] if worst else None,
        "minimum_at": worst,
        "violation_count": len(violations),
        "first_violation": violations[0] if violations else None,
        "passed": bool(checked and len(violations) == 0),
        "scope": "rule-based envelope check on actual sampled tube centerline; not full triangle-triangle collision or CFD",
    }
