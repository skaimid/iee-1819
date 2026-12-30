"""
Shared CadQuery (OpenCASCADE B-Rep) modeling helpers and export utilities
for the modern IEE 1819-B replica mechanical housing.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

import cadquery as cq


def rounded_rect_wire(
    wp: cq.Workplane, width: float, height: float, radius: float
) -> cq.Workplane:
    """Add a centered rounded rectangle (or sharp rectangle if radius <= 0)."""
    r = min(max(radius, 0.0), width / 2.0 - 0.05, height / 2.0 - 0.05)
    if r <= 0.02:
        return wp.rect(width, height)
    # Build via sketch for clean B-Rep filleting without edge-selection fragility
    sk = cq.Sketch().rect(width, height).vertices().fillet(r)
    return wp.placeSketch(sk)


def extrude_rounded_box(
    width: float,
    height: float,
    z0: float,
    z1: float,
    radius: float = 0.0,
    center: Tuple[float, float] = (0.0, 0.0),
) -> cq.Workplane:
    """Create a solid prism spanning [z0, z1] with rounded XY corners."""
    dz = z1 - z0
    assert dz > 0, f"Invalid Z span [{z0}, {z1}]"
    wp = cq.Workplane("XY").workplane(offset=z0).center(center[0], center[1])
    return rounded_rect_wire(wp, width, height, radius).extrude(dz)


def extrude_rounded_box_x(
    x0: float,
    x1: float,
    width_y: float,
    height_z: float,
    radius: float = 0.0,
    center_yz: Tuple[float, float] = (0.0, 0.0),
) -> cq.Workplane:
    """Create a solid prism spanning [x0, x1] along +X with rounded YZ corners."""
    dx = x1 - x0
    assert dx > 0, f"Invalid X span [{x0}, {x1}]"
    wp = cq.Workplane("YZ").workplane(offset=x0).center(center_yz[0], center_yz[1])
    return rounded_rect_wire(wp, width_y, height_z, radius).extrude(dx)


def loft_rounded_box_x(
    x0: float,
    x1: float,
    w0_y: float,
    h0_z: float,
    r0: float,
    w1_y: float,
    h1_z: float,
    r1: float,
    center_yz: Tuple[float, float] = (0.0, 0.0),
) -> cq.Workplane:
    """Create a ruled loft spanning [x0, x1] along +X between two rounded YZ rectangles."""
    dx = x1 - x0
    assert dx > 0, f"Invalid X loft span [{x0}, {x1}]"

    def _yz_wire(x: float, wy: float, hz: float, r: float) -> cq.Wire:
        rc = min(max(r, 0.0), wy / 2.0 - 0.05, hz / 2.0 - 0.05)
        sk = cq.Sketch().rect(wy, hz).vertices().fillet(rc) if rc > 0.02 else cq.Sketch().rect(wy, hz)
        face = (
            cq.Workplane("YZ")
            .workplane(offset=x)
            .center(center_yz[0], center_yz[1])
            .placeSketch(sk)
            .extrude(0.01)
            .faces("<X")
            .val()
        )
        return face.outerWire()

    w0 = _yz_wire(x0, w0_y, h0_z, r0)
    w1 = _yz_wire(x1, w1_y, h1_z, r1)
    return cq.Workplane(obj=cq.Solid.makeLoft([w0, w1], ruled=True))


def extrude_rect_tube(
    outer_x: float,
    outer_y: float,
    inner_x: float,
    inner_y: float,
    z0: float,
    z1: float,
    outer_r: float = 1.2,
    inner_r: float = 0.3,
) -> cq.Workplane:
    """Create a hollow rectangular tube spanning [z0, z1]."""
    outer = extrude_rounded_box(outer_x, outer_y, z0, z1, radius=outer_r)
    inner = extrude_rounded_box(inner_x, inner_y, z0 - 0.05, z1 + 0.05, radius=inner_r)
    return outer.cut(inner)


def extrude_cylinder(
    x: float, y: float, z0: float, z1: float, diameter: float
) -> cq.Workplane:
    """Create a vertical cylinder along Z spanning [z0, z1]."""
    dz = z1 - z0
    assert dz > 0, f"Invalid cylinder Z span [{z0}, {z1}]"
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .center(x, y)
        .circle(diameter / 2.0)
        .extrude(dz)
    )


def extrude_frustum(
    x: float, y: float, z0: float, z1: float, d0: float, d1: float
) -> cq.Workplane:
    """Create a circular frustum (lofted cone) along Z from (z0, d0) to (z1, d1)."""
    dz = z1 - z0
    assert dz > 0, f"Invalid frustum Z span [{z0}, {z1}]"
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .center(x, y)
        .circle(d0 / 2.0)
        .workplane(offset=dz)
        .circle(d1 / 2.0)
        .loft(combine=True)
    )


def make_dovetail_half_slot_x(
    side: int,
    outer_x: float,
    y_center: float,
    z0: float,
    z1: float,
    depth: float = 1.25,
    neck_w: float = 2.4,
    back_w: float = 3.8,
) -> cq.Workplane:
    """
    Create a half-bowtie dovetail cutout entering from the +X (side=+1) or -X (side=-1)
    outer face and extending inward by `depth`, extruded vertically along [z0, z1].
    Extrusion along Z gives 0-degree overhang (100% support-free FDM printing).
    """
    assert side in (-1, +1)
    dz = z1 - z0
    x_face = side * (outer_x / 2.0)
    x_out = x_face + side * 0.20  # slight overshoot for clean boolean cut
    x_in = x_face - side * depth

    pts = [
        (x_out, y_center - neck_w / 2.0),
        (x_face, y_center - neck_w / 2.0),
        (x_in, y_center - back_w / 2.0),
        (x_in, y_center + back_w / 2.0),
        (x_face, y_center + neck_w / 2.0),
        (x_out, y_center + neck_w / 2.0),
    ]
    return cq.Workplane("XY").workplane(offset=z0).polyline(pts).close().extrude(dz)


def make_bowtie_dovetail_key(
    z0: float,
    z1: float,
    depth: float = 1.25,
    neck_w: float = 2.4,
    back_w: float = 3.8,
    clearance: float = 0.20,
) -> cq.Workplane:
    """
    Create a symmetric bowtie double-dovetail locking key centered at (0, 0) in XY
    spanning [z0, z1], with `clearance` shaved off all mating sides so it slides
    smoothly into two mated half-slots with zero solid interference.
    """
    dz = z1 - z0
    # Shrink profile inward by clearance for clean FDM sliding fit
    d = depth - clearance
    nw = neck_w - 2.0 * clearance
    bw = back_w - 2.0 * clearance
    assert d > 0.6 and nw > 1.0 and bw > nw, "Dovetail key too thin after clearance"

    pts = [
        (-d, -bw / 2.0),
        (0.0, -nw / 2.0),
        (+d, -bw / 2.0),
        (+d, +bw / 2.0),
        (0.0, +nw / 2.0),
        (-d, +bw / 2.0),
    ]
    return cq.Workplane("XY").workplane(offset=z0).polyline(pts).close().extrude(dz)


def make_spherical_lens_solid(
    diameter: float,
    center_thickness: float,
    edge_thickness: float,
    z_center: float,
    x: float = 0.0,
    y: float = 0.0,
    r1: float = 0.0,
    r2: float = 0.0,
) -> cq.Workplane:
    """
    Build an accurate 3D biconvex/plano-convex spherical lens solid for collision
    checking and rendering. Uses exact sagitta from (r1, r2) if provided, else
    symmetric biconvex derived from (diameter, center_thickness, edge_thickness).
    """
    rad = diameter / 2.0
    et = max(0.3, min(edge_thickness, center_thickness))
    sag_total = max(0.0, center_thickness - et)

    # Compute front/rear sags
    if abs(r1) > rad * 1.02 or abs(r2) > rad * 1.02:
        sag1 = abs(r1) - math.sqrt(max(1e-6, r1 * r1 - rad * rad)) if abs(r1) > rad * 1.02 else 0.0
        sag2 = abs(r2) - math.sqrt(max(1e-6, r2 * r2 - rad * rad)) if abs(r2) > rad * 1.02 else 0.0
        # Normalize to match center_thickness - edge_thickness if needed
        if sag1 + sag2 > 1e-4:
            scale = sag_total / (sag1 + sag2) if sag_total > 1e-4 else 0.0
            sag1 *= scale
            sag2 *= scale
        else:
            sag1 = sag2 = sag_total / 2.0
    else:
        sag1 = sag2 = sag_total / 2.0

    z_rear_v = z_center - center_thickness / 2.0
    z_front_v = z_center + center_thickness / 2.0
    z_edge_rear = z_rear_v + sag1
    z_edge_front = z_front_v - sag2

    # Revolve a 2D XZ profile (r >= 0) around the Z axis
    n_arc = 16
    pts: List[Tuple[float, float]] = [(0.0, z_rear_v)]
    # Rear curve from r=0 to r=rad
    for i in range(1, n_arc + 1):
        t = i / n_arc
        ri = rad * t
        zi = z_rear_v + sag1 * (t * t)
        pts.append((ri, zi))
    # Edge rim
    if z_edge_front > z_edge_rear + 1e-4:
        pts.append((rad, z_edge_front))
    # Front curve from r=rad down to r=0
    for i in range(n_arc - 1, -1, -1):
        t = i / n_arc
        ri = rad * t
        zi = z_front_v - sag2 * (t * t)
        pts.append((ri, zi))

    solid = (
        cq.Workplane("XZ")
        .polyline(pts)
        .close()
        .revolve(360.0, (0, 0, 0), (0, 1, 0))
    )
    # Note: XZ plane local Y is global Z, so revolving around (0,1,0) in XZ revolves around global Z!
    if abs(x) > 1e-6 or abs(y) > 1e-6:
        solid = solid.translate((x, y, 0.0))
    return solid


def export_part(
    solid: cq.Workplane,
    name: str,
    stl_dir: Path,
    step_dir: Path,
    stl_tolerance: float = 0.02,
    stl_angular_tol: float = 0.12,
    export_step: bool = True,
) -> Tuple[Path, Path | None]:
    """Export a CadQuery solid to watertight STL and optional STEP."""
    stl_dir.mkdir(parents=True, exist_ok=True)
    stl_path = stl_dir / f"{name}.stl"
    cq.exporters.export(
        solid,
        str(stl_path),
        exportType="STL",
        tolerance=stl_tolerance,
        angularTolerance=stl_angular_tol,
    )
    step_path = None
    if export_step:
        step_dir.mkdir(parents=True, exist_ok=True)
        step_path = step_dir / f"{name}.step"
        cq.exporters.export(solid, str(step_path), exportType="STEP")
    return stl_path, step_path
