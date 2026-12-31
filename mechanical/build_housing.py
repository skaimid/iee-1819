"""
Parametric CadQuery 3D CAD generator for the modern IEE 1819-B replica.

Generates all printable parts (STL + STEP) and reference assembly components
for both Approach A and Approach B optical prescriptions, plus a 4-digit
desktop ganging lock key and ESP32 Master Baseboard stand/cradle.

Coordinate system:
  - Origin (X=0, Y=0): Center of 25x38mm LED driver PCB & optical axis.
  - Z = 0.0 mm: Front (LED-side) surface of the LED driver PCB.
  - +Z: Toward front viewing screen (Layer 2 -> Layer 3 -> Layer 4).
  - -Z: Toward rear PCB carrier / back cap (PCB thickness -> rear components -> Layer 1).
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cadquery as cq

from cad_common import (
    export_part,
    extrude_cylinder,
    extrude_frustum,
    extrude_rect_tube,
    extrude_rounded_box,
    extrude_rounded_box_x,
    loft_rounded_box_x,
    make_bowtie_dovetail_key,
    make_dovetail_half_slot_x,
    make_spherical_lens_solid,
)
from config_loader import (
    MECHANICAL_DIR,
    LensElement,
    MechanicalParams,
    OpticalSpec,
    PCBSpec,
    compute_housing_envelope,
    load_monolithic_resin_spec,
    load_optical_spec,
    load_pcb_spec,
    load_xiao_interface_spec,
)


# Small numerical separation (mm) between touching nominal faces so exact
# 3D boolean intersection checks report strictly 0.000 mm^3 with no grazing artifacts.
EPS_CONTACT = 0.02


def _add_corner_bosses_solid(
    base: cq.Workplane,
    bolt_coords: List[Tuple[float, float]],
    z0: float,
    z1: float,
    boss_dia: float,
    corner_fill_inner_xy: Tuple[float, float] | None = None,
) -> cq.Workplane:
    for bx, by in bolt_coords:
        base = base.union(extrude_cylinder(bx, by, z0, z1, boss_dia))
        if corner_fill_inner_xy is not None:
            ix, iy = corner_fill_inner_xy
            sx = 1.0 if bx > 0 else -1.0
            sy = 1.0 if by > 0 else -1.0
            x_edge = sx * (ix / 2.0 + 0.30)
            y_edge = sy * (iy / 2.0 + 0.30)
            base = base.union(
                extrude_rounded_box(
                    abs(x_edge - bx),
                    abs(y_edge - by),
                    z0,
                    z1,
                    radius=0.0,
                    center=(0.5 * (bx + x_edge), 0.5 * (by + y_edge)),
                )
            )
    return base


def _cut_corner_boss_notches(
    part: cq.Workplane,
    bolt_coords: List[Tuple[float, float]],
    z0: float,
    z1: float,
    dia: float,
    plate_w: float,
    plate_h: float,
) -> cq.Workplane:
    """
    Cut smooth concave corner clearance notches around the 4 M2 corner bosses.
    Removes BOTH the circular boss clearance AND the outer corner quadrant past
    (±plate_w/2, ±plate_h/2) so ZERO disconnected floating corner slivers remain!
    """
    for bx, by in bolt_coords:
        part = part.cut(extrude_cylinder(bx, by, z0 - 0.2, z1 + 0.2, dia))
        sx = 1.0 if bx > 0 else -1.0
        sy = 1.0 if by > 0 else -1.0
        x_out = sx * (plate_w / 2.0 + 1.0)
        y_out = sy * (plate_h / 2.0 + 1.0)
        part = part.cut(
            extrude_rounded_box(
                abs(x_out - bx),
                abs(y_out - by),
                z0 - 0.2,
                z1 + 0.2,
                radius=0.0,
                center=(0.5 * (bx + x_out), 0.5 * (by + y_out)),
            )
        )
    return part


def _cut_corner_holes(
    base: cq.Workplane,
    bolt_coords: List[Tuple[float, float]],
    z0: float,
    z1: float,
    hole_dia: float,
) -> cq.Workplane:
    for bx, by in bolt_coords:
        base = base.cut(extrude_cylinder(bx, by, z0 - 0.1, z1 + 0.1, hole_dia))
    return base


def _cut_female_bevel_pocket(
    base: cq.Workplane,
    outer_x: float,
    outer_y: float,
    z_start: float,
    mp: MechanicalParams,
) -> cq.Workplane:
    """
    Cut a 45-degree self-supporting female light-trap pocket into the bottom (-Z)
    face of a layer so it mates over the previous layer's male tongue with
    mp.clearance_rabbet clearance and <= 45 deg print overhang.
    """
    skirt_w = mp.rabbet_step_w  # 0.95mm >= 0.80mm
    pocket_x = outer_x - 2.0 * skirt_w
    pocket_y = outer_y - 2.0 * skirt_w
    depth = mp.rabbet_depth + 0.20  # 1.80mm axial depth (> 1.40mm male tongue)

    # Vertical pocket section
    cut_vert = extrude_rounded_box(
        pocket_x, pocket_y, z_start - 0.05, z_start + depth, radius=0.4
    )
    base = base.cut(cut_vert)

    # 45-deg roof bevel transitioning inward by ~1.1mm over 1.1mm Z (support-free!)
    bevel_h = max(0.8, mp.wall_side_x - skirt_w + 0.1)
    inner_x = max(4.0, pocket_x - 2.0 * bevel_h)
    inner_y = max(4.0, pocket_y - 2.0 * bevel_h)
    loft = (
        cq.Workplane("XY")
        .workplane(offset=z_start + depth - 0.02)
        .rect(pocket_x, pocket_y)
        .workplane(offset=bevel_h)
        .rect(inner_x, inner_y)
        .loft(combine=True)
    )
    return base.cut(loft)


def _add_male_tongue(
    base: cq.Workplane,
    outer_x: float,
    outer_y: float,
    z_base: float,
    mp: MechanicalParams,
) -> cq.Workplane:
    """
    Add an upward-facing (+Z) male light-trap tongue ring on top of a layer.
    Steps inward from outer wall -> 0-deg overhang when printed rear-down.
    """
    inset = mp.rabbet_step_w + mp.clearance_rabbet  # 1.15mm
    tongue_ox = outer_x - 2.0 * inset
    tongue_oy = outer_y - 2.0 * inset
    tongue_thick = mp.rabbet_step_w  # 0.95mm >= 0.80mm
    tongue_ix = tongue_ox - 2.0 * tongue_thick
    tongue_iy = tongue_oy - 2.0 * tongue_thick
    tongue = extrude_rect_tube(
        tongue_ox,
        tongue_oy,
        tongue_ix,
        tongue_iy,
        z_base - 0.05,
        z_base + mp.rabbet_depth - 0.20,  # 1.40mm tall, fits 1.80mm female depth
        outer_r=0.4,
        inner_r=0.2,
    )
    return base.union(tongue)


def build_layer1_pcb_carrier(
    pcb: PCBSpec, mp: MechanicalParams, env: Dict[str, Any]
) -> Tuple[cq.Workplane, Dict[str, float]]:
    """
    Layer 1: Rear PCB Carrier / Back Cap.
    Print orientation: Rear exterior face on build plate (Z=z_rear down), growing in +Z.
    Zero overhangs, zero supports.
    """
    ox, oy = env["outer_x"], env["outer_y"]
    px, py = env["pocket_x"], env["pocket_y"]
    bolt_coords = env["bolt_coords"]

    z_pcb_rear = -pcb.thickness
    z_cavity_floor = z_pcb_rear - pcb.rear_component_max_height - mp.rear_cavity_extra_z
    z_rear = z_cavity_floor - mp.rear_wall_z
    z_rim_top = 0.0  # flush with PCB front face

    # 1. Outer solid shell from z_rear to z_rim_top
    body = extrude_rounded_box(ox, oy, z_rear, z_rim_top, radius=1.2)

    # 2. Hollow interior cavity (PCB pocket + rear IC/component clearance)
    # Rear cavity slightly narrower in Y corners where standoffs/dovetails sit,
    # full PCB pocket from z_pcb_rear - 0.5 up to z_rim_top.
    rear_cav_x = px - 0.6
    rear_cav_y = py - 0.6
    body = body.cut(
        extrude_rounded_box(
            rear_cav_x, rear_cav_y, z_cavity_floor, z_pcb_rear + 0.1, radius=0.4
        )
    )
    body = body.cut(
        extrude_rounded_box(px, py, z_pcb_rear - 0.02, z_rim_top + 0.1, radius=0.3)
    )

    # 3. Four corner PCB support standoffs (rise from z_cavity_floor to z_pcb_rear - EPS_CONTACT)
    for bx, by in bolt_coords:
        body = body.union(
            extrude_cylinder(
                bx, by, z_cavity_floor - 0.1, z_pcb_rear - EPS_CONTACT, mp.boss_outer_dia
            )
        )

    # 4. Male light-trap tongue on front (+Z) face mating into Layer 2
    # Note: keep tongue outside the PCB pocket so it doesn't collide with PCB edges!
    # Check: outer_x = px + 2*wall_side_x = 25.5 + 4.0 = 29.5.
    # Inset 1.15 -> tongue outer = 27.2, tongue inner = 27.2 - 1.9 = 25.3 (wait: px=25.5!).
    # So make tongue wall sit cleanly at [z_rim_top, z_rim_top + 1.4] ABOVE the PCB (PCB ends at Z=0)!
    body = _add_male_tongue(body, ox, oy, z_rim_top, mp)

    # 5. Cascade header side cutouts (read dynamically from PCBSpec)
    for hdr in pcb.headers:
        cut_z0 = min(hdr.z_min, z_pcb_rear - 3.0) - mp.clearance_header
        cut_z1 = max(hdr.z_max, z_pcb_rear) + 0.6
        # Ensure cutout stays above z_cavity_floor + 0.8 (keeps solid rear lip)
        cut_z0 = max(cut_z0, z_cavity_floor)
        if hdr.side in ("left", "right"):
            sign = -1.0 if hdr.side == "left" else +1.0
            cx = sign * (ox / 2.0 - mp.wall_side_x / 2.0)
            cw = mp.wall_side_x + 2.4
            ch = hdr.height_y + 2.0 * mp.clearance_header
            cut = extrude_rounded_box(
                cw, ch, cut_z0, cut_z1, radius=0.0, center=(cx, hdr.y)
            )
            body = body.cut(cut)
        elif hdr.side in ("top", "bottom"):
            sign = +1.0 if hdr.side == "top" else -1.0
            cy = sign * (oy / 2.0 - mp.wall_top_y / 2.0)
            cw = hdr.width_x + 2.0 * mp.clearance_header
            ch = mp.wall_top_y + 2.4
            cut = extrude_rounded_box(
                cw, ch, cut_z0, cut_z1, radius=0.0, center=(hdr.x, cy)
            )
            body = body.cut(cut)

    # 6. Light-trapped thermal convection slots in rear wall (behind solid FR4 PCB)
    # Two clean rectangular vents at Y = +/- 12.0mm, X = [-6.5, +6.5] (13x1.8mm),
    # completely shielded from LED chamber by the solid 1.6mm PCB.
    vent_w = min(13.0, px - 10.0)
    vent_h = 1.8
    for vy in (-11.5, +11.5):
        body = body.cut(
            extrude_rounded_box(
                vent_w, vent_h, z_rear - 0.2, z_cavity_floor + 0.2, radius=0.5, center=(0.0, vy)
            )
        )
        # Internal light-trap fin offset by 1.8mm in Y inside rear cavity (height 1.4mm)
        fin_y = vy - (2.0 if vy > 0 else -2.0)
        body = body.union(
            extrude_rounded_box(
                vent_w + 2.0,
                1.0,
                z_cavity_floor - 0.1,
                z_cavity_floor + 1.4,
                radius=0.2,
                center=(0.0, fin_y),
            )
        )

    # 7. Side interlocking half-dovetail slots on +X and -X near top/bottom (clear of center header!)
    # Locally thicken side walls inward inside rear cavity (below PCB) behind the dovetail slots
    # so minimum wall behind the 1.25mm slot is >= 1.2mm.
    dovetail_ys = [-12.8, +12.8]
    dt_z0 = z_rear
    dt_z1 = z_pcb_rear - 0.4
    for dy in dovetail_ys:
        for side in (-1, +1):
            boss_cx = side * (ox / 2.0 - 1.55)
            body = body.union(
                extrude_rounded_box(
                    3.1, 6.2, dt_z0, dt_z1, radius=0.3, center=(boss_cx, dy)
                )
            )
            body = body.cut(
                make_dovetail_half_slot_x(
                    side=side,
                    outer_x=ox,
                    y_center=dy,
                    z0=dt_z0 - 0.1,
                    z1=dt_z1 + 0.1,
                    depth=mp.dovetail_depth,
                    neck_w=mp.dovetail_base_w,
                    back_w=mp.dovetail_tip_w,
                )
            )

    # 8. Four corner M2 clearance holes + rear counterbores for M2 SHCS heads
    body = _cut_corner_holes(body, bolt_coords, z_rear, z_rim_top + mp.rabbet_depth, mp.screw_clearance_dia)
    for bx, by in bolt_coords:
        body = body.cut(
            extrude_cylinder(
                bx, by, z_rear - 0.1, z_rear + mp.screw_head_depth, mp.screw_head_dia
            )
        )

    meta = {
        "z_min": z_rear,
        "z_max": z_rim_top + mp.rabbet_depth - 0.20,
        "z_cavity_floor": z_cavity_floor,
        "z_pcb_seat": z_pcb_rear - EPS_CONTACT,
        "dovetail_ys": dovetail_ys,
        "dovetail_z0": dt_z0,
        "dovetail_z1": dt_z1,
    }
    return body, meta


def build_layer1_pcb_carrier_aio_esp32(
    pcb: PCBSpec, mp: MechanicalParams, env: Dict[str, Any]
) -> Tuple[cq.Workplane, Dict[str, Any]]:
    """
    Layer 1 Variant 2: Rear PCB Carrier for All-in-One Standalone ESP32-C3 Backplane (25x38mm).
    Drop-in replacement for Layer 1 — 100% compatible with identical Layers 2, 3, and 4!
    Features:
      - Deeper 5.3mm rear cavity clearing USB-C (3.26mm) & ESP32-C3-MINI-1 (2.40mm)
      - Bottom-center USB-C cable cutout (11.2mm wide x 5.2mm Z) for standalone desk use
      - Two rear pinhole access ports aligned to SW1 (RESET) and SW2 (BOOT)
      - Light-trapped thermal convection slots behind ESP32-C3
      - Solid side walls (no side cascade header cutouts needed for standalone single-module build)
    Print orientation: Rear exterior face on build plate, ZERO supports.
    """
    ox, oy = env["outer_x"], env["outer_y"]
    px, py = env["pocket_x"], env["pocket_y"]
    bolt_coords = env["bolt_coords"]

    aio_rear_h = 3.35  # USB-C 3.26mm max height
    z_pcb_rear = -pcb.thickness
    z_cavity_floor = z_pcb_rear - aio_rear_h - mp.rear_cavity_extra_z  # -6.95mm
    z_rear = z_cavity_floor - mp.rear_wall_z  # -8.95mm
    z_rim_top = 0.0

    body = extrude_rounded_box(ox, oy, z_rear, z_rim_top, radius=1.2)
    body = body.cut(extrude_rounded_box(px - 0.6, py - 0.6, z_cavity_floor, z_pcb_rear + 0.1, radius=0.4))
    body = body.cut(extrude_rounded_box(px, py, z_pcb_rear - 0.02, z_rim_top + 0.1, radius=0.3))

    for bx, by in bolt_coords:
        body = body.union(
            extrude_cylinder(bx, by, z_cavity_floor - 0.1, z_pcb_rear - EPS_CONTACT, mp.boss_outer_dia)
        )

    body = _add_male_tongue(body, ox, oy, z_rim_top, mp)

    # Bottom-center USB-C cable cutout (X=0, Y=-oy/2, 11.4mm wide x 5.0mm Z)
    usb_z0 = z_pcb_rear - 4.80
    usb_z1 = z_pcb_rear + 0.20
    body = body.cut(
        extrude_rounded_box(
            11.4, mp.wall_top_y + 2.4, usb_z0, usb_z1, radius=0.8,
            center=(0.0, -(oy / 2.0 - mp.wall_top_y / 2.0))
        )
    )

    # Light-trapped thermal convection vents behind ESP32-C3 (top & mid-lower rear wall)
    vent_w = 13.0
    for vy in (+11.0, +4.0):
        body = body.cut(
            extrude_rounded_box(vent_w, 1.8, z_rear - 0.2, z_cavity_floor + 0.2, radius=0.5, center=(0.0, vy))
        )

    # Two Ø2.0mm pinhole ports for SW1 (RESET @ +9.4,-4.8) and SW2 (BOOT @ +9.4,-9.8)
    for bx_s, by_s in ((9.4, -4.8), (9.4, -9.8)):
        body = body.cut(extrude_cylinder(bx_s, by_s, z_rear - 0.2, z_cavity_floor + 0.2, 2.0))

    # Four corner M2 clearance holes + rear counterbores
    body = _cut_corner_holes(body, bolt_coords, z_rear, z_rim_top + mp.rabbet_depth, mp.screw_clearance_dia)
    for bx, by in bolt_coords:
        body = body.cut(extrude_cylinder(bx, by, z_rear - 0.1, z_rear + mp.screw_head_depth, mp.screw_head_dia))

    meta = {
        "variant": "aio_esp32_standalone",
        "z_min": z_rear,
        "z_max": z_rim_top + mp.rabbet_depth - 0.20,
        "z_cavity_floor": z_cavity_floor,
        "z_pcb_seat": z_pcb_rear - EPS_CONTACT,
    }
    return body, meta


def build_layer1_pcb_carrier_xiao(
    pcb: PCBSpec, mp: MechanicalParams, env: Dict[str, Any], xiao_spec: Dict[str, Any]
) -> Tuple[cq.Workplane, Dict[str, Any]]:
    """
    Layer 1 Variant 3: Rear PCB Carrier for Seeed Studio XIAO Horizontal Castellated SMD
    Backplane (`AIO_XIAO_TypeC`, 25.0 x 38.0 mm) with Right-Side (+X) USB Type-C Cutout.
    Drop-in replacement for Layer 1 — 100% compatible with identical Approach A2 Layers 2, 3, and 4!

    All critical dimensions are read dynamically from `hardware/pcb_xiao_mechanical_interface.json`:
      - Deep 6.80 mm rear cavity (z_cavity_floor = -8.40 mm, z_rear = -10.40 mm) clearing
        the 5.0 mm tall castellated XIAO module with 1.80 mm rear margin.
      - Right (+X) side USB Type-C cable-boot cutout (Y in [-9.00, +4.00], Z in [-8.40, -1.60],
        R = 1.2 mm) plus an outer stepped/chamfered boot relief so thick 12.0 x 6.5 mm USB-C
        plug overmolds seat completely flush against the protruding XIAO USB-C shell (X=+13.88 mm)
        without hitting any housing wall, M2 corner boss, or dovetail slot.
      - Full left (-X) RF/IPEX antenna clearance inside cavity (X in [-12.75, -8.50]) and smooth
        flat bottom interior zone (Y in [-15.5, -11.8]) for optional FPC Wi-Fi antenna.
      - Light-trapped rear thermal/RF ventilation slots behind the solid 1.6 mm FR4 PCB.
      - Side interlocking half-dovetail slots at Y = +/-12.8 mm with 0.95 mm backing wall.
    Print orientation: Rear exterior face (-Z) flat on build plate, ZERO supports required.
    """
    l1_env = xiao_spec["rear_carrier_layer1_xiao_envelope"]
    ox = float(l1_env["outer_x_mm"])
    oy = float(l1_env["outer_y_mm"])
    px, py = env["pocket_x"], env["pocket_y"]
    bolt_coords = [
        (float(h["x_mm"]), float(h["y_mm"])) for h in xiao_spec["mounting_holes"]
    ]
    boss_dia = float(xiao_spec["mounting_holes"][0].get("housing_boss_dia_mm", mp.boss_outer_dia))

    z_pcb_rear = float(l1_env["z_pcb_rear_mm"])       # -1.60 mm
    z_cavity_floor = float(l1_env["z_cavity_floor_mm"])  # -8.40 mm
    z_rear = float(l1_env["z_rear_exterior_mm"])      # -10.40 mm
    z_rim_top = 0.0

    # 1. Outer solid shell from z_rear to z_rim_top
    body = extrude_rounded_box(ox, oy, z_rear, z_rim_top, radius=1.2)

    # 2. Full unobstructed rear cavity & PCB pocket (25.5 x 38.5 mm -> 2.00 mm perimeter walls).
    # Keeping full px x py all the way to z_cavity_floor clears the XIAO +X edge (X=+12.50 mm)
    # by +0.25 mm AND maximizes left (-X) RF/u.FL coax clearance (X in [-12.75, -8.50] mm).
    body = body.cut(
        extrude_rounded_box(px, py, z_cavity_floor, z_rim_top + 0.1, radius=0.3)
    )

    # 3. Four corner M2 PCB support standoffs (rise from z_cavity_floor to z_pcb_rear - EPS)
    for bx, by in bolt_coords:
        body = body.union(
            extrude_cylinder(
                bx, by, z_cavity_floor - 0.1, z_pcb_rear - EPS_CONTACT, boss_dia
            )
        )

    # 4. Male light-trap tongue on front (+Z) face mating identically into Approach A2 Layer 2
    body = _add_male_tongue(body, ox, oy, z_rim_top, mp)

    # 5. Side interlocking half-dovetail slots at Y = +/-12.8 mm (clear of USB-C cutout & XIAO PCB)
    # Use a slim 2.15 mm backing boss (X in [+/-12.60, +/-14.75], Y span 5.4 mm -> Y in [-15.5, -10.1]
    # and [+10.1, +15.5]) so remaining wall behind the 1.20 mm dovetail slot is 0.95 mm (>= 0.80 mm)
    # while staying +0.10 mm clear of XIAO PCB (X_max=+12.50) and +1.10 mm clear of USB-C cutout!
    dovetail_ys = [-12.8, +12.8]
    dt_z0 = z_rear
    dt_z1 = z_pcb_rear - 0.4
    dt_boss_w = mp.dovetail_depth + 0.95  # 2.15 mm -> 0.95 mm wall behind slot
    dt_boss_h = 5.40                      # Y in [dy - 2.70, dy + 2.70]
    for dy in dovetail_ys:
        for side in (-1, +1):
            boss_cx = side * (ox / 2.0 - dt_boss_w / 2.0)
            body = body.union(
                extrude_rounded_box(
                    dt_boss_w, dt_boss_h, dt_z0, dt_z1, radius=0.25, center=(boss_cx, dy)
                )
            )
            body = body.cut(
                make_dovetail_half_slot_x(
                    side=side,
                    outer_x=ox,
                    y_center=dy,
                    z0=dt_z0 - 0.1,
                    z1=dt_z1 + 0.1,
                    depth=mp.dovetail_depth,
                    neck_w=mp.dovetail_base_w,
                    back_w=mp.dovetail_tip_w,
                )
            )

    # 6. Right (+X) side USB Type-C cable-boot cutout + stepped/chamfered outer plug-overmold relief
    usbc_cut = xiao_spec["usb_c_port"]["housing_cutout_mm"]
    usbc_shell = xiao_spec["usb_c_port"]["shell_bbox_mm"]
    cut_yc = float(usbc_cut["y_center"])          # -2.50 mm
    cut_wy = float(usbc_cut["width_y"])           # 13.00 mm (Y in [-9.00, +4.00])
    cut_z0 = float(usbc_cut["z_min"])             # -8.40 mm
    cut_z1 = float(usbc_cut["z_max"])             # -1.60 mm
    cut_zc = 0.5 * (cut_z0 + cut_z1)              # -5.00 mm
    cut_hz = cut_z1 - cut_z0                      # 6.80 mm
    cut_r = float(usbc_cut["corner_radius"])      # 1.20 mm

    shell_x_max = float(usbc_shell["x_max"])      # 13.88 mm
    shell_zc = 0.5 * (float(usbc_shell["z_min"]) + float(usbc_shell["z_max"]))  # -4.65 mm

    # 6a. Exact inner through-wall cutout matching pcb_xiao_mechanical_interface.json
    body = body.cut(
        extrude_rounded_box_x(
            x0=px / 2.0 - 0.50,
            x1=ox / 2.0 + 0.50,
            width_y=cut_wy,
            height_z=cut_hz,
            radius=cut_r,
            center_yz=(cut_yc, cut_zc),
        )
    )

    # 6b. Stepped outer overmold pocket + 45-deg entry chamfer on exterior face of +X wall:
    # Starts at step_x0 = 13.80 mm (0.08 mm inside USB-C shell tip X=13.88 mm, leaving 1.05 mm
    # solid inner wall X in [12.75, 13.80] >= 0.80 mm & 100% light-tight above Z=-1.60 mm!).
    # Clears a 12.0 x 6.5 mm USB-C plug overmold centered coaxially on the receptacle (Z=-4.65 mm
    # -> Z in [-7.90, -1.40], Y in [-8.50, +3.50]) while keeping >= 0.80 mm top/bottom wall rim!
    step_x0 = min(round(shell_x_max - 0.08, 3), round(ox / 2.0 - 0.95, 3))  # 13.80 mm
    cham_depth = 0.20
    cham_x0 = round(ox / 2.0 - cham_depth, 3)                                # 14.55 mm
    step_wy = cut_wy + 0.60                                                  # 13.60 mm (Y in [-9.30, +4.30])
    step_z0 = cut_z0 - 0.30                                                  # -8.70 mm (1.70 mm above rear)
    step_z1 = min(-1.10, max(cut_z1 + 0.50, round(shell_zc + 3.25 + 0.30, 3)))  # -1.10 mm (1.10 mm below Z=0)
    step_zc = 0.5 * (step_z0 + step_z1)                                      # -4.90 mm
    step_hz = step_z1 - step_z0                                              # 7.60 mm

    body = body.cut(
        extrude_rounded_box_x(
            x0=step_x0,
            x1=ox / 2.0 + 0.50,
            width_y=step_wy,
            height_z=step_hz,
            radius=cut_r,
            center_yz=(cut_yc, step_zc),
        )
    )
    # 45-degree entry chamfer from cham_x0 (14.55) to outer wall face (14.75):
    # expands +0.20 mm on all 4 sides -> outer rim at X=14.75 has Z in [-8.90, -0.90] (>=0.90 mm wall!)
    # and Y in [-9.50, +4.50] (+0.60 mm clear of lower dovetail boss at Y=-10.10 mm!).
    cham_wy = step_wy + 2.0 * cham_depth                                     # 14.00 mm
    cham_hz = step_hz + 2.0 * cham_depth                                     # 8.00 mm
    cham_r = cut_r + cham_depth                                              # 1.40 mm
    body = body.cut(
        loft_rounded_box_x(
            x0=cham_x0,
            x1=ox / 2.0,
            w0_y=step_wy,
            h0_z=step_hz,
            r0=cut_r,
            w1_y=cham_wy,
            h1_z=cham_hz,
            r1=cham_r,
            center_yz=(cut_yc, step_zc),
        )
    )
    # Clean overshoot cut outside X = ox/2 so outer face triangles stay crisp
    body = body.cut(
        extrude_rounded_box_x(
            x0=ox / 2.0 - 0.01,
            x1=ox / 2.0 + 0.50,
            width_y=cham_wy,
            height_z=cham_hz,
            radius=cham_r,
            center_yz=(cut_yc, step_zc),
        )
    )

    # 7. Subtle light-trapped rear thermal/RF ventilation slots (shielded from LEDs by solid 1.6mm FR4).
    # Leaves bottom FPC antenna adhesion zone (Y in [-15.5, -11.8]) completely smooth and flat!
    # 7a. Two upper thermal exhaust slots behind TM5020A (Y = +13.0 and +9.2 mm) + internal light-trap fin
    vent_w = 12.0
    vent_h = 1.8
    for vy in (+13.0, +9.2):
        body = body.cut(
            extrude_rounded_box(
                vent_w, vent_h, z_rear - 0.2, z_cavity_floor + 0.2, radius=0.5, center=(0.0, vy)
            )
        )
    # Internal light-trap fin centered between the two upper vents (0-deg overhang, clears TM5020A by 3.75mm)
    body = body.union(
        extrude_rounded_box(
            vent_w + 1.0,
            1.0,
            z_cavity_floor - 0.1,
            z_cavity_floor + 1.3,
            radius=0.2,
            center=(0.0, +11.1),
        )
    )
    # 7b. Left (-X) RF/thermal intake slot aligned with the left RF keepout zone (X in [-11.1, -9.3], Y in [-7.5, +2.5])
    body = body.cut(
        extrude_rounded_box(
            1.8, 10.0, z_rear - 0.2, z_cavity_floor + 0.2, radius=0.5, center=(-10.2, cut_yc)
        )
    )

    # 8. Four corner M2 clearance holes + rear counterbores for M2 SHCS heads
    body = _cut_corner_holes(body, bolt_coords, z_rear, z_rim_top + mp.rabbet_depth, mp.screw_clearance_dia)
    for bx, by in bolt_coords:
        body = body.cut(
            extrude_cylinder(
                bx, by, z_rear - 0.1, z_rear + mp.screw_head_depth, mp.screw_head_dia
            )
        )

    meta = {
        "variant": "aio_xiao_typec",
        "z_min": z_rear,
        "z_max": z_rim_top + mp.rabbet_depth - 0.20,
        "z_cavity_floor": z_cavity_floor,
        "z_pcb_seat": z_pcb_rear - EPS_CONTACT,
        "dovetail_ys": dovetail_ys,
        "dovetail_z0": dt_z0,
        "dovetail_z1": dt_z1,
        "dovetail_backing_wall_mm": round(dt_boss_w - mp.dovetail_depth, 3),
        "usbc_cutout_inner_mm": {
            "y_min": round(cut_yc - cut_wy / 2.0, 3),
            "y_max": round(cut_yc + cut_wy / 2.0, 3),
            "z_min": cut_z0,
            "z_max": cut_z1,
            "corner_radius": cut_r,
        },
        "usbc_cutout_outer_step_mm": {
            "x_start": step_x0,
            "x_chamfer_start": cham_x0,
            "inner_wall_step_mm": round(step_x0 - px / 2.0, 3),
            "y_min": round(cut_yc - step_wy / 2.0, 3),
            "y_max": round(cut_yc + step_wy / 2.0, 3),
            "z_min": step_z0,
            "z_max": step_z1,
            "outer_chamfer_y_range": [round(cut_yc - cham_wy / 2.0, 3), round(cut_yc + cham_wy / 2.0, 3)],
            "outer_chamfer_z_range": [round(step_zc - cham_hz / 2.0, 3), round(step_zc + cham_hz / 2.0, 3)],
            "top_rim_min_wall_mm": round(z_rim_top - (step_zc + cham_hz / 2.0), 3),
            "bottom_rim_min_wall_mm": round((step_zc - cham_hz / 2.0) - z_rear, 3),
        },
    }
    return body, meta


def build_layer2_honeycomb_baffle(
    pcb: PCBSpec, opt: OpticalSpec, mp: MechanicalParams, env: Dict[str, Any]
) -> Tuple[cq.Workplane, cq.Workplane, Dict[str, float]]:
    """
    Layer 2: 3x4 Honeycomb Anti-Crosstalk Baffle + Film Mask Retainer Tray
    and separate thin printable Film Mask Clamp Frame.
    Print orientation: Rear PCB-mating face on build plate (Z=EPS_CONTACT), growing in +Z.
    """
    ox, oy = env["outer_x"], env["outer_y"]
    bolt_coords = env["bolt_coords"]

    z0 = EPS_CONTACT
    z_film_seat = opt.z_film - EPS_CONTACT
    film_tray_rim_h = 1.40  # raised lip around film + doubles as male light-trap tongue
    z_top = z_film_seat + film_tray_rim_h

    # 1. Solid outer block from z0 to z_film_seat
    body = extrude_rounded_box(ox, oy, z0, z_film_seat, radius=1.2)

    # 2. Female 45-deg light-trap pocket at bottom (-Z) mating Layer 1's male tongue
    # Wait: Layer 1's male tongue is OUTSIDE the 3x4 honeycomb core (outer_x - 2.3 = 27.2mm,
    # inner = 25.3mm, whereas honeycomb grid spans ~20.8 x 27.4mm).
    # Let's cut ONLY the perimeter rabbet groove (ring!) so the solid 3x4 honeycomb core
    # stays intact all the way down to Z = EPS_CONTACT touching the PCB!
    skirt_w = mp.rabbet_step_w  # 0.95mm
    groove_ox = ox - 2.0 * skirt_w
    groove_oy = oy - 2.0 * skirt_w
    groove_w = mp.rabbet_step_w + 2.0 * mp.clearance_rabbet  # 1.35mm wide ring groove
    groove_ix = groove_ox - 2.0 * groove_w
    groove_iy = groove_oy - 2.0 * groove_w
    groove_depth = mp.rabbet_depth + 0.15  # 1.75mm

    groove = extrude_rect_tube(
        groove_ox,
        groove_oy,
        groove_ix,
        groove_iy,
        z0 - 0.05,
        z0 + groove_depth,
        outer_r=0.4,
        inner_r=0.2,
    )
    body = body.cut(groove)

    # 3. Cut 3x4 independent square light tunnels centered at exact LED coordinates!
    tunnel_w = round(pcb.pitch_x - mp.baffle_wall_min, 3)
    tunnel_h = round(pcb.pitch_y - mp.baffle_wall_min, 3)
    # Ensure generous LED package clearance (>= package + 0.6mm)
    max_led_w = max(l.width for l in pcb.leds)
    max_led_l = max(l.length for l in pcb.leds)
    assert tunnel_w >= max_led_w + 0.4, f"Tunnel X ({tunnel_w}) too tight for LED ({max_led_w})"
    assert tunnel_h >= max_led_l + 0.4, f"Tunnel Y ({tunnel_h}) too tight for LED ({max_led_l})"

    for led in pcb.leds:
        tunnel = extrude_rounded_box(
            tunnel_w,
            tunnel_h,
            z0 - 0.2,
            z_film_seat + 0.2,
            radius=0.25,
            center=(led.x, led.y),
        )
        body = body.cut(tunnel)

    # 4. Precision recessed film mask tray & male light-trap tongue on front (+Z) face
    body = _add_male_tongue(body, ox, oy, z_film_seat, mp)

    # Also build a flat recessed pocket lip for the phototypesetting film
    # Film pocket sits inside the male tongue opening:
    film_px = opt.film_width + 2.0 * mp.clearance_film
    film_py = opt.film_height + 2.0 * mp.clearance_film
    # Ensure male tongue inner opening >= film pocket
    tongue_ix = ox - 2.0 * (mp.rabbet_step_w + mp.clearance_rabbet + mp.rabbet_step_w)
    tongue_iy = oy - 2.0 * (mp.rabbet_step_w + mp.clearance_rabbet + mp.rabbet_step_w)
    if film_px < tongue_ix - 0.4 and film_py < tongue_iy - 0.4:
        # Add thin alignment perimeter ledge around film sheet (height 0.50mm)
        tray_ring = extrude_rect_tube(
            tongue_ix + 0.1,
            tongue_iy + 0.1,
            film_px,
            film_py,
            z_film_seat - 0.05,
            z_film_seat + 0.55,
            outer_r=0.2,
            inner_r=0.2,
        )
        body = body.union(tray_ring)

    # 5. Four corner M2 through-holes
    body = _cut_corner_holes(body, bolt_coords, z0, z_top + 1.0, mp.screw_clearance_dia)

    # 6. Dedicated printable Film Mask Clamp Frame (`layer2_film_clamp`)
    # Clamps film perimeter flat without obstructing ANY of the 12 reticles!
    z_clamp0 = opt.z_film + opt.film_thickness + EPS_CONTACT
    z_clamp1 = z_clamp0 + 0.90  # 0.90mm thick (>=0.80mm printable!)
    # Outer fits inside film pocket with 0.15mm clearance per side
    clamp_ox = min(film_px - 0.30, tongue_ix - 0.40)
    clamp_oy = min(film_py - 0.30, tongue_iy - 0.40)
    # Inner window strictly clears all 12 tunnels by +0.20mm
    grid_span_x = (max(l.x for l in pcb.leds) - min(l.x for l in pcb.leds)) + tunnel_w
    grid_span_y = (max(l.y for l in pcb.leds) - min(l.y for l in pcb.leds)) + tunnel_h
    clamp_ix = min(clamp_ox - 2.0 * 0.95, grid_span_x + 0.20)
    clamp_iy = min(clamp_oy - 2.0 * 0.95, grid_span_y + 0.20)
    # Ensure clamp frame rim is >= 0.95mm wide everywhere
    clamp_ix = min(clamp_ix, clamp_ox - 1.90)
    clamp_iy = min(clamp_iy, clamp_oy - 1.90)

    film_clamp = extrude_rect_tube(
        clamp_ox, clamp_oy, clamp_ix, clamp_iy, z_clamp0, z_clamp1, outer_r=0.3, inner_r=0.2
    )

    meta = {
        "z_min": z0,
        "z_film_seat": z_film_seat,
        "z_max": z_film_seat + mp.rabbet_depth - 0.20,
        "tunnel_w": tunnel_w,
        "tunnel_h": tunnel_h,
        "baffle_wall_x": round(pcb.pitch_x - tunnel_w, 3),
        "baffle_wall_y": round(pcb.pitch_y - tunnel_h, 3),
        "clamp_z0": z_clamp0,
        "clamp_z1": z_clamp1,
    }
    return body, film_clamp, meta


def _compute_lens_edge_z(lens: LensElement) -> Tuple[float, float]:
    """Compute rear and front Z coordinates of the cylindrical outer rim of a lens."""
    et = max(0.3, min(lens.edge_thickness, lens.center_thickness))
    sag_total = max(0.0, lens.center_thickness - et)
    rad = lens.diameter / 2.0
    if abs(lens.r1) > rad * 1.02 or abs(lens.r2) > rad * 1.02:
        s1 = abs(lens.r1) - math.sqrt(max(1e-6, lens.r1**2 - rad**2)) if abs(lens.r1) > rad * 1.02 else 0.0
        s2 = abs(lens.r2) - math.sqrt(max(1e-6, lens.r2**2 - rad**2)) if abs(lens.r2) > rad * 1.02 else 0.0
        if s1 + s2 > 1e-4:
            scale = sag_total / (s1 + s2)
            s1 *= scale
            s2 *= scale
        else:
            s1 = s2 = sag_total / 2.0
    else:
        s1 = s2 = sag_total / 2.0
    return lens.z_rear_vertex + s1, lens.z_front_vertex - s2


def build_layer3_optics_cartridge(
    pcb: PCBSpec, opt: OpticalSpec, mp: MechanicalParams, env: Dict[str, Any]
) -> Tuple[Dict[str, cq.Workplane], Dict[str, Any]]:
    """
    Layer 3: Modular Optical Barrel / Lens Cartridge parameterized from `opt`.
    Works seamlessly for BOTH Approach A (micro-lenslet plate + main objective)
    and Approach B (wedge/prism/tilt mount + single main objective).

    Print orientation: Rear (-Z) flat on build plate, growing in +Z.
    All internal shelves and anti-glare ribs use 45-deg undersides -> ZERO supports!
    """
    ox, oy = env["outer_x"], env["outer_y"]
    bolt_coords = env["bolt_coords"]

    # Layer 3 spans from Layer 2's front face (z_film + EPS) to Layer 4's rear interface
    z_start = opt.z_film + EPS_CONTACT
    z_end = opt.z_screen_inner - 2.60  # Leaves room for Layer 4 screen retainer & tongue

    # Main hollow barrel shell
    inner_x = ox - 2.0 * mp.wall_side_x
    inner_y = oy - 2.0 * mp.wall_top_y
    barrel = extrude_rect_tube(ox, oy, inner_x, inner_y, z_start, z_end, outer_r=1.2, inner_r=0.4)

    # Rear (-Z) female groove mating Layer 2's male tongue (ring groove = zero overhang inside!)
    skirt_w = mp.rabbet_step_w
    groove_ox = ox - 2.0 * skirt_w
    groove_oy = oy - 2.0 * skirt_w
    groove_w = mp.rabbet_step_w + 2.0 * mp.clearance_rabbet
    groove_ix = groove_ox - 2.0 * groove_w
    groove_iy = groove_oy - 2.0 * groove_w
    barrel = barrel.cut(
        extrude_rect_tube(
            groove_ox,
            groove_oy,
            groove_ix,
            groove_iy,
            z_start - 0.05,
            z_start + mp.rabbet_depth + 0.15,
            outer_r=0.4,
            inner_r=0.2,
        )
    )

    # Front (+Z) upward-facing female light-trap groove mating Layer 4's rear male tongue (0-deg overhang!)
    barrel = barrel.cut(
        extrude_rect_tube(
            groove_ox,
            groove_oy,
            groove_ix,
            groove_iy,
            z_end - (mp.rabbet_depth + 0.15),
            z_end + 0.05,
            outer_r=0.4,
            inner_r=0.2,
        )
    )

    # Four corner tie-bolt bosses running full height inside the 4 corners of the barrel
    # (filled to outer wall corners so zero trapped internal corner air voids remain!)
    barrel = _add_corner_bosses_solid(
        barrel, bolt_coords, z_start + 2.0, z_end - 2.0, mp.boss_outer_dia,
        corner_fill_inner_xy=(inner_x, inner_y),
    )

    parts: Dict[str, cq.Workplane] = {}
    lens_seats_meta: List[Dict[str, Any]] = []
    prefix = f"layer3_{opt.approach}"

    # Build internal lens seats & retainers for every optical element in `opt.lenses`
    for lens in opt.lenses:
        if lens.kind == "main_objective":
            z_edge_r, z_edge_f = _compute_lens_edge_z(lens)
            bore_d = lens.diameter + 2.0 * mp.clearance_lens_rad
            # Ensure clear aperture lip is conservative (radial shelf 0.85mm)
            lip_d = lens.diameter - 1.70
            # Positive lens bulkhead spans from z_edge_r - 1.30 to z_edge_f + 2.20
            # (leaves +0.20mm clearance above the 2.10mm-thick JLC3DP-compliant lenslet_cover!)
            z_bulk0 = max(z_start + 2.2, z_edge_r - 1.30)
            z_bulk1 = min(z_end - 2.2, z_edge_f + 2.2)
            # Bulkhead solid inside barrel
            bulk = extrude_rounded_box(inner_x + 0.6, inner_y + 0.6, z_bulk0, z_bulk1, radius=0.3)
            # Cut central clear aperture all the way through bulkhead
            bulk = bulk.cut(extrude_cylinder(0.0, 0.0, z_bulk0 - 0.2, z_bulk1 + 0.2, lip_d))
            # Spherical dome clearance relief below z_edge_r so convex front face never touches plastic lip!
            if lens.z_rear_vertex < z_edge_r - 0.05:
                relief_z0 = min(z_bulk0 - 0.1, lens.z_rear_vertex - 0.25)
                relief_d1 = lens.diameter - 0.04  # tangent rim seat at z_edge_r, zero curved-face graze!
                relief_cone = extrude_frustum(
                    0.0, 0.0, relief_z0, z_edge_r - EPS_CONTACT + 0.05, lip_d + 0.5, relief_d1
                )
                bulk = bulk.cut(relief_cone)
            # Cut cylindrical lens pocket starting at z_edge_r - EPS_CONTACT upward
            bulk = bulk.cut(
                extrude_cylinder(0.0, 0.0, z_edge_r - EPS_CONTACT, z_bulk1 + 0.2, bore_d)
            )
            # Self-supporting underside chamfer below bulkhead (strictly above 2.10mm lenslet_cover at 25.952mm!)
            chamfer_h = min(1.40, max(0.8, (min(inner_x, inner_y) - lip_d) / 2.0))
            z_cham0 = max(z_start + 2.0, z_bulk0 - chamfer_h)
            if z_bulk0 > z_cham0 + 0.4:
                under = extrude_rounded_box(inner_x + 0.6, inner_y + 0.6, z_cham0, z_bulk0 + 0.05, radius=0.3)
                cone = extrude_frustum(0.0, 0.0, z_cham0 - 0.05, z_bulk0 + 0.1, min(inner_x, inner_y) - 0.2, lip_d)
                barrel = barrel.union(under.cut(cone))

            barrel = barrel.union(bulk)
            # Ensure main lens pocket doesn't eat outer shell wall
            # (Outer shell is already solid outside inner_x/inner_y; bore_d <= inner_x + 2.0)
            if bore_d > inner_x - 0.2:
                # Carve pocket smoothly into the thick 2.0mm side walls (keeps >=1.9mm wall!)
                barrel = barrel.cut(
                    extrude_cylinder(0.0, 0.0, z_edge_r - EPS_CONTACT, z_bulk1 + 0.2, bore_d)
                )

            # Printable snap/press retaining ring holding main lens positively in Z
            ret_z0 = z_edge_f + EPS_CONTACT
            ret_z1 = min(z_bulk1 - 0.1, ret_z0 + 1.50)
            ret_od = bore_d - 0.25  # 0.125mm radial clearance in bore
            ret_id = lip_d
            retainer = extrude_cylinder(0.0, 0.0, ret_z0, ret_z1, ret_od).cut(
                extrude_cylinder(0.0, 0.0, ret_z0 - 0.1, ret_z1 + 0.1, ret_id)
            )
            # Small C-split gap (1.2mm) so retainer springs cleanly into bore without glue!
            retainer = retainer.cut(
                extrude_rounded_box(1.4, ret_od / 2.0 + 1.0, ret_z0 - 0.1, ret_z1 + 0.1, center=(0.0, ret_od / 4.0))
            )
            parts[f"{prefix}_main_retainer"] = retainer
            lens_seats_meta.append(
                {
                    "name": lens.name,
                    "bore_d": bore_d,
                    "lip_d": lip_d,
                    "z_seat": z_edge_r - EPS_CONTACT,
                    "retainer_z0": ret_z0,
                    "retainer_z1": ret_z1,
                }
            )

        elif lens.kind == "array_lenslet":
            z_edge_r, z_edge_f = _compute_lens_edge_z(lens)
            # Integrated Monolithic 3D-Printed Part:
            #   1) 3x4 Tapered Front Anti-Ghosting Baffle (z_baffle_bot .. z_edge_r)
            #      eliminates the 60.4% inter-lenslet ghosting down to 0.00%!
            #   2) Precision Coplanar Micro-Lenslet Carrier Plate (z_edge_r .. plate_z1)
            #      holding 12x Ø4.0mm f=9.0mm N-BK7 micro-lenses at alpha=0.8242.
            # Print orientation: flat film-facing base (plate_z0) on build plate -> <8 deg taper, ZERO supports!
            # Start strictly above Layer 2's male tongue top (z_film + rabbet_depth - 0.20 = 13.40mm)
            z_l2_tongue_top = opt.z_film + mp.rabbet_depth - 0.20
            ledge_z0 = round(z_l2_tongue_top + 0.15, 3)  # 13.55mm (clear of Layer 2 tongue!)
            ledge_z1 = round(ledge_z0 + 0.80, 3)         # 14.35mm (0.80mm thick shelf!)
            plate_z0 = round(ledge_z1 + EPS_CONTACT, 3)  # 14.37mm
            # Top of seat plate ends just below z_edge_f so the 0.90mm front cover clamps all 12 lens rims cleanly!
            plate_z1 = round(z_edge_f - EPS_CONTACT, 3)
            plate_w = inner_x - 2.0 * mp.clearance_rabbet
            plate_h = inner_y - 2.0 * mp.clearance_rabbet

            # Support ledges on top/bottom (+Y/-Y) inner barrel walls (strictly clear of Layer 2 tongue & corner bosses!)
            for sy_sign in (-1.0, +1.0):
                ly_c = sy_sign * (inner_y / 2.0 - 0.65)
                barrel = barrel.union(
                    extrude_rounded_box(13.0, 1.30, ledge_z0, ledge_z1, radius=0.15, center=(0.0, ly_c))
                )

            # Build monolithic tapered front baffle + micro-lens carrier plate
            plate = extrude_rounded_box(plate_w, plate_h, plate_z0, plate_z1, radius=0.4)
            # Cut smooth corner clearance notches around the 4 corner tie-bolt bosses (0 floating slivers!)
            plate = _cut_corner_boss_notches(
                plate, bolt_coords, plate_z0, plate_z1, mp.boss_outer_dia + 0.5, plate_w, plate_h
            )

            bore_d = lens.diameter + 2.0 * mp.clearance_lens_rad  # 4.30mm for Ø4.0mm lens
            lip_d = lens.diameter - 0.60  # 3.40mm clear aperture lip
            # Cut 12 planar tapered frustum tunnels + optional rear dome relief + precision micro-lens pockets
            tunnels_union = None
            for led, (lx, ly) in zip(pcb.leds, lens.positions):
                t_loft = (
                    cq.Workplane("XY")
                    .workplane(offset=plate_z0 - 0.15)
                    .center(led.x, led.y)
                    .rect(5.40, 5.40)
                    .workplane(offset=(z_edge_r - plate_z0) + 0.05)
                    .center(lx - led.x, ly - led.y)
                    .rect(3.40, 3.40)
                    .loft(combine=True, ruled=True)
                )
                c_bore = extrude_cylinder(lx, ly, lens.z_rear_vertex - 0.20, plate_z1 + 0.2, lip_d)
                c_pock = extrude_cylinder(lx, ly, z_edge_r - EPS_CONTACT, plate_z1 + 0.2, bore_d)
                cell_cut = t_loft.union(c_bore).union(c_pock)
                if lens.z_rear_vertex < z_edge_r - 0.03:
                    c_relief = extrude_frustum(
                        lx, ly, lens.z_rear_vertex - 0.12, z_edge_r - EPS_CONTACT + 0.03, lip_d, lens.diameter - 0.10
                    )
                    cell_cut = cell_cut.union(c_relief)
                tunnels_union = cell_cut if tunnels_union is None else tunnels_union.union(cell_cut)
            plate = plate.cut(tunnels_union)

            parts[f"{prefix}_lenslet_plate"] = plate

            # 2.10mm-thick 12-hole Front Micro-Lens Retaining Cover Plate (100% glue-free clamping,
            # JLC3DP SLA >= 2.0mm min-dim & anti-warping compliant!)
            # Print orientation: rear face down -> 0.0% overhang, ZERO supports!
            cover_z0 = round(z_edge_f + EPS_CONTACT, 3)   # 23.852 mm
            cover_z1 = round(cover_z0 + 2.10, 3)          # 25.952 mm (25.10 x 38.10 x 2.10 mm)
            cover_top_flare_d = 4.20                      # Ø4.20mm top flare -> 0.946mm wall at 5.1465mm pitch!
            cover = extrude_rounded_box(plate_w, plate_h, cover_z0, cover_z1, radius=0.4)
            cover = _cut_corner_boss_notches(
                cover, bolt_coords, cover_z0, cover_z1, mp.boss_outer_dia + 0.5, plate_w, plate_h
            )
            cover_cuts = None
            for lx, ly in lens.positions:
                c_thru = extrude_cylinder(lx, ly, cover_z0 - 0.2, cover_z1 + 0.2, lip_d)
                dome_top = min(cover_z1 - 0.40, lens.z_front_vertex + 0.08)
                if lens.z_front_vertex > z_edge_f + 0.03:
                    # Conical clearance relief on lens-facing (-Z) side so both glass & resin domes clear cleanly!
                    c_front_rel = extrude_frustum(
                        lx, ly, cover_z0 - 0.05, dome_top, lens.diameter - 0.06, lip_d
                    )
                    c_thru = c_thru.union(c_front_rel)
                # Smooth outward optical flare toward +Z (Ø3.40 -> Ø4.20mm) -> 0/144 rays blocked & 0% overhang!
                c_top_flare = extrude_frustum(
                    lx, ly, dome_top - 0.02, cover_z1 + 0.05, lip_d, cover_top_flare_d
                )
                c_thru = c_thru.union(c_top_flare)
                cover_cuts = c_thru if cover_cuts is None else cover_cuts.union(c_thru)
            cover = cover.cut(cover_cuts)
            parts[f"{prefix}_lenslet_cover"] = cover

            lens_seats_meta.append(
                {
                    "name": lens.name,
                    "count": len(lens.positions),
                    "bore_d": bore_d,
                    "lip_d": lip_d,
                    "plate_z0": plate_z0,
                    "plate_z1": plate_z1,
                    "cover_z0": cover_z0,
                    "cover_z1": cover_z1,
                    "cover_thickness_mm": round(cover_z1 - cover_z0, 3),
                    "cover_top_flare_dia_mm": cover_top_flare_d,
                    "cover_inter_hole_min_wall_mm": round(5.1465 - cover_top_flare_d, 4),
                    "integrated_front_anti_ghosting_baffle": True,
                    "glue_free_front_cover": True,
                }
            )

        elif lens.kind == "wedge_plate":
            # Rectangular wedge / prism steering plate (Approach B)
            pw = (lens.width_x or opt.film_width) + 2.0 * mp.clearance_film
            ph = (lens.height_y or opt.film_height) + 2.0 * mp.clearance_film
            seat_z = lens.z_rear_vertex - EPS_CONTACT
            # Support ledge inside barrel
            ledge_w = 1.20
            ledge_z0 = max(z_start + 0.20, seat_z - 1.20)
            if seat_z - ledge_z0 < 0.40:
                ledge_z0 = max(z_start + 0.05, seat_z - 0.80)
            if seat_z > ledge_z0 + 0.20:
                ledge = extrude_rect_tube(
                    inner_x + 0.4,
                    inner_y + 0.4,
                    min(inner_x - 2.0 * ledge_w, pw - 1.4),
                    min(inner_y - 2.0 * ledge_w, ph - 1.4),
                    ledge_z0,
                    seat_z,
                    outer_r=0.3,
                    inner_r=0.2,
                )
                barrel = barrel.union(ledge)
            # Printable rectangular clamp frame holding wedge plate flat
            ret_z0 = lens.z_front_vertex + EPS_CONTACT
            ret_z1 = ret_z0 + 1.00
            ret_ox = min(inner_x - 0.40, pw)
            ret_oy = min(inner_y - 0.40, ph)
            wedge_ret = extrude_rect_tube(
                ret_ox, ret_oy, ret_ox - 2.2, ret_oy - 2.2, ret_z0, ret_z1, outer_r=0.3, inner_r=0.2
            )
            for bx, by in bolt_coords:
                wedge_ret = wedge_ret.cut(
                    extrude_cylinder(bx, by, ret_z0 - 0.2, ret_z1 + 0.2, mp.boss_outer_dia + 0.5)
                )
            parts[f"{prefix}_wedge_retainer"] = wedge_ret
            lens_seats_meta.append(
                {
                    "name": lens.name,
                    "seat_z": seat_z,
                    "retainer_z0": ret_z0,
                    "retainer_z1": ret_z1,
                }
            )

    # Internal anti-glare baffle ribs in the projection chamber (between frontmost lens and screen)
    frontmost_lens_z = max((l.z_front_vertex for l in opt.lenses), default=z_start + 15.0)
    chamber_z0 = frontmost_lens_z + 3.0
    chamber_z1 = z_end - 3.0
    if chamber_z1 - chamber_z0 >= 6.0:
        n_ribs = 2
        rib_depth = 0.90  # gentle knife-edge anti-glare ribs, safely outside ray cone
        for k in range(n_ribs):
            rz = chamber_z0 + (k + 0.5) * (chamber_z1 - chamber_z0) / n_ribs
            # 45-deg triangular sawtooth profile (0.9mm radial x 1.0mm Z -> 45-deg support-free!)
            rib_solid = (
                cq.Workplane("XY")
                .workplane(offset=rz - 0.95)
                .rect(inner_x + 0.4, inner_y + 0.4)
                .workplane(offset=0.95)
                .rect(inner_x + 0.4, inner_y + 0.4)
                .loft(combine=True)
            )
            rib_cut = (
                cq.Workplane("XY")
                .workplane(offset=rz - 1.00)
                .rect(inner_x, inner_y)
                .workplane(offset=1.05)
                .rect(inner_x - 2.0 * rib_depth, inner_y - 2.0 * rib_depth)
                .loft(combine=True)
            )
            barrel = barrel.union(rib_solid.cut(rib_cut))

    # Re-cut clean M2 bolt clearance bores through the entire Layer 3 barrel
    barrel = _cut_corner_holes(barrel, bolt_coords, z_start, z_end, mp.screw_clearance_dia)
    parts[f"{prefix}_barrel"] = barrel

    meta = {
        "approach": opt.approach,
        "z_min": z_start,
        "z_max": z_end,
        "length_z": round(z_end - z_start, 3),
        "lens_seats": lens_seats_meta,
    }
    return parts, meta


def build_layer3_monolithic_resin_optics(
    pcb: PCBSpec,
    opt: OpticalSpec,
    mp: MechanicalParams,
    env: Dict[str, Any],
    mono_spec: Dict[str, Any],
) -> Tuple[cq.Workplane, cq.Workplane, Dict[str, Any]]:
    """
    Build the drop-in low-cost Monolithic Clear-Resin SLA 3x4 Micro-Lens Array Plate
    (`layer3_approach_a_monolithic_lenslet_array`) and matching matte-black 3x4 Tapered
    Front Anti-Ghosting Baffle (`layer3_approach_a_front_baffle_monolithic`).

    Drop-in compatible with ZERO changes to Layer 1 (all 3 PCB variants), Layer 2,
    Layer 3 barrel / lenslet_cover / main_retainer, Layer 4, or mask_artwork_a.svg!
    """
    ox, oy = env["outer_x"], env["outer_y"]
    bolt_coords = env["bolt_coords"]
    inner_x = ox - 2.0 * mp.wall_side_x
    inner_y = oy - 2.0 * mp.wall_top_y
    plate_w = inner_x - 2.0 * mp.clearance_rabbet  # 25.10 mm
    plate_h = inner_y - 2.0 * mp.clearance_rabbet  # 38.10 mm

    presc = mono_spec["monolithic_plate_prescription"]
    z_rear_flat = float(presc["z_rear_flat_mm"])          # 22.0822 mm
    z_front_flat = float(presc["z_front_flat_mm"])        # 23.8322 mm (UNCHANGED -> untouched cover clamps it!)
    substrate_t = float(presc["substrate_thickness_mm"])  # 1.7500 mm
    dome_dia = float(presc["dome_diameter_mm"])           # 3.8000 mm
    alpha_mono = float(presc["decenter_scale_alpha"])     # 0.79713
    R_abs = abs(float(presc["R2_mm"]))                    # 5.0259 mm
    r_opt = dome_dia / 2.0
    sag = R_abs - math.sqrt(R_abs * R_abs - r_opt * r_opt)
    z_dome_apex = z_front_flat + sag
    z_sph_c = z_dome_apex - R_abs

    positions = [(round(led.x * alpha_mono, 5), round(led.y * alpha_mono, 5)) for led in pcb.leds]
    lip_d = 3.40  # Ø3.40 mm clear aperture matching untouched lenslet_cover & baffle exit

    # 1. Monolithic Clear-Resin 3x4 Micro-Lens Array Plate (exact analytical NURBS spheres!)
    # Flat -Z rear optical face at z_rear_flat, 1.00 mm warp-resistant substrate to z_front_flat,
    # zero recessed pockets around domes so JLC3DP polishing & clear-coating reaches every surface!
    lens_plate = extrude_rounded_box(plate_w, plate_h, z_rear_flat, z_front_flat, radius=0.4)
    lens_plate = _cut_corner_boss_notches(
        lens_plate, bolt_coords, z_rear_flat, z_front_flat, mp.boss_outer_dia + 0.5, plate_w, plate_h
    )
    # Subtle perimeter orientation notch on +X/+Y edge (clear of all domes, cover, & M2 bosses)
    notch_cut = extrude_rounded_box(
        1.20, 1.20, z_rear_flat - 0.2, z_front_flat + 0.2,
        radius=0.25, center=(plate_w / 2.0, 12.0),
    )
    lens_plate = lens_plate.cut(notch_cut)

    # Full 360-deg analytical sphere with poles rotated 90 deg around X to Y=+/-R (outside dome cap!):
    # yields 12 exact full circular SPHERICAL_SURFACE entities in STEP and 0 non-manifold edges in STL!
    full_sphere = (
        cq.Workplane("XY")
        .workplane(offset=z_sph_c)
        .sphere(R_abs)
        .rotate((0.0, 0.0, z_sph_c), (1.0, 0.0, z_sph_c), 90.0)
    )
    trim_box = (
        cq.Workplane("XY")
        .workplane(offset=z_front_flat - 0.15)
        .rect(2.0 * R_abs + 2.0, 2.0 * R_abs + 2.0)
        .extrude((z_dome_apex + 1.0) - (z_front_flat - 0.15))
    )
    dome_proto = full_sphere.intersect(trim_box)
    # Sanity-assert exact circularity & symmetry of dome prototype!
    dbb = dome_proto.val().BoundingBox()
    assert abs(dbb.xmin + dbb.xmax) < 1e-4 and abs(dbb.ymin + dbb.ymax) < 1e-4, f"Asymmetric dome: {dbb}"
    assert dbb.xmax > r_opt and dbb.ymax > r_opt, f"Dome radius too small: {dbb}"
    assert abs(dbb.zmax - z_dome_apex) < 1e-4, f"Dome apex mismatch: {dbb.zmax} vs {z_dome_apex}"

    for lx, ly in positions:
        lens_plate = lens_plate.union(dome_proto.translate((lx, ly, 0.0)))

    # 2. Matching Matte-Black 3x4 Tapered Front Anti-Ghosting Baffle (`layer3_approach_a_front_baffle_monolithic`)
    # Sits on identical barrel ledges at plate_z0 = 14.37 mm, ending flat at z_rear_flat - EPS_CONTACT (22.8122 mm)
    # with 12x Ø3.40 mm circular exit apertures blocking 100% of neighbor crosstalk & lateral substrate light-piping!
    z_l2_tongue_top = opt.z_film + mp.rabbet_depth - 0.20
    plate_z0 = round(z_l2_tongue_top + 0.15 + 0.80 + EPS_CONTACT, 3)  # 14.37 mm (exact match to barrel ledges)
    baffle_z1 = round(z_rear_flat - EPS_CONTACT, 4)                   # 22.8122 mm
    baffle_h = baffle_z1 - plate_z0

    front_baffle = extrude_rounded_box(plate_w, plate_h, plate_z0, baffle_z1, radius=0.4)
    front_baffle = _cut_corner_boss_notches(
        front_baffle, bolt_coords, plate_z0, baffle_z1, mp.boss_outer_dia + 0.5, plate_w, plate_h
    )
    front_baffle = front_baffle.cut(
        extrude_rounded_box(
            1.20, 1.20, plate_z0 - 0.2, baffle_z1 + 0.2,
            radius=0.25, center=(plate_w / 2.0, 12.0),
        )
    )

    tunnels_union = None
    for led, (lx, ly) in zip(pcb.leds, positions):
        t_loft = (
            cq.Workplane("XY")
            .workplane(offset=plate_z0 - 0.20)
            .center(led.x, led.y)
            .rect(5.40, 5.40)
            .workplane(offset=baffle_h + 0.40)
            .center(lx - led.x, ly - led.y)
            .circle(lip_d / 2.0)
            .loft(combine=True, ruled=True)
        )
        tunnels_union = t_loft if tunnels_union is None else tunnels_union.union(t_loft)
    front_baffle = front_baffle.cut(tunnels_union)

    meta = {
        "variant": "monolithic_clear_resin_sla_8001",
        "material": mono_spec["material"]["name"],
        "nd": mono_spec["material"]["nd"],
        "Vd": mono_spec["material"]["Vd"],
        "dome_count": len(positions),
        "dome_diameter_mm": dome_dia,
        "decenter_scale_alpha": alpha_mono,
        "dome_positions_mm": [[round(x, 5), round(y, 5)] for x, y in positions],
        "R2_mm": -round(R_abs, 4),
        "dome_sag_mm": round(sag, 5),
        "substrate_thickness_mm": substrate_t,
        "total_z_height_mm": round(substrate_t + sag, 5),
        "z_rear_flat_mm": z_rear_flat,
        "z_front_flat_mm": z_front_flat,
        "z_dome_apex_mm": round(z_dome_apex, 5),
        "front_baffle_z0_mm": plate_z0,
        "front_baffle_z1_mm": baffle_z1,
        "front_baffle_exit_aperture_dia_mm": lip_d,
        "front_baffle_min_wall_mm": round(pcb.pitch_x - 5.40, 3),
        "analytical_spherical_surfaces_in_step": len(positions),
        "stl_tolerance_mm": 0.005,
        "stl_angular_tol_rad": 0.05,
    }
    return lens_plate, front_baffle, meta


def build_layer4_front_bezel(
    opt: OpticalSpec, mp: MechanicalParams, env: Dict[str, Any]
) -> Tuple[cq.Workplane, cq.Workplane, Dict[str, Any]]:
    """
    Layer 4: Front Screen Frame & Bezel + Screen Retaining Frame.
    Print orientation: Front bezel face flat on build plate (Z=z_front down),
    growing in -Z -> crisp PEI texture on front, ZERO supports!
    """
    ox, oy = env["outer_x"], env["outer_y"]
    bolt_coords = env["bolt_coords"]

    z_screen_in = opt.z_screen_inner  # Frosted side facing inward (-Z)
    z_screen_out = z_screen_in + opt.screen_thickness
    z_bezel_face = z_screen_out + mp.bezel_front_wall
    z_front = z_bezel_face + mp.bezel_hood_depth
    z_rear_body = z_screen_in - 2.60  # Matches Layer 3's z_end!

    # 1. Main bezel outer block from z_rear_body to z_front
    bezel = extrude_rounded_box(ox, oy, z_rear_body, z_front, radius=1.2)

    # 2. Front recessed anti-glare viewing hood (45-deg chamfered opening -> prints clean!)
    ap_x = opt.screen_aperture_x
    ap_y = opt.screen_aperture_y
    hood_x = min(ox - 2.4, ap_x + 2.0 * mp.bezel_hood_depth)
    hood_y = min(oy - 2.4, ap_y + 2.0 * mp.bezel_hood_depth)
    hood_cut = (
        cq.Workplane("XY")
        .workplane(offset=z_bezel_face - 0.05)
        .rect(ap_x, ap_y)
        .workplane(offset=mp.bezel_hood_depth + 0.15)
        .rect(hood_x, hood_y)
        .loft(combine=True)
    )
    bezel = bezel.cut(hood_cut)

    # Through viewing aperture through front bezel wall
    bezel = bezel.cut(
        extrude_rounded_box(ap_x, ap_y, z_screen_in - 1.0, z_bezel_face + 0.2, radius=0.4)
    )

    # 3. Recessed frosted screen pocket (screen sits at [z_screen_in, z_screen_out])
    scr_px = min(ox - 2.0 * 1.4, opt.screen_plate_x + 2.0 * mp.clearance_screen)
    scr_py = min(oy - 2.0 * 1.4, opt.screen_plate_y + 2.0 * mp.clearance_screen)
    bezel = bezel.cut(
        extrude_rounded_box(
            scr_px, scr_py, z_rear_body - 0.1, z_screen_out + EPS_CONTACT, radius=0.4
        )
    )

    # 4. Rear (-Z) male light-trap tongue pointing into Layer 3's front female groove
    # Note: when Layer 4 is printed front-down (+Z on bed), -Z grows UPWARD, so stepping
    # inward to form the male tongue has 0-deg overhang!
    inset = mp.rabbet_step_w + mp.clearance_rabbet
    t_ox = ox - 2.0 * inset
    t_oy = oy - 2.0 * inset
    t_ix = t_ox - 2.0 * mp.rabbet_step_w
    t_iy = t_oy - 2.0 * mp.rabbet_step_w
    rear_tongue = extrude_rect_tube(
        t_ox,
        t_oy,
        t_ix,
        t_iy,
        z_rear_body - (mp.rabbet_depth - 0.20),
        z_rear_body + 0.05,
        outer_r=0.4,
        inner_r=0.2,
    )
    bezel = bezel.union(rear_tongue)

    # 5. Four corner M2 heat-set insert bosses (Ø3.20mm x 4.2mm deep entering from rear!)
    for bx, by in bolt_coords:
        bezel = bezel.cut(
            extrude_cylinder(
                bx,
                by,
                z_rear_body - mp.rabbet_depth - 0.1,
                z_rear_body + mp.insert_depth,
                mp.insert_hole_dia,
            )
        )

    # 6. Side interlocking half-dovetail slots on +X and -X outer walls (for 4-6 digit ganging!)
    # Placed at Y = +/- 12.8mm (aligned with Layer 1 dovetails!), spanning [z_rear_body + 0.5, z_front - 0.5]
    # Check wall thickness behind 1.2mm slot: at Y = +/-12.8, screen pocket is scr_px (~23.5mm),
    # outer_x is 29.5mm -> solid wall = 3.0mm -> remaining wall behind slot = 1.80mm (>= 0.80mm)!
    dovetail_ys = [-12.8, +12.8]
    dt_z0 = z_rear_body + 0.4
    dt_z1 = z_front - 0.4
    for dy in dovetail_ys:
        for side in (-1, +1):
            bezel = bezel.cut(
                make_dovetail_half_slot_x(
                    side=side,
                    outer_x=ox,
                    y_center=dy,
                    z0=dt_z0,
                    z1=dt_z1,
                    depth=mp.dovetail_depth,
                    neck_w=mp.dovetail_base_w,
                    back_w=mp.dovetail_tip_w,
                )
            )

    # 7. Separate printable Frosted Screen Retaining Frame (`layer4_screen_retainer`)
    # Sits behind the frosted screen inside the screen pocket, locking frosted face at exact z_screen_in
    ret_z1 = z_screen_in - EPS_CONTACT
    ret_z0 = ret_z1 - 1.40
    ret_ox = scr_px - 0.30
    ret_oy = scr_py - 0.30
    ret_ix = min(ret_ox - 2.0 * 1.10, ap_x + 0.40)
    ret_iy = min(ret_oy - 2.0 * 1.10, ap_y + 0.40)
    retainer = extrude_rect_tube(
        ret_ox, ret_oy, ret_ix, ret_iy, ret_z0, ret_z1, outer_r=0.3, inner_r=0.3
    )
    # Corner clearance around M2 heat-set inserts just in case
    for bx, by in bolt_coords:
        retainer = retainer.cut(
            extrude_cylinder(bx, by, ret_z0 - 0.2, ret_z1 + 0.2, mp.insert_hole_dia + 0.6)
        )

    meta = {
        "z_min": z_rear_body - (mp.rabbet_depth - 0.20),
        "z_rear_body": z_rear_body,
        "z_screen_in": z_screen_in,
        "z_screen_out": z_screen_out,
        "z_front": z_front,
        "dovetail_ys": dovetail_ys,
        "dovetail_z0": dt_z0,
        "dovetail_z1": dt_z1,
    }
    return bezel, retainer, meta


def build_ganging_dovetail_keys(
    l1_meta: Dict[str, Any], l4_meta: Dict[str, Any], mp: MechanicalParams
) -> Tuple[cq.Workplane, cq.Workplane]:
    """Build slide-in bowtie double-dovetail locking keys for rear (Layer 1) and front (Layer 4)."""
    rear_key = make_bowtie_dovetail_key(
        z0=l1_meta["dovetail_z0"] + 0.15,
        z1=l1_meta["dovetail_z1"] - 0.15,
        depth=mp.dovetail_depth,
        neck_w=mp.dovetail_base_w,
        back_w=mp.dovetail_tip_w,
        clearance=mp.clearance_dovetail,
    )
    front_key = make_bowtie_dovetail_key(
        z0=l4_meta["dovetail_z0"] + 0.15,
        z1=l4_meta["dovetail_z1"] - 0.15,
        depth=mp.dovetail_depth,
        neck_w=mp.dovetail_base_w,
        back_w=mp.dovetail_tip_w,
        clearance=mp.clearance_dovetail,
    )
    return rear_key, front_key


def build_master_baseboard_cradle(
    pcb: PCBSpec,
    mp: MechanicalParams,
    env: Dict[str, Any],
    z_l1_rear: float,
    z_l4_front: float,
    num_digits: int = 4,
) -> Tuple[cq.Workplane, Dict[str, Any]]:
    """
    Optional 4-Digit Desktop Stand & ESP32 Master Baseboard Rear Mount Cradle.
    Prints flat on its bottom desktop foot (Y=-oy/2-wall), minimal/zero supports.
    Holds `num_digits` ganged modules cleanly side-by-side + houses the ESP32 master PCB behind them.
    """
    ox, oy = env["outer_x"], env["outer_y"]
    bank_w = num_digits * ox
    cradle_clear = 0.30
    wall = 2.40

    # Coordinates relative to the 4-digit bank center X=0, Y=0
    tray_inner_x = bank_w + 2.0 * cradle_clear
    tray_outer_x = tray_inner_x + 2.0 * wall
    base_y_top = -oy / 2.0 - cradle_clear
    base_y_bot = base_y_top - 3.60

    # Rear enclosure behind z_l1_rear to house the ESP32 master baseboard
    esp_cav_depth = pcb.master_pcb_thickness + pcb.master_component_max_height + 4.0
    z_esp_rear_in = z_l1_rear - 2.0 - esp_cav_depth
    z_esp_rear_out = z_esp_rear_in - wall
    z_tray_front = z_l4_front - 4.0

    # 1. Flat desktop base plinth spanning full width & Z depth
    cradle = extrude_rounded_box(
        tray_outer_x,
        base_y_top - base_y_bot,
        z_esp_rear_out,
        z_tray_front,
        radius=1.5,
        center=(0.0, (base_y_top + base_y_bot) / 2.0),
    )

    # 2. Left & right side retaining cheeks along bottom 10mm of the 4-digit bank
    cheek_h = 10.0
    cheek_yc = base_y_top + cheek_h / 2.0
    for side in (-1, +1):
        cx = side * (tray_inner_x / 2.0 + wall / 2.0)
        cradle = cradle.union(
            extrude_rounded_box(
                wall, cheek_h, z_esp_rear_out, z_tray_front, radius=0.6, center=(cx, cheek_yc)
            )
        )

    # 3. Rear ESP32 Master Baseboard bay wall & perimeter frame behind the modules
    bay_h = max(oy * 0.88, pcb.master_pcb_height + 6.0)
    bay_yc = base_y_top + bay_h / 2.0
    # Solid rear plate
    cradle = cradle.union(
        extrude_rounded_box(
            tray_outer_x,
            bay_h,
            z_esp_rear_out,
            z_esp_rear_in,
            radius=1.2,
            center=(0.0, bay_yc),
        )
    )
    # Left/right/top walls of ESP32 rear bay extending forward to z_l1_rear - 0.5
    bay_box = extrude_rounded_box(
        tray_outer_x, bay_h, z_esp_rear_in - 0.1, z_l1_rear - 0.5, radius=1.2, center=(0.0, bay_yc)
    )
    bay_cav = extrude_rounded_box(
        tray_inner_x,
        bay_h - wall,
        z_esp_rear_in - 0.2,
        z_l1_rear,
        radius=0.5,
        center=(0.0, bay_yc - wall / 2.0 + 0.1),
    )
    cradle = cradle.union(bay_box.cut(bay_cav))

    # 4. USB-C cable cutout on left cheek of ESP32 bay (matching Master Baseboard J1 USB-C)
    cradle = cradle.cut(
        extrude_rounded_box(
            wall + 2.0,
            10.5,
            z_esp_rear_in + 1.5,
            z_esp_rear_in + 13.5,
            radius=1.0,
            center=(-(tray_inner_x / 2.0 + wall / 2.0), bay_yc),
        )
    )

    # 5. Four internal M2.5 standoffs for ESP32 Master Baseboard PCB
    mw = pcb.master_pcb_width
    mh = pcb.master_pcb_height
    standoff_len = 3.0
    for sx in (-mw / 2.0 + 3.0, +mw / 2.0 - 3.0):
        for sy in (bay_yc - mh / 2.0 + 3.0, bay_yc + mh / 2.0 - 3.0):
            st = extrude_cylinder(sx, sy, z_esp_rear_in - 0.1, z_esp_rear_in + standoff_len, 5.0)
            st = st.cut(extrude_cylinder(sx, sy, z_esp_rear_in - 0.2, z_esp_rear_in + standoff_len + 0.2, 2.3))
            cradle = cradle.union(st)

    meta = {
        "num_digits": num_digits,
        "width_x": tray_outer_x,
        "z_min": z_esp_rear_out,
        "z_max": z_tray_front,
        "esp_cavity_z0": z_esp_rear_in,
        "esp_cavity_z1": z_l1_rear - 0.5,
    }
    return cradle, meta


def build_reference_components(
    pcb: PCBSpec,
    opt: OpticalSpec,
    mp: MechanicalParams,
    env: Dict[str, Any],
    l1_meta: Dict[str, Any],
    l4_meta: Dict[str, Any],
) -> Dict[str, cq.Workplane]:
    """
    Build exact 3D solids for all non-printed assembly parts (PCB, 12 LEDs, rear IC,
    cascade headers, film mask, lenses, frosted screen, M2 screws & heat-set inserts)
    for rigorous pairwise 3D solid collision detection and photorealistic renders.
    """
    refs: Dict[str, cq.Workplane] = {}
    bolt_coords = env["bolt_coords"]

    # 1. LED Driver PCB (25 x 38 x 1.6mm) with 4 mounting holes
    pcb_solid = extrude_rounded_box(pcb.width, pcb.height, -pcb.thickness, 0.0, radius=0.4)
    for mh in pcb.mounting_holes:
        pcb_solid = pcb_solid.cut(
            extrude_cylinder(mh.x, mh.y, -pcb.thickness - 0.2, 0.2, mh.diameter)
        )
    refs["ref_pcb"] = pcb_solid

    # 2. 12x Warm-White LEDs on PCB top face (Z = [EPS, led.height])
    leds_solid = None
    for led in pcb.leds:
        s = extrude_rounded_box(
            led.width,
            led.length,
            EPS_CONTACT,
            led.height,
            radius=0.1,
            center=(led.x, led.y),
        )
        leds_solid = s if leds_solid is None else leds_solid.union(s)
    refs["ref_leds"] = leds_solid

    # 3. Rear Driver IC & Passives keepout envelope (centered on PCB bottom face)
    ic_w = min(14.0, pcb.width - 9.0)
    ic_h = min(20.0, pcb.height - 14.0)
    refs["ref_rear_ic"] = extrude_rounded_box(
        ic_w,
        ic_h,
        -pcb.thickness - pcb.rear_component_max_height,
        -pcb.thickness - EPS_CONTACT,
        radius=0.2,
    )

    # 4. Cascade Headers (left/right or top/bottom 2.54mm 6-pin headers)
    hdrs_solid = None
    for hdr in pcb.headers:
        s = extrude_rounded_box(
            hdr.width_x,
            hdr.height_y,
            hdr.z_min,
            hdr.z_max - EPS_CONTACT,
            radius=0.05,
            center=(hdr.x, hdr.y),
        )
        hdrs_solid = s if hdrs_solid is None else hdrs_solid.union(s)
    if hdrs_solid is not None:
        refs["ref_cascade_headers"] = hdrs_solid

    # 5. Phototypesetting Film Mask Sheet
    refs["ref_film_mask"] = extrude_rounded_box(
        opt.film_width,
        opt.film_height,
        opt.z_film,
        opt.z_film + opt.film_thickness,
        radius=0.1,
    )

    # 6. Optical Lenses / Wedge Elements
    for lens in opt.lenses:
        if lens.kind == "main_objective":
            refs[f"ref_lens_{lens.name}"] = make_spherical_lens_solid(
                diameter=lens.diameter,
                center_thickness=lens.center_thickness,
                edge_thickness=lens.edge_thickness,
                z_center=lens.z_center,
                r1=lens.r1,
                r2=lens.r2,
            )
        elif lens.kind == "array_lenslet":
            arr_solid = None
            for lx, ly in lens.positions:
                ls = make_spherical_lens_solid(
                    diameter=lens.diameter,
                    center_thickness=lens.center_thickness,
                    edge_thickness=lens.edge_thickness,
                    z_center=lens.z_center,
                    x=lx,
                    y=ly,
                    r1=lens.r1,
                    r2=lens.r2,
                )
                arr_solid = ls if arr_solid is None else arr_solid.union(ls)
            if arr_solid is not None:
                refs[f"ref_lens_{lens.name}"] = arr_solid
        elif lens.kind == "wedge_plate":
            refs[f"ref_lens_{lens.name}"] = extrude_rounded_box(
                lens.width_x or opt.film_width,
                lens.height_y or opt.film_height,
                lens.z_rear_vertex,
                lens.z_front_vertex,
                radius=0.2,
            )

    # 7. Frosted Acrylic / Sandblasted Glass Screen
    refs["ref_frosted_screen"] = extrude_rounded_box(
        opt.screen_plate_x,
        opt.screen_plate_y,
        opt.z_screen_inner,
        opt.z_screen_inner + opt.screen_thickness,
        radius=0.2,
    )

    # 8. M2 Brass Heat-Set Inserts (in Layer 4 corner bosses) & M2 SHCS Fasteners
    inserts_solid = None
    screws_solid = None
    z_l1_rear = l1_meta["z_min"]
    z_l4_rear = l4_meta["z_rear_body"]

    for bx, by in bolt_coords:
        # Insert fits inside Ø3.20mm hole with 0.05mm nominal clearance (OD 3.10mm, ID 2.08mm)
        ins = extrude_cylinder(
            bx, by, z_l4_rear + 0.05, z_l4_rear + mp.insert_depth - 0.15, mp.insert_hole_dia - 0.10
        ).cut(
            extrude_cylinder(bx, by, z_l4_rear - 0.1, z_l4_rear + mp.insert_depth, mp.screw_dia + 0.08)
        )
        inserts_solid = ins if inserts_solid is None else inserts_solid.union(ins)

        # M2 SHCS: head Ø3.80mm x 2.0mm in Layer 1 counterbore + Ø1.96mm shank into insert bore
        head = extrude_cylinder(
            bx, by, z_l1_rear + 0.15, z_l1_rear + 2.15, 3.80
        )
        shank = extrude_cylinder(
            bx, by, z_l1_rear + 2.10, z_l4_rear + mp.insert_depth - 0.40, 1.96
        )
        sc = head.union(shank)
        screws_solid = sc if screws_solid is None else screws_solid.union(sc)

    refs["ref_m2_inserts"] = inserts_solid
    refs["ref_m2_screws"] = screws_solid

    return refs


def build_all(export_step: bool = True) -> Dict[str, Any]:
    """Generate and export all printable STLs/STEPs and assembly manifest."""
    stl_dir = MECHANICAL_DIR / "stl"
    step_dir = MECHANICAL_DIR / "step"
    ref_stl_dir = MECHANICAL_DIR / "stl" / "reference"
    stl_dir.mkdir(parents=True, exist_ok=True)
    step_dir.mkdir(parents=True, exist_ok=True)
    ref_stl_dir.mkdir(parents=True, exist_ok=True)

    pcb = load_pcb_spec()
    xiao_spec = load_xiao_interface_spec()
    mono_spec = load_monolithic_resin_spec()
    opt_a = load_optical_spec("approach_a", pcb)
    opt_b = load_optical_spec("approach_b", pcb)
    mp = MechanicalParams()
    env = compute_housing_envelope(pcb, mp)

    print(f"[build_housing] PCB synced={pcb.synced} ({pcb.width}x{pcb.height}x{pcb.thickness}mm, pitch={pcb.pitch_x}x{pcb.pitch_y}mm)")
    print(f"[build_housing] Variant 3 XIAO spec synced=True (cavity_floor={xiao_spec['rear_carrier_layer1_xiao_envelope']['z_cavity_floor_mm']}mm, z_rear={xiao_spec['rear_carrier_layer1_xiao_envelope']['z_rear_exterior_mm']}mm)")
    print(f"[build_housing] Monolithic Clear-Resin Lenslet synced=True (R2={mono_spec['monolithic_plate_prescription']['R2_mm']}mm, sag={mono_spec['monolithic_plate_prescription']['dome_sag_mm']}mm)")
    print(f"[build_housing] Optics A synced={opt_a.synced} (z_film={opt_a.z_film}, z_screen={opt_a.z_screen_inner})")
    print(f"[build_housing] Optics B synced={opt_b.synced} (z_film={opt_b.z_film}, z_screen={opt_b.z_screen_inner})")
    print(f"[build_housing] Outer module envelope: {env['outer_x']:.2f} x {env['outer_y']:.2f} mm")

    manifest: Dict[str, Any] = {
        "synced": {
            "pcb": pcb.synced,
            "pcb_xiao": True,
            "monolithic_resin_optics": True,
            "approach_a": opt_a.synced,
            "approach_b": opt_b.synced,
        },
        "envelope": env,
        "mechanical_params": asdict(mp),
        "printable_parts": {},
        "assemblies": {},
    }

    # Shared Layer 1 (Variant 1: Cascadable Rear PCB Carrier)
    l1_solid, l1_meta = build_layer1_pcb_carrier(pcb, mp, env)
    p_stl, p_step = export_part(l1_solid, "layer1_pcb_carrier", stl_dir, step_dir, export_step=export_step)
    manifest["printable_parts"]["layer1_pcb_carrier"] = {
        "stl": str(p_stl),
        "step": str(p_step) if p_step else None,
        "print_orientation": "rear_down_z_up",
        "meta": l1_meta,
    }

    # Layer 1 Variant 2 (All-in-One Standalone ESP32-C3 Rear Cap with Bottom USB-C)
    l1_aio_solid, l1_aio_meta = build_layer1_pcb_carrier_aio_esp32(pcb, mp, env)
    p_aio_stl, p_aio_step = export_part(
        l1_aio_solid, "layer1_pcb_carrier_aio_esp32", stl_dir, step_dir, export_step=export_step
    )
    manifest["printable_parts"]["layer1_pcb_carrier_aio_esp32"] = {
        "stl": str(p_aio_stl),
        "step": str(p_aio_step) if p_aio_step else None,
        "print_orientation": "rear_down_z_up",
        "meta": l1_aio_meta,
    }

    # Layer 1 Variant 3 (Slim Seeed XIAO Horizontal Castellated SMD Rear Carrier with Right +X USB-C)
    l1_xiao_solid, l1_xiao_meta = build_layer1_pcb_carrier_xiao(pcb, mp, env, xiao_spec)
    p_xiao_stl, p_xiao_step = export_part(
        l1_xiao_solid, "layer1_pcb_carrier_xiao", stl_dir, step_dir, export_step=export_step
    )
    manifest["printable_parts"]["layer1_pcb_carrier_xiao"] = {
        "stl": str(p_xiao_stl),
        "step": str(p_xiao_step) if p_xiao_step else None,
        "print_orientation": "rear_down_z_up",
        "meta": l1_xiao_meta,
    }

    # Build locked Approach A2 assembly (user confirmed A2 as production optical architecture!)
    for opt in (opt_a,):
        tag = opt.approach
        l2_solid, l2_clamp, l2_meta = build_layer2_honeycomb_baffle(pcb, opt, mp, env)
        l3_parts, l3_meta = build_layer3_optics_cartridge(pcb, opt, mp, env)
        l4_solid, l4_ret, l4_meta = build_layer4_front_bezel(opt, mp, env)

        # Export printable parts for this approach
        part_map: Dict[str, Tuple[cq.Workplane, str, Dict[str, Any]]] = {
            f"layer2_{tag}_honeycomb_baffle": (l2_solid, "rear_down_z_up", l2_meta),
            f"layer2_{tag}_film_clamp": (l2_clamp, "rear_down_z_up", {"z_min": l2_meta["clamp_z0"], "z_max": l2_meta["clamp_z1"]}),
            f"layer4_{tag}_front_bezel": (l4_solid, "front_down_z_flipped", l4_meta),
            f"layer4_{tag}_screen_retainer": (l4_ret, "rear_down_z_up", {"z_min": opt.z_screen_inner - 1.42, "z_max": opt.z_screen_inner - 0.02}),
        }
        for k, v in l3_parts.items():
            part_map[k] = (v, "rear_down_z_up", l3_meta)

        asm_printable = ["layer1_pcb_carrier"]
        for pname, (psolid, orient, pmeta) in part_map.items():
            s_path, stp_path = export_part(psolid, pname, stl_dir, step_dir, export_step=export_step)
            manifest["printable_parts"][pname] = {
                "stl": str(s_path),
                "step": str(stp_path) if stp_path else None,
                "print_orientation": orient,
                "meta": pmeta,
            }
            asm_printable.append(pname)

        # Export reference (non-printed) components for collision verification & rendering
        refs = build_reference_components(pcb, opt, mp, env, l1_meta, l4_meta)
        ref_paths: Dict[str, str] = {}
        for rname, rsolid in refs.items():
            r_stl, _ = export_part(
                rsolid, f"{tag}_{rname}", ref_stl_dir, step_dir, export_step=False
            )
            ref_paths[rname] = str(r_stl)

        total_z = round(l4_meta["z_front"] - l1_meta["z_min"], 3)
        manifest["assemblies"][tag] = {
            "total_dimensions_mm": {
                "width_x": env["outer_x"],
                "height_y": env["outer_y"],
                "length_z": total_z,
                "z_min": round(l1_meta["z_min"], 3),
                "z_max": round(l4_meta["z_front"], 3),
            },
            "printable_parts": asm_printable,
            "reference_parts": ref_paths,
            "layer1_meta": l1_meta,
            "layer2_meta": l2_meta,
            "layer3_meta": l3_meta,
            "layer4_meta": l4_meta,
        }

    # Drop-in Monolithic Clear-Resin SLA 3x4 Micro-Lens Array Plate + Matching Matte-Black Front Baffle
    mono_lens_solid, mono_baffle_solid, mono_meta = build_layer3_monolithic_resin_optics(
        pcb, opt_a, mp, env, mono_spec
    )
    ml_stl, ml_step = export_part(
        mono_lens_solid,
        "layer3_approach_a_monolithic_lenslet_array",
        stl_dir,
        step_dir,
        stl_tolerance=0.005,
        stl_angular_tol=0.05,
        export_step=export_step,
    )
    manifest["printable_parts"]["layer3_approach_a_monolithic_lenslet_array"] = {
        "stl": str(ml_stl),
        "step": str(ml_step) if ml_step else None,
        "print_orientation": "rear_down_z_up",
        "meta": mono_meta,
    }
    mb_stl, mb_step = export_part(
        mono_baffle_solid,
        "layer3_approach_a_front_baffle_monolithic",
        stl_dir,
        step_dir,
        export_step=export_step,
    )
    manifest["printable_parts"]["layer3_approach_a_front_baffle_monolithic"] = {
        "stl": str(mb_stl),
        "step": str(mb_step) if mb_step else None,
        "print_orientation": "rear_down_z_up",
        "meta": {
            "z_min": mono_meta["front_baffle_z0_mm"],
            "z_max": mono_meta["front_baffle_z1_mm"],
            "exit_aperture_dia_mm": mono_meta["front_baffle_exit_aperture_dia_mm"],
            "min_wall_mm": mono_meta["front_baffle_min_wall_mm"],
        },
    }

    # Register Approach A2 Monolithic Clear-Resin assembly (100% drop-in with untouched Layers 1, 2, 3-barrel/cover, 4)
    asm_a = manifest["assemblies"]["approach_a"]
    mono_printable = [
        p for p in asm_a["printable_parts"] if p != "layer3_approach_a_lenslet_plate"
    ] + [
        "layer3_approach_a_front_baffle_monolithic",
        "layer3_approach_a_monolithic_lenslet_array",
    ]
    mono_refs = {
        k: v for k, v in asm_a["reference_parts"].items() if k != "ref_lens_micro_lenslet_array"
    }
    manifest["assemblies"]["approach_a_monolithic_resin"] = {
        "total_dimensions_mm": asm_a["total_dimensions_mm"],
        "printable_parts": mono_printable,
        "opaque_printable_parts": [
            p for p in mono_printable if p != "layer3_approach_a_monolithic_lenslet_array"
        ],
        "reference_parts": mono_refs,
        "monolithic_optics_meta": mono_meta,
    }

    # Ganging bowtie dovetail lock keys (use Approach A l4_meta as canonical front depth)
    l4_a_meta = manifest["assemblies"]["approach_a"]["layer4_meta"]
    rear_key, front_key = build_ganging_dovetail_keys(l1_meta, l4_a_meta, mp)
    for kname, ksolid in (("ganging_dovetail_key_rear", rear_key), ("ganging_dovetail_key_front", front_key)):
        s_path, stp_path = export_part(ksolid, kname, stl_dir, step_dir, export_step=export_step)
        manifest["printable_parts"][kname] = {
            "stl": str(s_path),
            "step": str(stp_path) if stp_path else None,
            "print_orientation": "rear_down_z_up",
            "meta": {},
        }

    # Master Baseboard 4-Digit Desktop Cradle (sized to Approach A bank)
    cradle_solid, cradle_meta = build_master_baseboard_cradle(
        pcb,
        mp,
        env,
        z_l1_rear=l1_meta["z_min"],
        z_l4_front=l4_a_meta["z_front"],
        num_digits=4,
    )
    c_stl, c_step = export_part(cradle_solid, "master_baseboard_cradle_4digit", stl_dir, step_dir, export_step=export_step)
    manifest["printable_parts"]["master_baseboard_cradle_4digit"] = {
        "stl": str(c_stl),
        "step": str(c_step) if c_step else None,
        "print_orientation": "bottom_down_y_up",
        "meta": cradle_meta,
    }

    manifest_path = MECHANICAL_DIR / "assembly_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[build_housing] Exported {len(manifest['printable_parts'])} printable parts -> {stl_dir}")
    print(f"[build_housing] Manifest written -> {manifest_path}")
    return manifest


if __name__ == "__main__":
    build_all(export_step=True)
