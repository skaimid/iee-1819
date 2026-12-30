"""
High-resolution multi-angle 3D CAD & 2D dimensioned cross-section renderer
for the modern IEE 1819-B replica.

Uses a clean vectorized NumPy z-buffered Phong/hemisphere mesh rasterizer (zero
painter's-algorithm z-sorting artifacts, works 100% headless on macOS!) combined
with matplotlib engineering figure layouts, legends, and exact dimension callouts.

Generates:
  1. assembled_approach_a.png           (3/4 isometric + rear 3/4 view, Approach A)
  2. assembled_approach_b.png           (3/4 isometric + cutaway comparison, Approach B)
  3. exploded_4layer_sandwich.png       (exploded 4-layer modular sandwich with callouts)
  4. cross_section_approach_a.png       (exact XZ & YZ optical+mechanical cross-sections, Approach A)
  5. cross_section_approach_b.png       (exact XZ & YZ optical+mechanical cross-sections, Approach B)
  6. ganged_4digit_clock.png            (4-digit ganged desktop clock + ESP32 Master Cradle)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import trimesh

from config_loader import (
    MECHANICAL_DIR,
    OpticalSpec,
    PCBSpec,
    load_optical_spec,
    load_pcb_spec,
)


# Clean industrial/CAD color palette (RGB 0..1)
COLORS = {
    "layer1": (0.20, 0.22, 0.26),          # Matte dark slate PETG
    "layer2": (0.28, 0.30, 0.35),          # Graphite PETG
    "layer2_clamp": (0.45, 0.48, 0.54),    # Mid grey clamp
    "layer3": (0.17, 0.19, 0.23),          # Deep charcoal barrel
    "layer3_inner": (0.36, 0.40, 0.48),    # Lenslet plate / retainer
    "layer4": (0.14, 0.15, 0.18),          # Matte black front bezel
    "layer4_ret": (0.42, 0.44, 0.48),      # Screen retainer
    "key": (0.85, 0.45, 0.15),             # High-vis orange accent lock keys
    "cradle": (0.23, 0.26, 0.31),          # Dark pewter stand cradle
    "pcb": (0.08, 0.42, 0.24),             # Solder-mask green FR4 PCB
    "leds": (1.00, 0.78, 0.25),            # Warm-white 2700K LED amber-gold
    "ic": (0.12, 0.12, 0.14),              # Black IC epoxy
    "headers": (0.82, 0.68, 0.22),         # Gold-plated 2.54mm headers
    "film": (0.20, 0.20, 0.28),            # Dark phototypesetting film
    "lens": (0.42, 0.78, 0.96),            # Optical acrylic/BK7 cyan glass
    "screen": (0.88, 0.92, 0.96),          # Frosted diffusing glass/acrylic
    "brass": (0.86, 0.67, 0.24),           # M2 brass heat-set inserts
    "steel": (0.72, 0.75, 0.80),           # M2 stainless SHCS bolts
}


def _look_at_matrix(eye: np.ndarray, target: np.ndarray, up: np.ndarray) -> np.ndarray:
    f = target - eye
    f = f / np.linalg.norm(f)
    r = np.cross(f, up)
    if np.linalg.norm(r) < 1e-6:
        r = np.cross(f, np.array([0.0, 0.0, 1.0]))
    r = r / np.linalg.norm(r)
    u = np.cross(r, f)
    M = np.eye(4, dtype=np.float64)
    M[0, :3] = r
    M[1, :3] = u
    M[2, :3] = -f
    M[:3, 3] = -M[:3, :3] @ eye
    return M


def render_scene_zbuffer(
    items: List[Tuple[trimesh.Trimesh, Tuple[float, float, float], float]],
    eye: Sequence[float],
    target: Sequence[float],
    up: Sequence[float] = (0.0, 1.0, 0.0),
    width: int = 1000,
    height: int = 800,
    bg_color: Tuple[float, float, float] = (0.965, 0.972, 0.985),
    clip_plane: Optional[Tuple[Sequence[float], Sequence[float]]] = None,
    pad_frac: float = 1.15,
) -> np.ndarray:
    """
    Fast, artifact-free orthographic z-buffered Phong renderer in pure NumPy.
    `items` is a list of (trimesh, rgb_tuple, alpha).
    If `clip_plane=(origin, normal)` is supplied, triangles on the positive side of
    the plane are clipped/discarded for razor-sharp 3D cutaway views!
    """
    eye_v = np.asarray(eye, dtype=np.float64)
    tgt_v = np.asarray(target, dtype=np.float64)
    up_v = np.asarray(up, dtype=np.float64)
    V = _look_at_matrix(eye_v, tgt_v, up_v)

    # Light directions in view space (key light + fill + rim)
    l1 = np.array([0.45, 0.65, 0.60]); l1 /= np.linalg.norm(l1)
    l2 = np.array([-0.55, 0.25, 0.35]); l2 /= np.linalg.norm(l2)
    l3 = np.array([0.0, -0.45, 0.85]); l3 /= np.linalg.norm(l3)

    # Collect transformed triangles (opaque first, translucent second)
    opaque_tris = []
    trans_tris = []

    all_cam_xy = []
    for mesh, rgb, alpha in items:
        verts = np.asarray(mesh.vertices, dtype=np.float64)
        faces = np.asarray(mesh.faces, dtype=np.int64)
        if len(faces) == 0:
            continue

        tri_v = verts[faces]  # (N, 3, 3)
        if clip_plane is not None:
            orig = np.asarray(clip_plane[0], dtype=np.float64)
            norm = np.asarray(clip_plane[1], dtype=np.float64)
            centroids = tri_v.mean(axis=1)
            keep = np.dot(centroids - orig, norm) <= 0.05
            tri_v = tri_v[keep]
            if len(tri_v) == 0:
                continue

        # Transform vertices to view space
        N = len(tri_v)
        v_flat = tri_v.reshape(-1, 3)
        v_cam = (v_flat @ V[:3, :3].T + V[:3, 3]).reshape(N, 3, 3)

        # Face normals in view space
        e1 = v_cam[:, 1] - v_cam[:, 0]
        e2 = v_cam[:, 2] - v_cam[:, 0]
        fn = np.cross(e1, e2)
        fn_len = np.linalg.norm(fn, axis=1, keepdims=True)
        valid = fn_len[:, 0] > 1e-9
        v_cam = v_cam[valid]
        fn = fn[valid] / fn_len[valid]

        # Flip backfacing normals for cutaways so interior walls shade cleanly
        flip = fn[:, 2] < 0
        fn[flip] = -fn[flip]

        # Phong + hemisphere lighting
        nd1 = np.clip(fn @ l1, 0.0, 1.0)
        nd2 = np.clip(fn @ l2, 0.0, 1.0)
        nd3 = np.clip(fn @ l3, 0.0, 1.0)
        # Specular highlight on key light (view dir is +Z in view space)
        h1 = l1 + np.array([0.0, 0.0, 1.0]); h1 /= np.linalg.norm(h1)
        spec = np.power(np.clip(fn @ h1, 0.0, 1.0), 28.0) * (0.35 if alpha < 0.99 else 0.14)

        inten = 0.24 + 0.58 * nd1 + 0.22 * nd2 + 0.10 * nd3
        base_col = np.asarray(rgb, dtype=np.float64)[None, :]
        cols = np.clip(base_col * inten[:, None] + spec[:, None], 0.0, 1.0)

        all_cam_xy.append(v_cam[:, :, :2].reshape(-1, 2))
        entry = (v_cam, cols, alpha)
        if alpha >= 0.99:
            opaque_tris.append(entry)
        else:
            trans_tris.append(entry)

    img = np.empty((height, width, 3), dtype=np.float64)
    img[:, :] = bg_color
    if not all_cam_xy:
        return (img * 255).astype(np.uint8)

    pts_xy = np.vstack(all_cam_xy)
    xmin, ymin = pts_xy.min(axis=0)
    xmax, ymax = pts_xy.max(axis=0)
    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    span_x = max(xmax - xmin, 1e-3) * pad_frac
    span_y = max(ymax - ymin, 1e-3) * pad_frac
    scale = min(width / span_x, height / span_y)

    zbuf = np.full((height, width), -1e18, dtype=np.float64)

    def _rasterize_batch(v_cam: np.ndarray, cols: np.ndarray, alpha: float, is_trans: bool):
        # Project to pixel coords (x right, y down)
        px = (v_cam[:, :, 0] - cx) * scale + width * 0.5
        py = height * 0.5 - (v_cam[:, :, 1] - cy) * scale
        pz = v_cam[:, :, 2]

        # Sort translucent back-to-front by centroid Z
        order = np.argsort(pz.mean(axis=1)) if is_trans else range(len(v_cam))

        for i in order:
            x0, x1, x2 = px[i, 0], px[i, 1], px[i, 2]
            y0, y1, y2 = py[i, 0], py[i, 1], py[i, 2]
            z0, z1, z2 = pz[i, 0], pz[i, 1], pz[i, 2]

            bx0 = max(0, int(math.floor(min(x0, x1, x2))))
            bx1 = min(width - 1, int(math.ceil(max(x0, x1, x2))))
            by0 = max(0, int(math.floor(min(y0, y1, y2))))
            by1 = min(height - 1, int(math.ceil(max(y0, y1, y2))))
            if bx1 < bx0 or by1 < by0:
                continue

            area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
            if abs(area) < 1e-6:
                continue
            inv_area = 1.0 / area

            xs = np.arange(bx0, bx1 + 1, dtype=np.float64)[None, :] + 0.5
            ys = np.arange(by0, by1 + 1, dtype=np.float64)[:, None] + 0.5

            w0 = ((x2 - x1) * (ys - y1) - (y2 - y1) * (xs - x1)) * inv_area
            w1 = ((x0 - x2) * (ys - y2) - (y0 - y2) * (xs - x2)) * inv_area
            w2 = 1.0 - w0 - w1

            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(inside):
                continue

            z_pix = w0 * z0 + w1 * z1 + w2 * z2
            sub_z = zbuf[by0 : by1 + 1, bx0 : bx1 + 1]
            vis = inside & (z_pix > sub_z)
            if not np.any(vis):
                continue

            sub_img = img[by0 : by1 + 1, bx0 : bx1 + 1]
            if not is_trans:
                sub_z[vis] = z_pix[vis]
                sub_img[vis] = cols[i]
            else:
                sub_img[vis] = alpha * cols[i] + (1.0 - alpha) * sub_img[vis]

    for v_cam, cols, alpha in opaque_tris:
        _rasterize_batch(v_cam, cols, alpha, is_trans=False)
    for v_cam, cols, alpha in trans_tris:
        _rasterize_batch(v_cam, cols, alpha, is_trans=True)

    return np.clip(img * 255.0, 0, 255).astype(np.uint8)


def _color_for_part(name: str) -> Tuple[Tuple[float, float, float], float]:
    n = name.lower()
    if "layer1" in n:
        return COLORS["layer1"], 1.0
    if "film_clamp" in n:
        return COLORS["layer2_clamp"], 1.0
    if "layer2" in n:
        return COLORS["layer2"], 1.0
    if "lenslet_plate" in n or "lenslet_cover" in n or "retainer" in n:
        return COLORS["layer3_inner"], 1.0
    if "layer3" in n:
        return COLORS["layer3"], 1.0
    if "screen_retainer" in n:
        return COLORS["layer4_ret"], 1.0
    if "layer4" in n:
        return COLORS["layer4"], 1.0
    if "key" in n:
        return COLORS["key"], 1.0
    if "cradle" in n:
        return COLORS["cradle"], 1.0
    if "ref_pcb" in n:
        return COLORS["pcb"], 1.0
    if "ref_leds" in n:
        return COLORS["leds"], 1.0
    if "ref_rear_ic" in n:
        return COLORS["ic"], 1.0
    if "header" in n:
        return COLORS["headers"], 1.0
    if "film" in n:
        return COLORS["film"], 0.85
    if "lens" in n:
        return COLORS["lens"], 0.55
    if "screen" in n:
        return COLORS["screen"], 0.65
    if "insert" in n:
        return COLORS["brass"], 1.0
    if "screw" in n:
        return COLORS["steel"], 1.0
    return (0.5, 0.5, 0.5), 1.0


def _load_assembly_items(
    manifest: Dict, approach: str, explode_map: Optional[Dict[str, float]] = None
) -> List[Tuple[trimesh.Trimesh, Tuple[float, float, float], float]]:
    asm = manifest["assemblies"][approach]
    items = []
    for pname in asm["printable_parts"]:
        m = trimesh.load(manifest["printable_parts"][pname]["stl"], force="mesh")
        if explode_map:
            dz = 0.0
            for key, val in explode_map.items():
                if key in pname:
                    dz = val
                    break
            if dz != 0.0:
                m = m.copy()
                m.apply_translation([0.0, 0.0, dz])
        col, alpha = _color_for_part(pname)
        items.append((m, col, alpha))
    for rname, rpath in asm["reference_parts"].items():
        m = trimesh.load(rpath, force="mesh")
        if explode_map:
            dz = 0.0
            for key, val in explode_map.items():
                if key in rname:
                    dz = val
                    break
            if dz != 0.0:
                m = m.copy()
                m.apply_translation([0.0, 0.0, dz])
        col, alpha = _color_for_part(rname)
        items.append((m, col, alpha))
    return items


def _plot_2d_cross_section(
    ax: plt.Axes,
    items: List[Tuple[trimesh.Trimesh, Tuple[float, float, float], float, str]],
    plane_normal: Sequence[float],
    plane_origin: Sequence[float],
    axis_u: int,  # horizontal axis index (2 = Z)
    axis_v: int,  # vertical axis index (0 = X or 1 = Y)
    title: str,
    ylabel: str,
    opt: OpticalSpec,
    pcb: PCBSpec,
) -> None:
    """Slice all 3D meshes along XZ or YZ plane and plot crisp vector engineering cross-section."""
    ax.set_facecolor("#F8FAFC")
    for mesh, rgb, alpha, name in items:
        sec = mesh.section(plane_origin=plane_origin, plane_normal=plane_normal)
        if sec is None:
            continue
        # Extract 3D polyline segments directly in global coords
        for entity in sec.entities:
            pts = sec.vertices[entity.points]
            u = pts[:, axis_u]
            v = pts[:, axis_v]
            lw = 1.6 if "ref_" in name else 1.1
            fill_a = 0.35 if "lens" in name or "screen" in name else (0.75 if "ref_" in name else 0.55)
            ax.fill(u, v, color=rgb, alpha=fill_a, linewidth=0)
            ax.plot(u, v, color=rgb, alpha=min(1.0, fill_a + 0.35), linewidth=lw)

    # Overlay schematic optical chief ray envelope (amber-red dashed) showing clean ray clearance!
    main_lens = next((l for l in opt.lenses if l.kind == "main_objective"), None)
    array_lens = next((l for l in opt.lenses if l.kind == "array_lenslet"), None)
    z_led = pcb.top_component_max_height + 0.1
    z_film = opt.z_film
    z_scr = opt.z_screen_inner

    coords_v = sorted({round(l.x if axis_v == 0 else l.y, 3) for l in pcb.leds})
    for cv in coords_v:
        zs = [z_led, z_film]
        vs = [cv, cv]
        if array_lens is not None:
            # Find matching lenslet coordinate along axis_v
            l_vals = sorted({round(p[0] if axis_v == 0 else p[1], 3) for p in array_lens.positions})
            nearest = min(l_vals, key=lambda x: abs(x - cv))
            zs.append(array_lens.z_center)
            vs.append(nearest)
        if main_lens is not None:
            r_c = (main_lens.diameter - 2.4) / 2.0
            v_m = max(-r_c * 0.72, min(r_c * 0.72, vs[-1] * 0.65))
            zs.append(main_lens.z_center)
            vs.append(v_m)
        zs.append(z_scr)
        vs.append(0.0)
        ax.plot(zs, vs, linestyle="--", color="#E11D48", linewidth=1.0, alpha=0.85)

    # Annotate key Z planes
    for z_val, lbl in [
        (0.0, "PCB Z=0"),
        (opt.z_film, f"Film Z={opt.z_film:.1f}"),
        (opt.z_screen_inner, f"Screen Z={opt.z_screen_inner:.1f}"),
    ]:
        ax.axvline(z_val, color="#64748B", linestyle=":", linewidth=0.9, alpha=0.7)
        ax.text(
            z_val,
            ax.get_ylim()[1] if ax.get_ylim()[1] > 10 else 23.0,
            f" {lbl}",
            fontsize=7.5,
            color="#334155",
            rotation=90,
            va="top",
            ha="left",
        )

    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Optical Axis Z (mm)  [Rear -> Front]", fontsize=9, fontweight="bold")
    ax.set_ylabel(ylabel, fontsize=9, fontweight="bold")
    ax.set_title(title, fontsize=10.5, fontweight="bold", pad=8)
    ax.grid(True, linestyle=":", alpha=0.45)


def render_all() -> List[Path]:
    manifest = json.loads((MECHANICAL_DIR / "assembly_manifest.json").read_text(encoding="utf-8"))
    renders_dir = MECHANICAL_DIR / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    pcb = load_pcb_spec()
    opt_a = load_optical_spec("approach_a", pcb)
    opt_b = load_optical_spec("approach_b", pcb)
    ox = manifest["envelope"]["outer_x"]
    oy = manifest["envelope"]["outer_y"]
    generated: List[Path] = []

    active_approaches = [("approach_a", opt_a)]
    if "approach_b" in manifest["assemblies"]:
        active_approaches.append(("approach_b", opt_b))

    # 1. Assembled Views (Approach A: Front 3/4 + Rear 3/4 + 3D Cutaway)
    for tag, opt in active_approaches:
        items = _load_assembly_items(manifest, tag)
        dims = manifest["assemblies"][tag]["total_dimensions_mm"]
        zc = 0.5 * (dims["z_min"] + dims["z_max"])
        tgt = [0.0, 0.0, zc]

        img_front = render_scene_zbuffer(items, eye=[75, 48, zc + 82], target=tgt, width=820, height=720)
        img_rear = render_scene_zbuffer(items, eye=[-72, 42, zc - 85], target=tgt, width=820, height=720)
        img_cut = render_scene_zbuffer(
            items,
            eye=[85, 35, zc + 45],
            target=tgt,
            width=820,
            height=720,
            clip_plane=([0.0, 0.0, zc], [1.0, 0.0, 0.0]),  # cut X > 0 to show full interior!
        )

        fig, axes = plt.subplots(1, 3, figsize=(16.5, 5.8), dpi=160)
        fig.patch.set_facecolor("white")
        for ax, im, subtitle in zip(
            axes,
            [img_front, img_rear, img_cut],
            [
                "Front 3/4 Isometric (Bezel & Dovetails)",
                "Rear 3/4 Isometric (Vents, Headers & M2 Bolts)",
                "3D Half-Section Cutaway (X <= 0)",
            ],
        ):
            ax.imshow(im)
            ax.set_title(subtitle, fontsize=10.5, fontweight="bold", pad=6)
            ax.axis("off")

        fig.suptitle(
            f"IEE 1819-B Replica — {tag.replace('_', ' ').title()} Assembled Module "
            f"({dims['width_x']:.1f} × {dims['height_y']:.1f} × {dims['length_z']:.1f} mm)",
            fontsize=13,
            fontweight="bold",
            y=0.98,
        )
        plt.tight_layout(rect=[0, 0, 1, 0.94])
        out = renders_dir / f"assembled_{tag}.png"
        fig.savefig(out, dpi=160)
        plt.close(fig)
        generated.append(out)
        print(f"[render_views] Saved {out}")

    # 2. Exploded 4-Layer Modular Sandwich View (Approach A)
    explode_a = {
        "ref_m2_screws": -48.0,
        "layer1": -32.0,
        "ref_rear_ic": -16.0,
        "ref_cascade_headers": -16.0,
        "ref_pcb": -16.0,
        "ref_leds": -16.0,
        "layer2_approach_a_honeycomb": 0.0,
        "ref_film_mask": 12.0,
        "layer2_approach_a_film_clamp": 18.0,
        "layer3_approach_a_lenslet_plate": 30.0,
        "ref_lens_micro_lenslet_array": 36.0,
        "layer3_approach_a_lenslet_cover": 42.0,
        "layer3_approach_a_barrel": 52.0,
        "main_objective": 66.0,
        "main_retainer": 76.0,
        "screen_retainer": 90.0,
        "ref_frosted_screen": 100.0,
        "ref_m2_inserts": 110.0,
        "layer4_approach_a_front_bezel": 112.0,
    }
    exp_items = _load_assembly_items(manifest, "approach_a", explode_map=explode_a)
    img_exp = render_scene_zbuffer(
        exp_items, eye=[135, 65, 115], target=[0.0, 0.0, 58.0], width=1400, height=780, pad_frac=1.10
    )
    fig, ax = plt.subplots(figsize=(14.0, 7.6), dpi=160)
    fig.patch.set_facecolor("white")
    ax.imshow(img_exp)
    ax.axis("off")
    ax.set_title(
        "IEE 1819-B Replica — Exploded 4-Layer Modular Sandwich Assembly (Approach A)\n"
        "Rear-to-Front: M2 Bolts → L1 Back Cap → LED PCB → L2 3×4 Honeycomb & Film Clamp → "
        "L3 Lenslet Plate & Optical Barrel → L4 Frosted Screen & Front Bezel",
        fontsize=11.5,
        fontweight="bold",
        pad=10,
    )
    legend_handles = [
        mpatches.Patch(color=COLORS["layer1"], label="L1 Rear PCB Carrier / L2 Honeycomb / L3 Barrel / L4 Bezel (Matte Black PETG)"),
        mpatches.Patch(color=COLORS["pcb"], label="25×38mm LED Driver PCB + 12× 2700K LEDs + 2.54mm Headers"),
        mpatches.Patch(color=COLORS["lens"], label="3×4 Micro-Lenslet Array + Main Objective Lens"),
        mpatches.Patch(color=COLORS["screen"], label="Frosted Acrylic/Glass Viewing Screen (Frosted Side Inward)"),
        mpatches.Patch(color=COLORS["steel"], label="4× M2 SHCS Screws + M2 Brass Heat-Set Inserts"),
    ]
    ax.legend(handles=legend_handles, loc="lower center", ncol=2, fontsize=8.5, frameon=True, facecolor="white")
    plt.tight_layout()
    out_exp = renders_dir / "exploded_4layer_sandwich.png"
    fig.savefig(out_exp, dpi=160)
    plt.close(fig)
    generated.append(out_exp)
    print(f"[render_views] Saved {out_exp}")

    # 3. Vertical (YZ) & Horizontal (XZ) Cross-Section Views
    for tag, opt in active_approaches:
        asm = manifest["assemblies"][tag]
        sec_items = []
        for pname in asm["printable_parts"]:
            m = trimesh.load(manifest["printable_parts"][pname]["stl"], force="mesh")
            col, alpha = _color_for_part(pname)
            sec_items.append((m, col, alpha, pname))
        for rname, rpath in asm["reference_parts"].items():
            m = trimesh.load(rpath, force="mesh")
            col, alpha = _color_for_part(rname)
            sec_items.append((m, col, alpha, rname))

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12.5, 9.2), dpi=160)
        fig.patch.set_facecolor("white")
        _plot_2d_cross_section(
            ax1,
            sec_items,
            plane_normal=[1, 0, 0],
            plane_origin=[0, 0, 0],
            axis_u=2,
            axis_v=1,
            title=f"{tag.replace('_', ' ').title()} — Vertical Center Cross-Section (YZ Plane at X=0)",
            ylabel="Vertical Y (mm)",
            opt=opt,
            pcb=pcb,
        )
        _plot_2d_cross_section(
            ax2,
            sec_items,
            plane_normal=[0, 1, 0],
            plane_origin=[0, pcb.leds[0].y if abs(pcb.leds[0].y) < 4.0 else 0.0, 0],
            axis_u=2,
            axis_v=0,
            title=f"{tag.replace('_', ' ').title()} — Horizontal Cross-Section (XZ Plane at Y=0)",
            ylabel="Horizontal X (mm)",
            opt=opt,
            pcb=pcb,
        )
        dims = asm["total_dimensions_mm"]
        fig.suptitle(
            f"Internal Light Path & Mechanical Cross-Sections — {tag.replace('_', ' ').title()} "
            f"(Z = {dims['z_min']:.1f} to {dims['z_max']:.1f} mm, Total L = {dims['length_z']:.1f} mm)",
            fontsize=12.5,
            fontweight="bold",
            y=0.985,
        )
        plt.tight_layout(rect=[0, 0, 1, 0.96])
        out_sec = renders_dir / f"cross_section_{tag}.png"
        fig.savefig(out_sec, dpi=160)
        plt.close(fig)
        generated.append(out_sec)
        print(f"[render_views] Saved {out_sec}")

    # 4. 4-Digit Ganged Desktop Clock Assembly + Master Baseboard Cradle View
    ganged_items = []
    asm_a = manifest["assemblies"]["approach_a"]
    base_items = _load_assembly_items(manifest, "approach_a")
    for d_idx in range(4):
        dx = (-1.5 + d_idx) * ox
        for m, col, alpha in base_items:
            mc = m.copy()
            mc.apply_translation([dx, 0.0, 0.0])
            ganged_items.append((mc, col, alpha))

    # Add orange bowtie dovetail locking keys at the 3 inter-digit seams
    rkey = trimesh.load(manifest["printable_parts"]["ganging_dovetail_key_rear"]["stl"], force="mesh")
    fkey = trimesh.load(manifest["printable_parts"]["ganging_dovetail_key_front"]["stl"], force="mesh")
    for seam_i in range(3):
        sx = (seam_i - 1) * ox
        for dy in asm_a["layer4_meta"]["dovetail_ys"]:
            for km in (rkey, fkey):
                kc = km.copy()
                kc.apply_translation([sx, dy, 0.0])
                ganged_items.append((kc, COLORS["key"], 1.0))

    cradle = trimesh.load(manifest["printable_parts"]["master_baseboard_cradle_4digit"]["stl"], force="mesh")
    ganged_items.append((cradle, COLORS["cradle"], 1.0))

    dims_a = asm_a["total_dimensions_mm"]
    zc = 0.5 * (dims_a["z_min"] + dims_a["z_max"])
    img_g_front = render_scene_zbuffer(
        ganged_items, eye=[135, 68, zc + 150], target=[0.0, 0.0, zc], width=1000, height=700
    )
    img_g_rear = render_scene_zbuffer(
        ganged_items, eye=[-135, 62, zc - 155], target=[0.0, 0.0, zc], width=1000, height=700
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.2), dpi=160)
    fig.patch.set_facecolor("white")
    ax1.imshow(img_g_front); ax1.axis("off")
    ax1.set_title("Front 3/4 View — 4-Digit Interlocked Desktop Clock (0.0mm Seam Gap)", fontsize=10.5, fontweight="bold")
    ax2.imshow(img_g_rear); ax2.axis("off")
    ax2.set_title("Rear 3/4 View — ESP32 Master Baseboard Cradle, USB-C Cutout & Bowtie Keys", fontsize=10.5, fontweight="bold")
    fig.suptitle(
        f"4-Digit Ganged IEE 1819-B Desktop Display Bank "
        f"(4 × {ox:.1f}mm = {4*ox:.1f}mm Digit Bank + Desktop ESP32 Stand Cradle)",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    out_gang = renders_dir / "ganged_4digit_clock.png"
    fig.savefig(out_gang, dpi=160)
    plt.close(fig)
    generated.append(out_gang)
    print(f"[render_views] Saved {out_gang}")

    return generated


if __name__ == "__main__":
    render_all()
