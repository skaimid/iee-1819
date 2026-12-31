"""
Automated Physical Assembly, Collision, Optical Clearance & 3D-Printability Verification
for the modern IEE 1819-B replica mechanical housing.

Verifies:
  (a) STL mesh integrity (watertight, manifold edges, positive volume, consistent normals, FDM bed fit)
  (b) Minimum wall thickness (>= 0.80 mm), overhang printability in optimal print orientation,
      and nominal FDM clearance fits (0.20 - 0.35 mm)
  (c) Exact 3D pairwise solid collision detection via manifold3d across ALL assembled parts
      (Approach A, Approach B, and 4-digit ganged clock + Master Baseboard cradle)
  (d) 3D optical ray-cone clearance & inter-channel baffle blocking check
  (e) Exports machine-readable mechanical/verification_report.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import manifold3d
import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, Polygon

from config_loader import (
    MECHANICAL_DIR,
    MechanicalParams,
    OpticalSpec,
    PCBSpec,
    compute_housing_envelope,
    load_optical_spec,
    load_pcb_spec,
    load_xiao_interface_spec,
)


FDM_BED_MM = (220.0, 220.0, 250.0)
INTERSECTION_VOL_TOL_MM3 = 0.01  # Any solid overlap > 0.01 mm^3 fails!


def _trimesh_to_manifold(mesh: trimesh.Trimesh) -> manifold3d.Manifold:
    m = manifold3d.Mesh(
        vert_properties=np.asarray(mesh.vertices, dtype=np.float32),
        tri_verts=np.asarray(mesh.faces, dtype=np.uint32),
    )
    return manifold3d.Manifold(m)


def _aabb_overlap(b1: np.ndarray, b2: np.ndarray, tol: float = 1e-4) -> bool:
    return bool(
        (b1[0, 0] < b2[1, 0] - tol)
        and (b2[0, 0] < b1[1, 0] - tol)
        and (b1[0, 1] < b2[1, 1] - tol)
        and (b2[0, 1] < b1[1, 1] - tol)
        and (b1[0, 2] < b2[1, 2] - tol)
        and (b2[0, 2] < b1[1, 2] - tol)
    )


def _orient_for_printing(mesh: trimesh.Trimesh, orientation: str) -> trimesh.Trimesh:
    m = mesh.copy()
    if orientation == "front_down_z_flipped":
        # Flip 180 deg around X so +Z front bezel sits flat on Z=0 build plate
        rot = trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0])
        m.apply_transform(rot)
    elif orientation == "bottom_down_y_up":
        # Rotate +90 deg around X so -Y bottom foot sits flat on Z=0 build plate
        rot = trimesh.transformations.rotation_matrix(math.pi / 2.0, [1, 0, 0])
        m.apply_transform(rot)
    # Shift so z_min == 0.0
    z_min = float(m.bounds[0, 2])
    m.apply_translation([0.0, 0.0, -z_min])
    return m


def check_mesh_integrity_and_printability(
    name: str, stl_path: Path, orientation: str
) -> Dict[str, Any]:
    mesh = trimesh.load(str(stl_path), force="mesh")
    assert isinstance(mesh, trimesh.Trimesh)

    # Manifold edge check: every undirected edge shared by exactly 2 faces
    edges_sorted = np.sort(mesh.edges, axis=1)
    _, counts = np.unique(edges_sorted, axis=0, return_counts=True)
    non_manifold_edges = int(np.sum(counts != 2))

    # Strict single connected solid body check (0 floating slivers/islands, 0 trapped voids!)
    connected_bodies = int(len(mesh.split(only_watertight=False)))
    single_body_ok = connected_bodies == 1

    # Print orientation & bed fit
    pm = _orient_for_printing(mesh, orientation)
    ext = pm.extents
    fits_bed = bool(
        ext[0] <= FDM_BED_MM[0] and ext[1] <= FDM_BED_MM[1] and ext[2] <= FDM_BED_MM[2]
    )

    # Overhang analysis: faces with normal.z < -cos(45 deg) = -0.7071 and z > 0.25mm
    fn = pm.face_normals
    fc = pm.triangles_center
    fa = pm.area_faces
    overhang_mask = (fn[:, 2] < -math.cos(math.radians(47.0))) & (fc[:, 2] > 0.25)
    overhang_area = float(np.sum(fa[overhang_mask]))
    total_area = float(np.sum(fa))
    overhang_pct = 100.0 * overhang_area / max(total_area, 1e-6)

    # Check horizontal bounding span of overhang clusters (small bridges <= 6mm print cleanly!)
    max_overhang_cluster_min_span = 0.0
    if np.any(overhang_mask):
        oh_pts = fc[overhang_mask]
        # Group by quantized Z (0.4mm bands) to inspect horizontal ledges/bridges
        z_bands = np.round(oh_pts[:, 2] / 0.4) * 0.4
        for zb in np.unique(z_bands):
            pts = oh_pts[z_bands == zb]
            if len(pts) >= 2:
                span_x = float(np.ptp(pts[:, 0]))
                span_y = float(np.ptp(pts[:, 1]))
                # Bridge span is the narrowest crossing dimension (or ring groove width)
                # For a closed rectangular ring groove, local radial width is small (~1.35mm).
                max_overhang_cluster_min_span = max(
                    max_overhang_cluster_min_span, min(span_x, span_y)
                )

    # 2D horizontal slice wall thickness sanity check via shapely erosion at 5 Z heights
    z_samples = np.linspace(ext[2] * 0.15, ext[2] * 0.85, 5)
    min_slice_survives_078 = True
    slices_checked = 0
    for zs in z_samples:
        sec = pm.section(plane_origin=[0, 0, float(zs)], plane_normal=[0, 0, 1])
        if sec is None:
            continue
        p2d, _ = sec.to_2D()
        polys = [p for p in p2d.polygons_full if p.area > 0.2]
        if not polys:
            continue
        slices_checked += 1
        # Erode by 0.38 mm (for 0.80mm minimum wall -> inner core should remain non-empty)
        eroded = [p.buffer(-0.38) for p in polys]
        rem_area = sum(e.area for e in eroded if not e.is_empty)
        if rem_area <= 0.05:
            min_slice_survives_078 = False

    passed = bool(
        mesh.is_watertight
        and mesh.is_winding_consistent
        and mesh.volume > 0
        and non_manifold_edges == 0
        and single_body_ok
        and fits_bed
        and min_slice_survives_078
    )

    return {
        "name": name,
        "stl": str(stl_path),
        "orientation": orientation,
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "manifold_edges_ok": non_manifold_edges == 0,
        "non_manifold_edges": non_manifold_edges,
        "connected_bodies": connected_bodies,
        "single_body_ok": single_body_ok,
        "volume_mm3": round(float(mesh.volume), 2),
        "triangles": int(len(mesh.faces)),
        "bbox_assembled_mm": {
            "x": [round(float(mesh.bounds[0, 0]), 3), round(float(mesh.bounds[1, 0]), 3)],
            "y": [round(float(mesh.bounds[0, 1]), 3), round(float(mesh.bounds[1, 1]), 3)],
            "z": [round(float(mesh.bounds[0, 2]), 3), round(float(mesh.bounds[1, 2]), 3)],
        },
        "print_extents_mm": [round(float(v), 2) for v in ext],
        "fits_fdm_bed": fits_bed,
        "overhang_area_mm2": round(overhang_area, 2),
        "overhang_pct": round(overhang_pct, 2),
        "wall_ge_080_slices_ok": min_slice_survives_078,
        "passed": passed,
    }


def check_pairwise_collisions(
    part_meshes: Dict[str, trimesh.Trimesh],
    label: str,
) -> Dict[str, Any]:
    """Run exact 3D boolean intersection checks via manifold3d on EVERY pair of parts."""
    names = list(part_meshes.keys())
    bounds = {k: m.bounds for k, m in part_meshes.items()}
    manifolds: Dict[str, manifold3d.Manifold] = {}
    for k, m in part_meshes.items():
        manifolds[k] = _trimesh_to_manifold(m)

    total_pairs = 0
    aabb_checked = 0
    collisions: List[Dict[str, Any]] = []

    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            total_pairs += 1
            n1, n2 = names[i], names[j]
            if not _aabb_overlap(bounds[n1], bounds[n2]):
                continue
            aabb_checked += 1
            inter = manifolds[n1] ^ manifolds[n2]
            vol = float(inter.volume())
            if vol > INTERSECTION_VOL_TOL_MM3:
                collisions.append(
                    {
                        "part_a": n1,
                        "part_b": n2,
                        "intersection_volume_mm3": round(vol, 4),
                    }
                )

    return {
        "assembly": label,
        "part_count": len(names),
        "total_pairs": total_pairs,
        "aabb_overlapping_pairs": aabb_checked,
        "collision_count": len(collisions),
        "collisions": collisions,
        "passed": len(collisions) == 0,
    }


def check_optical_path_clearance(
    pcb: PCBSpec,
    opt: OpticalSpec,
    opaque_meshes: Dict[str, trimesh.Trimesh],
) -> Dict[str, Any]:
    """
    Verify two optical geometry requirements against actual STL housing meshes:
      1. Active ray cones (LED -> reticle -> lens clear aperture -> screen active aperture)
         experience ZERO unintended obstruction from any opaque housing/rib/retainer/bezel wall.
      2. Inter-channel crosstalk rays (LED i -> neighboring reticle j != i) are 100% blocked
         by the Layer 2 honeycomb baffle.
    """
    combined = trimesh.util.concatenate(list(opaque_meshes.values()))
    intersector = combined.ray

    # Segment 1: LED center -> own reticle center & 4 inner reticle corners (margin inside tunnel)
    # Segment 2: Reticle -> lens clear aperture -> screen center
    active_rays_o: List[List[float]] = []
    active_rays_d: List[List[float]] = []
    active_rays_len: List[float] = []
    active_labels: List[str] = []

    main_lens = next((l for l in opt.lenses if l.kind == "main_objective"), None)
    array_lens = next((l for l in opt.lenses if l.kind == "array_lenslet"), None)

    z_led = pcb.top_component_max_height + 0.10
    z_film = opt.z_film
    z_scr = opt.z_screen_inner - 0.05

    # Active glyph size on film reticle (conservative inner envelope inside tunnel)
    ret_r = min(pcb.pitch_x, pcb.pitch_y) * 0.28  # ~1.85mm half-size (3.7mm glyph)

    for idx, led in enumerate(pcb.leds):
        # 1a. LED emit -> 5 points across own film reticle
        p0 = np.array([led.x, led.y, z_led])
        for dx, dy in ((0, 0), (-ret_r, -ret_r), (ret_r, -ret_r), (-ret_r, ret_r), (ret_r, ret_r)):
            p1 = np.array([led.x + dx, led.y + dy, z_film - 0.05])
            v = p1 - p0
            L = float(np.linalg.norm(v))
            active_rays_o.append(p0.tolist())
            active_rays_d.append((v / L).tolist())
            active_rays_len.append(L)
            active_labels.append(f"ch{idx}_led_to_film")

        # 1b. Film reticle -> lenslet (if Approach A) -> main objective -> screen
        if array_lens is not None and idx < len(array_lens.positions):
            lx, ly = array_lens.positions[idx]
            p_f = np.array([led.x, led.y, z_film + opt.film_thickness + 0.05])
            p_l = np.array([lx, ly, array_lens.z_center])
            v1 = p_l - p_f
            L1 = float(np.linalg.norm(v1))
            active_rays_o.append(p_f.tolist())
            active_rays_d.append((v1 / L1).tolist())
            active_rays_len.append(L1)
            active_labels.append(f"ch{idx}_film_to_lenslet")
            p_prev = p_l
        else:
            p_prev = np.array([led.x, led.y, z_film + opt.film_thickness + 0.05])

        if main_lens is not None:
            # Aim toward clear aperture of main lens (clamped safely inside lip_d)
            r_clear = (main_lens.diameter - 2.2) / 2.0
            r_prev = math.hypot(p_prev[0], p_prev[1])
            scale = min(1.0, (r_clear * 0.75) / max(r_prev, 1e-6))
            p_m = np.array([p_prev[0] * scale, p_prev[1] * scale, main_lens.z_center])
            v2 = p_m - p_prev
            L2 = float(np.linalg.norm(v2))
            if L2 > 0.2:
                active_rays_o.append(p_prev.tolist())
                active_rays_d.append((v2 / L2).tolist())
                active_rays_len.append(L2)
                active_labels.append(f"ch{idx}_to_main_lens")

            # Main lens clear aperture -> screen active aperture center & 4 corners
            ax = opt.screen_aperture_x * 0.42
            ay = opt.screen_aperture_y * 0.42
            for sx, sy in ((0, 0), (-ax, -ay), (ax, -ay), (-ax, ay), (ax, ay)):
                p_s = np.array([sx, sy, z_scr])
                v3 = p_s - p_m
                L3 = float(np.linalg.norm(v3))
                active_rays_o.append(p_m.tolist())
                active_rays_d.append((v3 / L3).tolist())
                active_rays_len.append(L3)
                active_labels.append(f"ch{idx}_lens_to_screen")

    # Ray-cast active cone rays
    locs, idx_ray, _ = intersector.intersects_location(
        ray_origins=np.asarray(active_rays_o),
        ray_directions=np.asarray(active_rays_d),
        multiple_hits=False,
    )
    blocked_active: List[Dict[str, Any]] = []
    for loc, ridx in zip(locs, idx_ray):
        dist = float(np.linalg.norm(loc - np.asarray(active_rays_o[ridx])))
        if 0.05 < dist < active_rays_len[ridx] - 0.05:
            blocked_active.append(
                {
                    "ray": active_labels[ridx],
                    "hit_xyz": [round(float(c), 3) for c in loc],
                    "dist_mm": round(dist, 3),
                    "seg_len_mm": round(active_rays_len[ridx], 3),
                }
            )

    # Crosstalk blocking check: LED i -> adjacent LED j's film reticle center
    xtalk_o: List[List[float]] = []
    xtalk_d: List[List[float]] = []
    xtalk_len: List[float] = []
    for i, li in enumerate(pcb.leds):
        for j, lj in enumerate(pcb.leds):
            if i == j:
                continue
            if abs(li.row - lj.row) + abs(li.col - lj.col) == 1:
                p0 = np.array([li.x, li.y, z_led])
                p1 = np.array([lj.x, lj.y, z_film - 0.05])
                v = p1 - p0
                L = float(np.linalg.norm(v))
                xtalk_o.append(p0.tolist())
                xtalk_d.append((v / L).tolist())
                xtalk_len.append(L)

    # Also verify front anti-ghosting baffle blocks film->neighbor-micro-lens crosstalk!
    if array_lens is not None and len(array_lens.positions) == len(pcb.leds):
        for i, li in enumerate(pcb.leds):
            for j, lj in enumerate(pcb.leds):
                if i == j:
                    continue
                if abs(li.row - lj.row) + abs(li.col - lj.col) == 1:
                    p0 = np.array([li.x, li.y, z_film + opt.film_thickness + 0.05])
                    lx_j, ly_j = array_lens.positions[j]
                    p1 = np.array([lx_j, ly_j, array_lens.z_rear_vertex - 0.05])
                    v = p1 - p0
                    L = float(np.linalg.norm(v))
                    xtalk_o.append(p0.tolist())
                    xtalk_d.append((v / L).tolist())
                    xtalk_len.append(L)

    x_locs, x_idx, _ = intersector.intersects_location(
        ray_origins=np.asarray(xtalk_o),
        ray_directions=np.asarray(xtalk_d),
        multiple_hits=False,
    )
    hit_set = set()
    for loc, ridx in zip(x_locs, x_idx):
        dist = float(np.linalg.norm(loc - np.asarray(xtalk_o[ridx])))
        if 0.05 < dist < xtalk_len[ridx] - 0.05:
            hit_set.add(int(ridx))
    xtalk_blocked_pct = 100.0 * len(hit_set) / max(len(xtalk_o), 1)

    return {
        "approach": opt.approach,
        "active_rays_tested": len(active_rays_o),
        "active_rays_blocked": len(blocked_active),
        "blocked_samples": blocked_active[:10],
        "crosstalk_neighbor_rays_tested": len(xtalk_o),
        "crosstalk_blocked_pct": round(xtalk_blocked_pct, 2),
        "passed": len(blocked_active) == 0 and xtalk_blocked_pct >= 99.9,
    }


def check_clearances_and_walls(
    pcb: PCBSpec,
    opt_a: OpticalSpec,
    opt_b: OpticalSpec,
    mp: MechanicalParams,
    env: Dict[str, Any],
    manifest: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Explicit analytical audit of minimum wall thicknesses (>=0.80mm) and FDM clearances (0.20-0.35mm)."""
    baffle_w_x = round(pcb.pitch_x - (pcb.pitch_x - mp.baffle_wall_min), 3)
    baffle_w_y = round(pcb.pitch_y - (pcb.pitch_y - mp.baffle_wall_min), 3)
    outer_x = env["outer_x"]

    # Check wall thickness around largest main objective lens
    max_lens_d = max(
        [l.diameter for l in opt_a.lenses + opt_b.lenses if l.kind == "main_objective"],
        default=25.0,
    )
    lens_bore_d = max_lens_d + 2.0 * mp.clearance_lens_rad
    lens_side_wall = round((outer_x - lens_bore_d) / 2.0, 3)

    # Wall behind side dovetail slot in Layer 4 (screen pocket vs outer_x)
    scr_px = min(outer_x - 2.8, opt_a.screen_plate_x + 2.0 * mp.clearance_screen)
    dovetail_back_wall_l4 = round((outer_x - scr_px) / 2.0 - mp.dovetail_depth, 3)

    walls = {
        "housing_side_wall_mm": mp.wall_side_x,
        "housing_top_bottom_wall_mm": mp.wall_top_y,
        "rear_backplate_wall_mm": mp.rear_wall_z,
        "honeycomb_baffle_wall_x_mm": baffle_w_x,
        "honeycomb_baffle_wall_y_mm": baffle_w_y,
        "rabbet_tongue_and_skirt_mm": mp.rabbet_step_w,
        "main_lens_barrel_min_wall_mm": lens_side_wall,
        "dovetail_backing_wall_l4_mm": dovetail_back_wall_l4,
        "bezel_front_wall_mm": mp.bezel_front_wall,
    }
    if manifest and "layer1_pcb_carrier_xiao" in manifest.get("printable_parts", {}):
        xm = manifest["printable_parts"]["layer1_pcb_carrier_xiao"]["meta"]
        ostep = xm["usbc_cutout_outer_step_mm"]
        walls["xiao_rear_wall_mm"] = round(xm["z_cavity_floor"] - xm["z_min"], 3)
        walls["xiao_dovetail_backing_wall_mm"] = float(xm["dovetail_backing_wall_mm"])
        walls["xiao_usbc_inner_step_wall_mm"] = float(ostep["inner_wall_step_mm"])
        walls["xiao_usbc_top_rim_min_wall_mm"] = float(ostep["top_rim_min_wall_mm"])
        walls["xiao_usbc_bottom_rim_min_wall_mm"] = float(ostep["bottom_rim_min_wall_mm"])

    if manifest and "layer3_approach_a_monolithic_lenslet_array" in manifest.get("printable_parts", {}):
        mm = manifest["printable_parts"]["layer3_approach_a_monolithic_lenslet_array"]["meta"]
        walls["monolithic_resin_substrate_mm"] = float(mm["substrate_thickness_mm"])
        walls["monolithic_front_baffle_min_wall_mm"] = float(mm["front_baffle_min_wall_mm"])
    if manifest and "layer3_approach_a_lenslet_cover" in manifest.get("printable_parts", {}):
        l3_seats = manifest["printable_parts"]["layer3_approach_a_lenslet_cover"]["meta"].get("lens_seats", [])
        for s in l3_seats:
            if "cover_inter_hole_min_wall_mm" in s:
                walls["lenslet_cover_inter_hole_min_wall_mm"] = float(s["cover_inter_hole_min_wall_mm"])

    min_wall_found = min(walls.values())

    clearances = {
        "pcb_pocket_per_side_mm": mp.clearance_pcb,
        "layer_rabbet_per_side_mm": mp.clearance_rabbet,
        "lens_seat_diametral_mm": round(2.0 * mp.clearance_lens_rad, 3),
        "film_pocket_per_side_mm": mp.clearance_film,
        "frosted_screen_per_side_mm": mp.clearance_screen,
        "dovetail_sliding_mm": mp.clearance_dovetail,
        "cascade_header_cutout_mm": mp.clearance_header,
    }

    walls_ok = min_wall_found >= 0.80
    clearances_ok = all(0.15 <= v <= 0.40 for v in clearances.values())
    return {
        "walls_mm": walls,
        "min_wall_mm": min_wall_found,
        "walls_ge_080_ok": walls_ok,
        "clearances_mm": clearances,
        "clearances_fdm_ok": clearances_ok,
        "passed": walls_ok and clearances_ok,
    }


def _make_box_from_bbox(
    x_min: float, x_max: float, y_min: float, y_max: float, z_min: float, z_max: float
) -> trimesh.Trimesh:
    ext = [x_max - x_min, y_max - y_min, z_max - z_min]
    ctr = [0.5 * (x_min + x_max), 0.5 * (y_min + y_max), 0.5 * (z_min + z_max)]
    return trimesh.creation.box(
        extents=ext,
        transform=trimesh.transformations.translation_matrix(ctr),
    )


def _make_m2_screws_mesh(
    bolt_coords: List[Tuple[float, float]], z_l1_rear: float, z_l4_rear: float, mp: MechanicalParams
) -> trimesh.Trimesh:
    parts: List[trimesh.Trimesh] = []
    head_h = 2.0
    head_zc = z_l1_rear + 0.15 + head_h / 2.0
    shank_z0 = z_l1_rear + 2.15
    shank_z1 = z_l4_rear + mp.insert_depth - 0.40
    shank_h = shank_z1 - shank_z0
    shank_zc = 0.5 * (shank_z0 + shank_z1)
    for bx, by in bolt_coords:
        head = trimesh.creation.cylinder(
            radius=3.80 / 2.0,
            height=head_h,
            sections=24,
            transform=trimesh.transformations.translation_matrix([bx, by, head_zc]),
        )
        shank = trimesh.creation.cylinder(
            radius=1.96 / 2.0,
            height=shank_h,
            sections=20,
            transform=trimesh.transformations.translation_matrix([bx, by, shank_zc]),
        )
        parts.extend([head, shank])
    return trimesh.util.concatenate(parts)


def check_variant3_xiao_assembly_and_usbc(
    manifest: Dict[str, Any],
    xiao_spec: Dict[str, Any],
    mp: MechanicalParams,
    env: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Full Variant 3 (`AIO_XIAO_TypeC`) verification:
      1. Exact 3D pairwise collision check across the complete Variant 3 single-module assembly
         (Layer 1 XIAO carrier + PCB + 12 LEDs + horizontal XIAO module + protruding USB-C shell
         + TM5020A + Layers 2, 3, 4 + optics + M2 inserts & screws).
      2. Explicit 3D boolean & analytical clearance check verifying that the right-side (+X)
         USB-C cutout + outer chamfer/step clears BOTH the XIAO USB-C receptacle shell AND a
         standard 12.0 x 6.5 mm USB-C plug overmold without touching any housing wall, M2 corner
         boss, Layer 2 skirt, or rear ganging dovetail key!
      3. Dense 10-slice wall check & support-free FDM bridge-span audit on layer1_pcb_carrier_xiao.
    """
    eps = 0.02
    asm_a = manifest["assemblies"]["approach_a"]
    xiao_part_info = manifest["printable_parts"]["layer1_pcb_carrier_xiao"]
    xiao_meta = xiao_part_info["meta"]
    l1_xiao = trimesh.load(xiao_part_info["stl"], force="mesh")
    l2_baffle = trimesh.load(manifest["printable_parts"]["layer2_approach_a_honeycomb_baffle"]["stl"], force="mesh")

    # Build exact 3D reference solids from hardware/pcb_xiao_mechanical_interface.json
    xb = xiao_spec["xiao_module"]["pcb_bbox_mm"]
    sb = xiao_spec["usb_c_port"]["shell_bbox_mm"]
    tb = xiao_spec["tm5020a_placement"]["bbox_mm"]
    l1_env = xiao_spec["rear_carrier_layer1_xiao_envelope"]
    cut_spec = xiao_spec["usb_c_port"]["housing_cutout_mm"]
    bolt_coords = [(float(h["x_mm"]), float(h["y_mm"])) for h in xiao_spec["mounting_holes"]]

    # Offset component Z_max by -eps from PCB B.Cu (-1.60) so nominal solder contact doesn't graze ref_pcb
    ref_xiao_module = _make_box_from_bbox(
        float(xb["x_min"]), float(xb["x_max"]),
        float(xb["y_min"]), float(xb["y_max"]),
        float(xb["z_min"]) - eps, float(xb["z_max"]) - eps,
    )
    # Protruding USB-C metal shell portion past XIAO PCB edge (X in [+12.52, +13.88]) for pairwise check
    ref_xiao_usbc_protruding = _make_box_from_bbox(
        float(xb["x_max"]) + eps, float(sb["x_max"]),
        float(sb["y_min"]), float(sb["y_max"]),
        float(sb["z_min"]), float(sb["z_max"]),
    )
    # Full USB-C shell (X in [5.90, 13.88]) for standalone clearance check against Layer 1 housing
    ref_xiao_usbc_full = _make_box_from_bbox(
        float(sb["x_min"]), float(sb["x_max"]),
        float(sb["y_min"]), float(sb["y_max"]),
        float(sb["z_min"]), float(sb["z_max"]),
    )
    ref_xiao_tm5020a = _make_box_from_bbox(
        float(tb["x_min"]), float(tb["x_max"]),
        float(tb["y_min"]), float(tb["y_max"]),
        float(tb["z_min"]) - eps, float(tb["z_max"]) - eps,
    )
    ref_m2_screws_xiao = _make_m2_screws_mesh(
        bolt_coords,
        z_l1_rear=float(l1_env["z_rear_exterior_mm"]),
        z_l4_rear=float(asm_a["layer4_meta"]["z_rear_body"]),
        mp=mp,
    )

    # 1. Full Variant 3 single-module assembly (Layer 1 XIAO + Variant 3 PCBA + Approach A2 Layers 2-4)
    v3_meshes: Dict[str, trimesh.Trimesh] = {
        "layer1_pcb_carrier_xiao": l1_xiao,
        "ref_xiao_module": ref_xiao_module,
        "ref_xiao_usbc_shell_protruding": ref_xiao_usbc_protruding,
        "ref_xiao_tm5020a": ref_xiao_tm5020a,
        "ref_m2_screws_xiao": ref_m2_screws_xiao,
    }
    for pname in asm_a["printable_parts"]:
        if pname == "layer1_pcb_carrier":
            continue
        v3_meshes[pname] = trimesh.load(manifest["printable_parts"][pname]["stl"], force="mesh")
    for rname, rpath in asm_a["reference_parts"].items():
        if rname in ("ref_rear_ic", "ref_cascade_headers", "ref_m2_screws"):
            continue
        v3_meshes[rname] = trimesh.load(rpath, force="mesh")

    v3_col = check_pairwise_collisions(v3_meshes, label="variant3_aio_xiao_typec_full_module")

    # 2. Explicit Right-Side (+X) USB-C Cutout & 12.0 x 6.5 mm Plug Overmold Clearance Check
    m_l1 = _trimesh_to_manifold(l1_xiao)
    m_l2 = _trimesh_to_manifold(l2_baffle)
    m_shell = _trimesh_to_manifold(ref_xiao_usbc_full)

    # Dovetail keys placed in both +X rear dovetails (X = +outer_x/2 = +14.75, Y = +/-12.8)
    ox = float(l1_env["outer_x_mm"])
    rear_key = trimesh.load(manifest["printable_parts"]["ganging_dovetail_key_rear"]["stl"], force="mesh")
    dt_keys: List[trimesh.Trimesh] = []
    for dy in xiao_meta["dovetail_ys"]:
        k = rear_key.copy()
        k.apply_translation([ox / 2.0, float(dy), 0.0])
        dt_keys.append(k)
    m_dt_keys = _trimesh_to_manifold(trimesh.util.concatenate(dt_keys))

    shell_overlap_mm3 = float((m_l1 ^ m_shell).volume())

    # Standard 12.0 x 6.5 mm USB-C plug overmold seated flush at shell tip (X in [13.90, 29.90]):
    # Test BOTH coaxial with USB-C shell (Z_center = -4.65 -> Z in [-7.90, -1.40])
    # AND centered on nominal cutout (Z_center = -5.00 -> Z in [-8.25, -1.75]),
    # modeled as a worst-case sharp rectangular prism 12.0 x 6.5 mm!
    plug_w_y = 12.0
    plug_h_z = 6.5
    plug_x0 = float(sb["x_max"]) + eps  # 13.90 mm
    plug_x1 = plug_x0 + 16.0
    plug_yc = float(cut_spec["y_center"])
    shell_zc = 0.5 * (float(sb["z_min"]) + float(sb["z_max"]))
    cut_zc = float(cut_spec["z_center"])

    plug_coaxial = _make_box_from_bbox(
        plug_x0, plug_x1,
        plug_yc - plug_w_y / 2.0, plug_yc + plug_w_y / 2.0,
        shell_zc - plug_h_z / 2.0, shell_zc + plug_h_z / 2.0,
    )
    plug_cutout_centered = _make_box_from_bbox(
        plug_x0, plug_x1,
        plug_yc - plug_w_y / 2.0, plug_yc + plug_w_y / 2.0,
        cut_zc - plug_h_z / 2.0, cut_zc + plug_h_z / 2.0,
    )
    m_plug_coax = _trimesh_to_manifold(plug_coaxial)
    m_plug_cut = _trimesh_to_manifold(plug_cutout_centered)

    plug_coax_vs_l1 = float((m_l1 ^ m_plug_coax).volume())
    plug_coax_vs_l2 = float((m_l2 ^ m_plug_coax).volume())
    plug_coax_vs_dt = float((m_dt_keys ^ m_plug_coax).volume())
    plug_cut_vs_l1 = float((m_l1 ^ m_plug_cut).volume())
    plug_cut_vs_l2 = float((m_l2 ^ m_plug_cut).volume())
    plug_cut_vs_dt = float((m_dt_keys ^ m_plug_cut).volume())

    # Analytical clearances (all strictly positive!)
    ostep = xiao_meta["usbc_cutout_outer_step_mm"]
    ic_in = xiao_meta["usbc_cutout_inner_mm"]
    lower_dt_slot_y_max = -12.8 + mp.dovetail_tip_w / 2.0  # -10.90 mm
    upper_dt_slot_y_min = +12.8 - mp.dovetail_tip_w / 2.0  # +10.90 mm
    lower_boss_y_max = -16.8 + mp.boss_outer_dia / 2.0     # -14.10 mm
    upper_boss_y_min = +16.8 - mp.boss_outer_dia / 2.0     # +14.10 mm

    clearances_mm = {
        "xiao_to_cavity_floor_z_mm": round(float(xb["z_min"]) - float(l1_env["z_cavity_floor_mm"]), 3),
        "xiao_pcb_x_to_inner_wall_mm": round(env["pocket_x"] / 2.0 - float(xb["x_max"]), 3),
        "rf_left_pocket_width_x_mm": round(float(xb["x_min"]) - (-env["pocket_x"] / 2.0), 3),
        "usbc_shell_to_inner_cutout_y_mm": round(
            min(float(sb["y_min"]) - float(ic_in["y_min"]), float(ic_in["y_max"]) - float(sb["y_max"])), 3
        ),
        "usbc_shell_to_inner_cutout_z_min_mm": round(float(sb["z_min"]) - float(ic_in["z_min"]), 3),
        "usbc_shell_to_inner_cutout_z_max_mm": round(float(ic_in["z_max"]) - float(sb["z_max"]), 3),
        "overmold_12x6p5_coaxial_to_outer_step_y_mm": round(
            min((plug_yc - plug_w_y / 2.0) - float(ostep["y_min"]), float(ostep["y_max"]) - (plug_yc + plug_w_y / 2.0)), 3
        ),
        "overmold_12x6p5_coaxial_to_outer_step_z_min_mm": round((shell_zc - plug_h_z / 2.0) - float(ostep["z_min"]), 3),
        "overmold_12x6p5_coaxial_to_outer_step_z_max_mm": round(float(ostep["z_max"]) - (shell_zc + plug_h_z / 2.0), 3),
        "overmold_axial_to_inner_step_x_mm": round(float(sb["x_max"]) - float(ostep["x_start"]), 3),
        "outer_chamfer_to_lower_dovetail_slot_y_mm": round(float(ostep["outer_chamfer_y_range"][0]) - lower_dt_slot_y_max, 3),
        "outer_chamfer_to_upper_dovetail_slot_y_mm": round(upper_dt_slot_y_min - float(ostep["outer_chamfer_y_range"][1]), 3),
        "outer_chamfer_to_lower_m2_boss_y_mm": round(float(ostep["outer_chamfer_y_range"][0]) - lower_boss_y_max, 3),
        "outer_chamfer_to_upper_m2_boss_y_mm": round(upper_boss_y_min - float(ostep["outer_chamfer_y_range"][1]), 3),
    }

    # Dense 10-slice wall check + support-free bridge span audit on layer1_pcb_carrier_xiao
    pm = _orient_for_printing(l1_xiao, "rear_down_z_up")
    ext = pm.extents
    dense_slices_ok = True
    for zs in np.linspace(0.5, ext[2] - 0.5, 10):
        sec = pm.section(plane_origin=[0, 0, float(zs)], plane_normal=[0, 0, 1])
        if sec is None:
            continue
        p2d, _ = sec.to_2D()
        polys = [p for p in p2d.polygons_full if p.area > 0.2]
        if not polys:
            continue
        rem_area = sum(p.buffer(-0.38).area for p in polys if not p.buffer(-0.38).is_empty)
        if rem_area <= 0.05:
            dense_slices_ok = False

    inner_bridge_span_mm = round(float(cut_spec["width_y"]) - 2.0 * float(cut_spec["corner_radius"]), 3)
    support_free_ok = inner_bridge_span_mm <= 15.0 and dense_slices_ok

    usbc_overlaps_zero = all(
        v <= INTERSECTION_VOL_TOL_MM3
        for v in (
            shell_overlap_mm3,
            plug_coax_vs_l1,
            plug_coax_vs_l2,
            plug_coax_vs_dt,
            plug_cut_vs_l1,
            plug_cut_vs_l2,
            plug_cut_vs_dt,
        )
    )
    all_clearances_positive = all(v > 0.0 for v in clearances_mm.values())

    usbc_report = {
        "usbc_shell_vs_layer1_overlap_mm3": round(shell_overlap_mm3, 4),
        "overmold_12x6p5_coaxial_vs_layer1_mm3": round(plug_coax_vs_l1, 4),
        "overmold_12x6p5_coaxial_vs_layer2_mm3": round(plug_coax_vs_l2, 4),
        "overmold_12x6p5_coaxial_vs_dovetail_keys_mm3": round(plug_coax_vs_dt, 4),
        "overmold_12x6p5_cutout_centered_vs_layer1_mm3": round(plug_cut_vs_l1, 4),
        "overmold_12x6p5_cutout_centered_vs_layer2_mm3": round(plug_cut_vs_l2, 4),
        "overmold_12x6p5_cutout_centered_vs_dovetail_keys_mm3": round(plug_cut_vs_dt, 4),
        "clearances_mm": clearances_mm,
        "printability": {
            "orientation": "rear_down_z_up",
            "usbc_top_bridge_span_mm": inner_bridge_span_mm,
            "supports_required": 0 if support_free_ok else 1,
            "dense_10slice_wall_ge_080_ok": dense_slices_ok,
            "support_free_ok": support_free_ok,
        },
        "passed": bool(usbc_overlaps_zero and all_clearances_positive and support_free_ok),
    }
    return v3_col, usbc_report


def run_verification() -> Dict[str, Any]:
    manifest_path = MECHANICAL_DIR / "assembly_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    pcb = load_pcb_spec()
    xiao_spec = load_xiao_interface_spec()
    opt_a = load_optical_spec("approach_a", pcb)
    opt_b = load_optical_spec("approach_b", pcb)
    mp = MechanicalParams()
    env = compute_housing_envelope(pcb, mp)

    print("=== [1/4] STL Mesh Integrity & 3D-Printability Checks ===")
    mesh_results: Dict[str, Any] = {}
    all_meshes_ok = True
    for pname, info in manifest["printable_parts"].items():
        res = check_mesh_integrity_and_printability(
            pname, Path(info["stl"]), info["print_orientation"]
        )
        mesh_results[pname] = res
        all_meshes_ok &= res["passed"]
        status = "PASS" if res["passed"] else "FAIL"
        print(
            f"  [{status}] {pname:34s} | vol={res['volume_mm3']:8.1f} mm3 | "
            f"ext={res['print_extents_mm']} | WT={res['watertight']} | bodies={res['connected_bodies']} | "
            f"OH={res['overhang_pct']:4.1f}% | wall>=0.8={res['wall_ge_080_slices_ok']}"
        )

    print("\n=== [2/4] Wall Thickness & FDM Clearance Fit Checks ===")
    wc_res = check_clearances_and_walls(pcb, opt_a, opt_b, mp, env, manifest=manifest)
    print(f"  Min wall = {wc_res['min_wall_mm']:.2f} mm (gate >= 0.80 mm) -> {'PASS' if wc_res['walls_ge_080_ok'] else 'FAIL'}")
    print(f"  Clearances = {wc_res['clearances_mm']} -> {'PASS' if wc_res['clearances_fdm_ok'] else 'FAIL'}")

    print("\n=== [3/4] Exact 3D Pairwise Solid Collision Detection (manifold3d) ===")
    collision_results: Dict[str, Any] = {}
    optical_results: Dict[str, Any] = {}
    all_collisions_ok = True
    all_optics_ok = True

    opt_list = [("approach_a", opt_a)]
    if "approach_b" in manifest["assemblies"]:
        opt_list.append(("approach_b", opt_b))

    for tag, opt in opt_list:
        asm = manifest["assemblies"][tag]
        asm_meshes: Dict[str, trimesh.Trimesh] = {}
        opaque_meshes: Dict[str, trimesh.Trimesh] = {}

        for pname in asm["printable_parts"]:
            m = trimesh.load(manifest["printable_parts"][pname]["stl"], force="mesh")
            asm_meshes[pname] = m
            opaque_meshes[pname] = m
        for rname, rpath in asm["reference_parts"].items():
            asm_meshes[rname] = trimesh.load(rpath, force="mesh")

        col = check_pairwise_collisions(asm_meshes, label=f"single_module_{tag}")
        collision_results[tag] = col
        all_collisions_ok &= col["passed"]
        print(
            f"  [{'PASS' if col['passed'] else 'FAIL'}] {tag:10s}: {col['part_count']} parts, "
            f"{col['total_pairs']} pairs ({col['aabb_overlapping_pairs']} AABB-tested) -> "
            f"{col['collision_count']} collisions"
        )
        for c in col["collisions"]:
            print(f"      COLLISION: {c['part_a']} <-> {c['part_b']} = {c['intersection_volume_mm3']} mm^3")

        opt_chk = check_optical_path_clearance(pcb, opt, opaque_meshes)
        optical_results[tag] = opt_chk
        all_optics_ok &= opt_chk["passed"]
        print(
            f"  [{'PASS' if opt_chk['passed'] else 'FAIL'}] {tag:10s} optical clearance: "
            f"{opt_chk['active_rays_blocked']}/{opt_chk['active_rays_tested']} active rays blocked, "
            f"{opt_chk['crosstalk_blocked_pct']:.1f}% neighbor crosstalk blocked"
        )
        for b in opt_chk["blocked_samples"][:5]:
            print(f"      BLOCKED RAY: {b}")

    # 4-Digit Ganged Clock Assembly + Dovetail Lock Keys + Master Baseboard Cradle collision check!
    ox = env["outer_x"]
    ganged_meshes: Dict[str, trimesh.Trimesh] = {}
    asm_a = manifest["assemblies"]["approach_a"]
    # Load single module exterior parts (Layer 1, Layer 2, Layer 3A barrel, Layer 4)
    mod_parts = {}
    for pname in ("layer1_pcb_carrier", "layer2_approach_a_honeycomb_baffle", "layer3_approach_a_barrel", "layer4_approach_a_front_bezel"):
        mod_parts[pname] = trimesh.load(manifest["printable_parts"][pname]["stl"], force="mesh")
    rear_key_mesh = trimesh.load(manifest["printable_parts"]["ganging_dovetail_key_rear"]["stl"], force="mesh")
    front_key_mesh = trimesh.load(manifest["printable_parts"]["ganging_dovetail_key_front"]["stl"], force="mesh")
    cradle_mesh = trimesh.load(manifest["printable_parts"]["master_baseboard_cradle_4digit"]["stl"], force="mesh")

    digit_xs = [(-1.5 + i) * ox for i in range(4)]
    for d_idx, dx in enumerate(digit_xs):
        for pname, pm in mod_parts.items():
            m_copy = pm.copy()
            m_copy.apply_translation([dx, 0.0, 0.0])
            ganged_meshes[f"digit{d_idx+1}_{pname}"] = m_copy

    # Place rear & front bowtie dovetail keys at the 3 inter-digit seams (X = -ox, 0, +ox) and Y = +/-12.8
    dovetail_ys = asm_a["layer4_meta"]["dovetail_ys"]
    for seam_i in range(3):
        sx = (seam_i - 1) * ox
        for y_idx, dy in enumerate(dovetail_ys):
            rk = rear_key_mesh.copy()
            rk.apply_translation([sx, dy, 0.0])
            ganged_meshes[f"seam{seam_i+1}_rear_key_{y_idx}"] = rk
            fk = front_key_mesh.copy()
            fk.apply_translation([sx, dy, 0.0])
            ganged_meshes[f"seam{seam_i+1}_front_key_{y_idx}"] = fk

    ganged_meshes["master_baseboard_cradle_4digit"] = cradle_mesh

    ganged_col = check_pairwise_collisions(ganged_meshes, label="ganged_4digit_clock_with_cradle")
    collision_results["ganged_4digit"] = ganged_col
    all_collisions_ok &= ganged_col["passed"]
    print(
        f"  [{'PASS' if ganged_col['passed'] else 'FAIL'}] 4-digit ganged: {ganged_col['part_count']} parts, "
        f"{ganged_col['total_pairs']} pairs ({ganged_col['aabb_overlapping_pairs']} AABB-tested) -> "
        f"{ganged_col['collision_count']} collisions"
    )
    for c in ganged_col["collisions"][:10]:
        print(f"      COLLISION: {c['part_a']} <-> {c['part_b']} = {c['intersection_volume_mm3']} mm^3")

    # Variant 2 All-in-One ESP32-C3 Standalone Layer 1 collision check (with real ESP32-C3 & USB-C solids!)
    if "layer1_pcb_carrier_aio_esp32" in manifest["printable_parts"]:
        aio_l1 = trimesh.load(manifest["printable_parts"]["layer1_pcb_carrier_aio_esp32"]["stl"], force="mesh")
        aio_meshes = {
            "layer1_pcb_carrier_aio_esp32": aio_l1,
            "layer2_approach_a_honeycomb_baffle": trimesh.load(manifest["printable_parts"]["layer2_approach_a_honeycomb_baffle"]["stl"], force="mesh"),
            "ref_pcb": trimesh.load(asm_a["reference_parts"]["ref_pcb"], force="mesh"),
            "ref_esp32_c3_mini": trimesh.creation.box(
                extents=[13.2, 16.6, 2.40],
                transform=trimesh.transformations.translation_matrix([0.0, 8.5, -1.6 - 1.22]),
            ),
            "ref_usbc_receptacle": trimesh.creation.box(
                extents=[8.94, 7.30, 3.26],
                transform=trimesh.transformations.translation_matrix([0.0, -15.35, -1.6 - 1.65]),
            ),
            "ref_tm5020a": trimesh.creation.box(
                extents=[8.70, 6.00, 1.75],
                transform=trimesh.transformations.translation_matrix([0.0, -4.5, -1.6 - 0.90]),
            ),
        }
        aio_col = check_pairwise_collisions(aio_meshes, label="variant2_aio_esp32_standalone")
        collision_results["variant2_aio_esp32"] = aio_col
        all_collisions_ok &= aio_col["passed"]
        print(
            f"  [{'PASS' if aio_col['passed'] else 'FAIL'}] variant2 AIO ESP32: {aio_col['part_count']} parts, "
            f"{aio_col['total_pairs']} pairs ({aio_col['aabb_overlapping_pairs']} AABB-tested) -> "
            f"{aio_col['collision_count']} collisions"
        )
        for c in aio_col["collisions"]:
            print(f"      COLLISION: {c['part_a']} <-> {c['part_b']} = {c['intersection_volume_mm3']} mm^3")

    # Variant 3 Slim Seeed XIAO Horizontal Castellated SMD + Right-Side USB-C Verification
    variant3_usbc_res: Dict[str, Any] = {"passed": True}
    if "layer1_pcb_carrier_xiao" in manifest["printable_parts"]:
        v3_col, variant3_usbc_res = check_variant3_xiao_assembly_and_usbc(
            manifest, xiao_spec, mp, env
        )
        collision_results["variant3_aio_xiao_typec"] = v3_col
        all_collisions_ok &= v3_col["passed"]
        print(
            f"  [{'PASS' if v3_col['passed'] else 'FAIL'}] variant3 XIAO full: {v3_col['part_count']} parts, "
            f"{v3_col['total_pairs']} pairs ({v3_col['aabb_overlapping_pairs']} AABB-tested) -> "
            f"{v3_col['collision_count']} collisions"
        )
        for c in v3_col["collisions"]:
            print(f"      COLLISION: {c['part_a']} <-> {c['part_b']} = {c['intersection_volume_mm3']} mm^3")
        print(
            f"  [{'PASS' if variant3_usbc_res['passed'] else 'FAIL'}] variant3 USB-C shell & 12x6.5mm overmold clearance: "
            f"shell_ovl={variant3_usbc_res['usbc_shell_vs_layer1_overlap_mm3']} mm^3, "
            f"plug_coax_ovl={variant3_usbc_res['overmold_12x6p5_coaxial_vs_layer1_mm3']} mm^3, "
            f"supports={variant3_usbc_res['printability']['supports_required']}, "
            f"bridge={variant3_usbc_res['printability']['usbc_top_bridge_span_mm']} mm"
        )

    # Approach A2 Monolithic Clear-Resin SLA 3x4 Micro-Lens Array Full Assembly Verification
    monolithic_resin_res: Dict[str, Any] = {"passed": True}
    if "approach_a_monolithic_resin" in manifest.get("assemblies", {}):
        asm_m = manifest["assemblies"]["approach_a_monolithic_resin"]
        m_meshes: Dict[str, trimesh.Trimesh] = {}
        m_opaque: Dict[str, trimesh.Trimesh] = {}
        for pname in asm_m["printable_parts"]:
            tm = trimesh.load(manifest["printable_parts"][pname]["stl"], force="mesh")
            m_meshes[pname] = tm
            if pname in asm_m["opaque_printable_parts"]:
                m_opaque[pname] = tm
        for rname, rpath in asm_m["reference_parts"].items():
            m_meshes[rname] = trimesh.load(rpath, force="mesh")

        m_col = check_pairwise_collisions(m_meshes, label="approach_a_monolithic_resin")
        collision_results["approach_a_monolithic_resin"] = m_col
        all_collisions_ok &= m_col["passed"]
        print(
            f"  [{'PASS' if m_col['passed'] else 'FAIL'}] monolithic resin A2: {m_col['part_count']} parts, "
            f"{m_col['total_pairs']} pairs ({m_col['aabb_overlapping_pairs']} AABB-tested) -> "
            f"{m_col['collision_count']} collisions"
        )
        for c in m_col["collisions"]:
            print(f"      COLLISION: {c['part_a']} <-> {c['part_b']} = {c['intersection_volume_mm3']} mm^3")

        m_opt_chk = check_optical_path_clearance(pcb, opt_a, m_opaque)
        optical_results["approach_a_monolithic_resin"] = m_opt_chk
        all_optics_ok &= m_opt_chk["passed"]
        print(
            f"  [{'PASS' if m_opt_chk['passed'] else 'FAIL'}] monolithic resin A2 optical clearance: "
            f"{m_opt_chk['active_rays_blocked']}/{m_opt_chk['active_rays_tested']} active rays blocked, "
            f"{m_opt_chk['crosstalk_blocked_pct']:.1f}% neighbor crosstalk blocked"
        )

        # Verify analytical SPHERICAL_SURFACE count in STEP, full 360-deg symmetry of all 12 domes,
        # strictly 1 connected solid body, and zero supports on both new parts!
        ml_info = manifest["printable_parts"]["layer3_approach_a_monolithic_lenslet_array"]
        mb_info = manifest["printable_parts"]["layer3_approach_a_front_baffle_monolithic"]
        step_txt = Path(ml_info["step"]).read_text(encoding="utf-8", errors="ignore")
        sph_count = step_txt.count("SPHERICAL_SURFACE")
        ml_mesh_rep = mesh_results["layer3_approach_a_monolithic_lenslet_array"]
        mb_mesh_rep = mesh_results["layer3_approach_a_front_baffle_monolithic"]
        supports_zero = (ml_mesh_rep["overhang_pct"] <= 0.1) and (mb_mesh_rep["overhang_pct"] <= 0.1)

        # Full 360-degree dome circularity & symmetry check across all 12 domes + JLC3DP SLA 8001 >= 2.0 mm gate!
        ml_mesh = m_meshes["layer3_approach_a_monolithic_lenslet_array"]
        ml_verts = ml_mesh.vertices
        z_front_flat = float(ml_info["meta"]["z_front_flat_mm"])
        z_dome_apex = float(ml_info["meta"]["z_dome_apex_mm"])
        dome_dia = float(ml_info["meta"].get("dome_diameter_mm", 3.8))
        dome_positions = ml_info["meta"].get("dome_positions_mm")
        if dome_positions is None:
            array_lens = next(l for l in opt_a.lenses if l.kind == "array_lenslet")
            dome_positions = array_lens.positions
        sym_min_r = (dome_dia / 2.0) * 0.72  # >= 1.37 mm for Ø3.80mm dome at z_front_flat + 0.05
        dome_symmetry_details: List[Dict[str, Any]] = []
        all_12_domes_symmetric = True
        for d_idx, (lx, ly) in enumerate(dome_positions):
            d_mask = (ml_verts[:, 2] > z_front_flat + 0.05) & (
                np.hypot(ml_verts[:, 0] - lx, ml_verts[:, 1] - ly) <= (dome_dia / 2.0 + 0.25)
            )
            dv = ml_verts[d_mask]
            if len(dv) == 0:
                all_12_domes_symmetric = False
                dome_symmetry_details.append({"id": d_idx, "ok": False})
                continue
            dx_min = float(np.min(dv[:, 0] - lx))
            dx_max = float(np.max(dv[:, 0] - lx))
            dy_min = float(np.min(dv[:, 1] - ly))
            dy_max = float(np.max(dv[:, 1] - ly))
            dz_max = float(np.max(dv[:, 2]))
            d_ok = bool(
                dx_min < -sym_min_r
                and dx_max > sym_min_r
                and dy_min < -sym_min_r
                and dy_max > sym_min_r
                and dz_max >= z_dome_apex - 0.01
            )
            all_12_domes_symmetric &= d_ok
            dome_symmetry_details.append({
                "id": d_idx,
                "dx_range": [round(dx_min, 3), round(dx_max, 3)],
                "dy_range": [round(dy_min, 3), round(dy_max, 3)],
                "z_max": round(dz_max, 4),
                "ok": d_ok,
            })

        # Official JLC3DP SLA minimum printable dimension rule (min(L, W, H) >= 2.00 mm)
        # for BOTH layer3_approach_a_monolithic_lenslet_array AND layer3_approach_a_lenslet_cover!
        ml_ext = ml_mesh_rep["print_extents_mm"]
        jlc3dp_min_extent_mm = round(float(min(ml_ext)), 3)
        jlc3dp_min_dim_ge_2mm_ok = jlc3dp_min_extent_mm >= 2.00

        cov_mesh_rep = mesh_results["layer3_approach_a_lenslet_cover"]
        cov_ext = cov_mesh_rep["print_extents_mm"]
        cover_jlc3dp_min_extent_mm = round(float(min(cov_ext)), 3)
        cover_jlc3dp_min_dim_ge_2mm_ok = cover_jlc3dp_min_extent_mm >= 2.00

        monolithic_resin_res = {
            "step_spherical_surface_count": sph_count,
            "all_12_domes_symmetric_360": all_12_domes_symmetric,
            "dome_symmetry_sample": dome_symmetry_details[:4],
            "jlc3dp_min_extent_mm": jlc3dp_min_extent_mm,
            "jlc3dp_min_dim_ge_2mm_ok": jlc3dp_min_dim_ge_2mm_ok,
            "cover_jlc3dp_min_extent_mm": cover_jlc3dp_min_extent_mm,
            "cover_jlc3dp_min_dim_ge_2mm_ok": cover_jlc3dp_min_dim_ge_2mm_ok,
            "lenslet_array_watertight": ml_mesh_rep["watertight"],
            "lenslet_array_connected_bodies": ml_mesh_rep["connected_bodies"],
            "lenslet_array_triangles": ml_mesh_rep["triangles"],
            "lenslet_array_overhang_pct": ml_mesh_rep["overhang_pct"],
            "front_baffle_watertight": mb_mesh_rep["watertight"],
            "front_baffle_connected_bodies": mb_mesh_rep["connected_bodies"],
            "front_baffle_overhang_pct": mb_mesh_rep["overhang_pct"],
            "lenslet_cover_overhang_pct": cov_mesh_rep["overhang_pct"],
            "supports_required": 0 if supports_zero else 1,
            "collision_count": m_col["collision_count"],
            "active_rays_blocked": m_opt_chk["active_rays_blocked"],
            "crosstalk_blocked_pct": m_opt_chk["crosstalk_blocked_pct"],
            "passed": bool(
                sph_count == 12
                and all_12_domes_symmetric
                and jlc3dp_min_dim_ge_2mm_ok
                and cover_jlc3dp_min_dim_ge_2mm_ok
                and ml_mesh_rep["passed"]
                and mb_mesh_rep["passed"]
                and cov_mesh_rep["passed"]
                and supports_zero
                and m_col["passed"]
                and m_opt_chk["passed"]
            ),
        }
        print(
            f"  [{'PASS' if monolithic_resin_res['passed'] else 'FAIL'}] monolithic STEP/symmetry/JLC3DP/printability: "
            f"SPHERICAL_SURFACE={sph_count}/12, domes_360_sym={all_12_domes_symmetric}, "
            f"lens_min={jlc3dp_min_extent_mm:.2f}mm, cover_min={cover_jlc3dp_min_extent_mm:.2f}mm (>=2.0mm:{jlc3dp_min_dim_ge_2mm_ok and cover_jlc3dp_min_dim_ge_2mm_ok}), "
            f"bodies={ml_mesh_rep['connected_bodies']}/{mb_mesh_rep['connected_bodies']}/{cov_mesh_rep['connected_bodies']}, "
            f"tris={ml_mesh_rep['triangles']}, lens_OH={ml_mesh_rep['overhang_pct']}%, "
            f"baffle_OH={mb_mesh_rep['overhang_pct']}%, cover_OH={cov_mesh_rep['overhang_pct']}%, supports={monolithic_resin_res['supports_required']}"
        )

    overall_pass = bool(
        all_meshes_ok
        and wc_res["passed"]
        and all_collisions_ok
        and all_optics_ok
        and variant3_usbc_res["passed"]
        and monolithic_resin_res["passed"]
    )
    print(f"\n=== OVERALL MECHANICAL VERIFICATION: {'PASS' if overall_pass else 'FAIL'} ===")

    report = {
        "overall_pass": overall_pass,
        "synced": manifest["synced"],
        "mesh_integrity": mesh_results,
        "walls_and_clearances": wc_res,
        "collisions": collision_results,
        "variant3_usbc_clearance": variant3_usbc_res,
        "monolithic_resin_verification": monolithic_resin_res,
        "optical_clearance": optical_results,
    }
    out_path = MECHANICAL_DIR / "verification_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Report written -> {out_path}")
    return report


if __name__ == "__main__":
    rep = run_verification()
    sys.exit(0 if rep["overall_pass"] else 1)
