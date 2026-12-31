"""
Headless Blender 5.x Cycles 3D Product & Genuine Physical Optical Projection Simulation
for the Modern IEE 1819-B Replica (Variant 3 AIO_XIAO_TypeC + Monolithic Clear-Resin SLA
3x4 Micro-Lens Array + Ø20 f=50 N-BK7 Main Lens + Approach A2 Darkbox).

Generates 4 publication-grade Cycles renders in mechanical/renders/:
  1. blender_exploded_view.png         (1920x1200, studio Cycles exploded assembly + callouts)
  2. blender_cutaway_section.png       (1600x1100, studio Cycles cutaway showing optical stack & +X USB-C)
  3. blender_optical_projection_sim.png (1600x900, GENUINE Cycles CPU+OpenPGL Path Guiding 2-lens refractive projection)
  4. blender_assembled_hero.png        (1600x1000, moody desk hero shot with plugged right-side USB-C & live Cycles projection)

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender -b -P mechanical/blender_sim.py -- --render all
  /Applications/Blender.app/Contents/MacOS/Blender -b -P mechanical/blender_sim.py -- --render optical
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MECH_DIR = PROJECT_ROOT / "mechanical"
STL_DIR = MECH_DIR / "stl"
REF_STL_DIR = STL_DIR / "reference"
RENDER_DIR = MECH_DIR / "renders"
OPT_DIR = PROJECT_ROOT / "optics" / "approach_a"
MASK_PNG = OPT_DIR / "mask_artwork_a.png"
OPT_JSON = OPT_DIR / "optical_interface.json"
XIAO_JSON = PROJECT_ROOT / "hardware" / "pcb_xiao_mechanical_interface.json"

MM = 0.001  # 1 mm = 0.001 m (true physical SI units)


# ---------------------------------------------------------------------------
# Cycles / Scene Helpers
# ---------------------------------------------------------------------------
def reset_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    return scene


def configure_cycles_gpu(scene: bpy.types.Scene, samples: int, width: int, height: int) -> None:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    use_gpu = False
    for d in prefs.devices:
        if d.type == "METAL":
            d.use = True
            use_gpu = True
        else:
            d.use = False
    scene.cycles.device = "GPU" if use_gpu else "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 12
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 6
    scene.cycles.transmission_bounces = 10
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.caustics_refractive = True
    scene.cycles.caustics_reflective = False
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100


def configure_cycles_path_guiding(
    scene: bpy.types.Scene,
    samples: int,
    width: int,
    height: int,
    training_samples: int = 48,
) -> None:
    """CPU + OpenPGL Path Guiding for genuine 2-lens refractive caustic projection."""
    scene.cycles.device = "CPU"
    scene.cycles.use_guiding = True
    scene.cycles.guiding_training_samples = training_samples
    scene.cycles.guiding_directional_sampling_type = "RIS"
    scene.cycles.use_surface_guiding = True
    scene.cycles.caustics_refractive = True
    scene.cycles.caustics_reflective = False
    scene.cycles.blur_glossy = 0.0
    scene.cycles.max_bounces = 16
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 12
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100


def set_world_color(scene: bpy.types.Scene, color: Tuple[float, float, float], strength: float) -> None:
    w = bpy.data.worlds.new("World")
    scene.world = w
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*color, 1.0)
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_area_light(
    name: str,
    location: Tuple[float, float, float],
    target: Tuple[float, float, float],
    energy: float,
    size: float,
    size_y: Optional[float] = None,
    color: Tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> bpy.types.Object:
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.color = color
    ld.shape = "RECTANGLE" if size_y is not None else "SQUARE"
    ld.size = size
    if size_y is not None:
        ld.size_y = size_y
    obj = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(obj)
    obj.location = Vector(location)
    direction = Vector(target) - Vector(location)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return obj


def add_camera(
    name: str,
    location: Tuple[float, float, float],
    target: Tuple[float, float, float],
    lens_mm: float = 65.0,
    ortho_scale: Optional[float] = None,
    up_axis: str = "Y",
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.001
    cd.clip_end = 20.0
    if ortho_scale is not None:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens_mm
    obj = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(obj)
    obj.location = Vector(location)
    direction = Vector(target) - Vector(location)
    obj.rotation_euler = direction.to_track_quat("-Z", up_axis).to_euler()
    bpy.context.scene.camera = obj
    return obj


# ---------------------------------------------------------------------------
# Materials (always constructed cleanly by bl_idname — locale-safe!)
# ---------------------------------------------------------------------------
def mat_principled(
    name: str,
    base_color: Tuple[float, float, float],
    roughness: float = 0.4,
    metallic: float = 0.0,
    specular: float = 0.5,
    coat: float = 0.0,
    transmission: float = 0.0,
    ior: float = 1.45,
    emission_color: Optional[Tuple[float, float, float]] = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular IOR Level"].default_value = specular
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Transmission Weight"].default_value = transmission
    bsdf.inputs["IOR"].default_value = ior
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission_color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_optical_black(name: str = "OpticalBlack") -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    d.inputs["Color"].default_value = (0.015, 0.015, 0.015, 1.0)
    d.inputs["Roughness"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(d.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_optical_glass(
    name: str, ior: float, tint: Tuple[float, float, float] = (0.992, 0.996, 1.0)
) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    g = nt.nodes.new("ShaderNodeBsdfGlass")
    g.inputs["Color"].default_value = (*tint, 1.0)
    g.inputs["Roughness"].default_value = 0.0
    g.inputs["IOR"].default_value = ior
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(g.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_frosted_projection_screen(
    name: str = "FrostedProjectionScreen", add_subtle_gloss: bool = False
) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    tl = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tl.inputs["Color"].default_value = (0.96, 0.96, 0.96, 1.0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if add_subtle_gloss:
        gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl.inputs["Color"].default_value = (0.95, 0.95, 0.95, 1.0)
        gl.inputs["Roughness"].default_value = 0.24
        df = nt.nodes.new("ShaderNodeBsdfDiffuse")
        df.inputs["Color"].default_value = (0.04, 0.045, 0.05, 1.0)
        mx1 = nt.nodes.new("ShaderNodeMixShader")
        mx1.inputs["Fac"].default_value = 0.88
        nt.links.new(df.outputs["BSDF"], mx1.inputs[1])
        nt.links.new(tl.outputs["BSDF"], mx1.inputs[2])
        mx2 = nt.nodes.new("ShaderNodeMixShader")
        mx2.inputs["Fac"].default_value = 0.07
        nt.links.new(mx1.outputs["Shader"], mx2.inputs[1])
        nt.links.new(gl.outputs["BSDF"], mx2.inputs[2])
        nt.links.new(mx2.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(tl.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_film_mask(name: str = "FilmMask", backlit_display: bool = False) -> bpy.types.Material:
    """
    Create photorealistic phototypesetting film mask textured with mask_artwork_a.png.
    - backlit_display=False: True physical alpha-cutout (opaque black vs Transparent BSDF) for Cycles optics!
    - backlit_display=True:  High-contrast studio display (glossy dark acetate vs crisp warm-white glyphs) for exploded view!
    """
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(MASK_PNG))
    tex.image.colorspace_settings.name = "Non-Color"
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex.outputs["Color"], mx.inputs["Fac"])
    if backlit_display:
        dark = nt.nodes.new("ShaderNodeBsdfPrincipled")
        dark.inputs["Base Color"].default_value = (0.010, 0.012, 0.016, 1.0)
        dark.inputs["Roughness"].default_value = 0.26
        dark.inputs["Specular IOR Level"].default_value = 0.32
        dark.inputs["Coat Weight"].default_value = 0.06
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (1.0, 0.90, 0.62, 1.0)
        em.inputs["Strength"].default_value = 3.5
        nt.links.new(dark.outputs["BSDF"], mx.inputs[1])
        nt.links.new(em.outputs["Emission"], mx.inputs[2])
    else:
        df = nt.nodes.new("ShaderNodeBsdfDiffuse")
        df.inputs["Color"].default_value = (0.01, 0.01, 0.01, 1.0)
        df.inputs["Roughness"].default_value = 1.0
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(df.outputs["BSDF"], mx.inputs[1])
        nt.links.new(tr.outputs["BSDF"], mx.inputs[2])
    nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    return m


def mat_emission(name: str, color: Tuple[float, float, float], strength: float) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def mat_walnut_desk(name: str = "DarkWalnutDesk") -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (18.0, 3.0, 3.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Distortion"].default_value = 1.6
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.045, 0.024, 0.014, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.115, 0.062, 0.032, 1.0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.48
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    bsdf.inputs["Coat Weight"].default_value = 0.08
    bsdf.inputs["Coat Roughness"].default_value = 0.28
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------------------
# Geometry Builders (Real STLs + Analytical Smooth Main Lens + Variant 3 PCBA)
# ---------------------------------------------------------------------------
def import_stl(
    path: Path,
    name: str,
    mat: bpy.types.Material,
    smooth_angle_deg: Optional[float] = None,
    z_offset_mm: float = 0.0,
) -> bpy.types.Object:
    bpy.ops.wm.stl_import(filepath=str(path), global_scale=MM)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    if smooth_angle_deg is not None:
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.split_angle = math.radians(smooth_angle_deg)
        mod.use_edge_angle = True
    if abs(z_offset_mm) > 1e-9:
        obj.location.z += z_offset_mm * MM
    return obj


def build_box(
    name: str,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    z_min: float,
    z_max: float,
    mat: bpy.types.Material,
    bevel_mm: float = 0.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    sx = (x_max - x_min) * MM
    sy = (y_max - y_min) * MM
    sz = (z_max - z_min) * MM
    cx = 0.5 * (x_min + x_max) * MM
    cy = 0.5 * (y_min + y_max) * MM
    cz = 0.5 * (z_min + z_max) * MM
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=bm.verts)
    if bevel_mm > 0.0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel_mm * MM, segments=2, affect="EDGES", clamp_overlap=True
        )
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_analytical_main_lens(
    name: str, mat: bpy.types.Material, z_offset_mm: float = 0.0
) -> bpy.types.Object:
    """Exact analytical smooth Ø20.0 mm f=50.0 mm PCX N-BK7 main lens (R1=25.84 mm)."""
    R1 = 25.84
    r_max = 10.0
    z_front = 26.8349 + z_offset_mm
    z_rear = 30.3483 + z_offset_mm
    n_rad = 32
    n_az = 96

    bm = bmesh.new()
    v_fc = bm.verts.new((0.0, 0.0, z_front * MM))
    rings = []
    for ir in range(1, n_rad + 1):
        rr = r_max * (ir / n_rad)
        zz = z_front + (R1 - math.sqrt(R1 * R1 - rr * rr))
        ring = []
        for ia in range(n_az):
            th = 2.0 * math.pi * ia / n_az
            ring.append(bm.verts.new((rr * math.cos(th) * MM, rr * math.sin(th) * MM, zz * MM)))
        rings.append(ring)
    rring = [
        bm.verts.new((r_max * math.cos(2.0 * math.pi * ia / n_az) * MM, r_max * math.sin(2.0 * math.pi * ia / n_az) * MM, z_rear * MM))
        for ia in range(n_az)
    ]
    v_rc = bm.verts.new((0.0, 0.0, z_rear * MM))
    for ia in range(n_az):
        ia2 = (ia + 1) % n_az
        bm.faces.new((v_fc, rings[0][ia2], rings[0][ia]))
        bm.faces.new((rings[-1][ia], rings[-1][ia2], rring[ia2], rring[ia]))
        bm.faces.new((v_rc, rring[ia], rring[ia2]))
    for ir in range(n_rad - 1):
        for ia in range(n_az):
            ia2 = (ia + 1) % n_az
            bm.faces.new((rings[ir][ia], rings[ir][ia2], rings[ir + 1][ia2], rings[ir + 1][ia]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(30.0)
    mod.use_edge_angle = True
    return obj


def build_film_mask_plane(
    name: str, mat: bpy.types.Material, z_mm: float = 12.0
) -> bpy.types.Object:
    """22.4 x 29.2 mm trimmed film sheet with exact UV coordinates matching 25x38mm mask_artwork_a.png."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    hx, hy, zf = 11.2 * MM, 14.6 * MM, z_mm * MM
    vs = [
        bm.verts.new((-hx, -hy, zf)),
        bm.verts.new((+hx, -hy, zf)),
        bm.verts.new((+hx, +hy, zf)),
        bm.verts.new((-hx, +hy, zf)),
    ]
    f = bm.faces.new(vs)
    uvs = [
        ((-11.2 + 12.5) / 25.0, (-14.6 + 19.0) / 38.0),
        ((+11.2 + 12.5) / 25.0, (-14.6 + 19.0) / 38.0),
        ((+11.2 + 12.5) / 25.0, (+14.6 + 19.0) / 38.0),
        ((-11.2 + 12.5) / 25.0, (+14.6 + 19.0) / 38.0),
    ]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_variant3_xiao_pcba(
    z_offset_mm: float = 0.0,
    lit_led_indices: Sequence[int] = (),
) -> List[bpy.types.Object]:
    """
    Build detailed Variant 3 AIO_XIAO_TypeC PCBA:
      - 25x38x1.6mm matte-dark PCB with 4 M2 holes
      - 12x 2835 warm-white LEDs on Front (+Z) with ceramic body + phosphor emitter
      - Horizontal Seeed Studio XIAO on Rear (-Z) with RF shield can, gold castellated pads, & protruding USB-C port
      - TM5020A SSOP-24 IC + flanking 0603 passives on Rear (-Z)
    """
    xiao_spec = json.loads(XIAO_JSON.read_text(encoding="utf-8"))
    objs: List[bpy.types.Object] = []

    m_pcb = mat_principled("PCB_ForestGreen", (0.024, 0.145, 0.052), roughness=0.38, specular=0.45, coat=0.14)
    m_xiao_pcb = mat_principled("XIAO_PCB", (0.018, 0.020, 0.024), roughness=0.34, specular=0.45, coat=0.12)
    m_ceramic = mat_principled("LED_Ceramic", (0.90, 0.89, 0.86), roughness=0.28)
    m_phosphor_off = mat_principled("LED_Phosphor_Off", (0.95, 0.68, 0.14), roughness=0.22, emission_color=(1.0, 0.62, 0.18), emission_strength=0.4)
    m_phosphor_on = mat_emission("LED_Phosphor_On", (1.0, 0.60, 0.20), 22.0)
    m_metal = mat_principled("NickelSteel", (0.76, 0.78, 0.80), roughness=0.22, metallic=0.95)
    m_gold = mat_principled("ENIG_Gold", (0.88, 0.68, 0.24), roughness=0.24, metallic=0.95)
    m_ic = mat_principled("IC_Epoxy", (0.035, 0.036, 0.040), roughness=0.45)

    # 1. Carrier PCB (real STL with exact 4 M2 holes)
    pcb_obj = import_stl(REF_STL_DIR / "approach_a_ref_pcb.stl", "AIO_XIAO_PCB", m_pcb, z_offset_mm=z_offset_mm)
    objs.append(pcb_obj)

    # 2. 12x 2835 LEDs on Top (+Z)
    for led in xiao_spec["leds"]:
        idx = int(led["index"])
        lx, ly = float(led["x_mm"]), float(led["y_mm"])
        body = build_box(
            f"LED_{idx}_Body", lx - 1.4, lx + 1.4, ly - 1.75, ly + 1.75,
            0.02 + z_offset_mm, 0.65 + z_offset_mm, m_ceramic, bevel_mm=0.08
        )
        die = build_box(
            f"LED_{idx}_Die", lx - 0.95, lx + 0.95, ly - 1.20, ly + 1.20,
            0.62 + z_offset_mm, 0.72 + z_offset_mm,
            m_phosphor_on if idx in lit_led_indices else m_phosphor_off,
        )
        objs.extend([body, die])

    # 3. Horizontal Seeed XIAO on Bottom (-Z)
    xb = xiao_spec["xiao_module"]["pcb_bbox_mm"]
    # XIAO 1.6mm PCB slab
    objs.append(
        build_box(
            "XIAO_PCB_Body",
            xb["x_min"], xb["x_max"], xb["y_min"], xb["y_max"],
            -3.22 + z_offset_mm, -1.62 + z_offset_mm, m_xiao_pcb, bevel_mm=0.15
        )
    )
    # XIAO RF shield can (metal)
    objs.append(
        build_box(
            "XIAO_RF_Shield",
            -7.2, 4.2, -7.2, 2.2,
            -5.60 + z_offset_mm, -3.22 + z_offset_mm, m_metal, bevel_mm=0.15
        )
    )
    # XIAO protruding USB-C metal receptacle shell (X in [5.90, 13.88], Y in [-7.0, +2.0], Z in [-6.5, -2.8])
    sb = xiao_spec["usb_c_port"]["shell_bbox_mm"]
    objs.append(
        build_box(
            "XIAO_USBC_Shell",
            sb["x_min"], sb["x_max"], sb["y_min"], sb["y_max"],
            sb["z_min"] + z_offset_mm, sb["z_max"] + z_offset_mm, m_metal, bevel_mm=0.35
        )
    )
    # 14 gold castellated pads (2 rows of 7 along Y=-11.4 and Y=+6.4)
    for row_y in (-11.35, +6.35):
        for k in range(7):
            px = -5.62 + k * 2.54
            objs.append(
                build_box(
                    f"XIAO_Pad_{row_y:.0f}_{k}",
                    px - 0.75, px + 0.75, row_y - 0.9, row_y + 0.9,
                    -2.10 + z_offset_mm, -1.61 + z_offset_mm, m_gold
                )
            )

    # 4. TM5020A SSOP-24 Driver IC at (0.0, +13.0)
    tb = xiao_spec["tm5020a_placement"]["bbox_mm"]
    objs.append(
        build_box(
            "TM5020A_IC",
            tb["x_min"], tb["x_max"], tb["y_min"] + 0.6, tb["y_max"] - 0.6,
            tb["z_min"] + z_offset_mm, tb["z_max"] - 0.02 + z_offset_mm, m_ic, bevel_mm=0.12
        )
    )
    # Flanking passives (R1/R2/C1/C2/C3)
    for px, py in [(-7.5, 11.5), (-7.5, 10.0), (-5.8, 12.2), (6.5, 11.8), (6.5, 10.0)]:
        objs.append(
            build_box(
                f"SMD_{px:.1f}_{py:.1f}",
                px - 0.8, px + 0.8, py - 0.45, py + 0.45,
                -2.35 + z_offset_mm, -1.62 + z_offset_mm, m_gold
            )
        )
    return objs


def build_m2_hardware(
    z_l1_rear: float = -10.4,
    z_l4_rear: float = 47.4,
    z_screw_offset: float = 0.0,
    z_insert_offset: float = 0.0,
) -> Tuple[List[bpy.types.Object], List[bpy.types.Object]]:
    m_steel = mat_principled("StainlessM2", (0.78, 0.80, 0.83), roughness=0.22, metallic=0.96)
    m_brass = mat_principled("BrassInsert", (0.85, 0.64, 0.22), roughness=0.28, metallic=0.94)
    coords = [(-10.3, -16.8), (10.3, -16.8), (-10.3, 16.8), (10.3, 16.8)]
    screws, inserts = [], []
    for i, (bx, by) in enumerate(coords):
        # M2 SHCS head + shank
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=24,
            radius1=1.9 * MM, radius2=1.9 * MM, depth=2.0 * MM,
            matrix=Matrix.Translation((bx * MM, by * MM, (z_l1_rear + 1.15 + z_screw_offset) * MM)),
        )
        shank_len = (z_l4_rear + 3.6) - (z_l1_rear + 2.15)
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=20,
            radius1=0.98 * MM, radius2=0.98 * MM, depth=shank_len * MM,
            matrix=Matrix.Translation((bx * MM, by * MM, (z_l1_rear + 2.15 + shank_len / 2.0 + z_screw_offset) * MM)),
        )
        me = bpy.data.meshes.new(f"M2_Screw_{i}")
        bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        so = bpy.data.objects.new(f"M2_Screw_{i}", me)
        bpy.context.collection.objects.link(so)
        so.data.materials.append(m_steel)
        screws.append(so)

        # Brass heat-set insert
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=24,
            radius1=1.55 * MM, radius2=1.55 * MM, depth=4.0 * MM,
            matrix=Matrix.Translation((bx * MM, by * MM, (z_l4_rear + 2.05 + z_insert_offset) * MM)),
        )
        me_i = bpy.data.meshes.new(f"M2_Insert_{i}")
        bm.to_mesh(me_i); bm.free()
        me_i.polygons.foreach_set("use_smooth", [True] * len(me_i.polygons))
        io = bpy.data.objects.new(f"M2_Insert_{i}", me_i)
        bpy.context.collection.objects.link(io)
        io.data.materials.append(m_brass)
        inserts.append(io)
    return screws, inserts


# ---------------------------------------------------------------------------
# Render 1: Studio Exploded View (1920x1200) + Precision Callout Overlay
# ---------------------------------------------------------------------------
def render_exploded_view() -> Path:
    t0 = time.time()
    scene = reset_scene()
    configure_cycles_gpu(scene, samples=192, width=1920, height=1200)
    set_world_color(scene, (0.86, 0.88, 0.91), strength=0.48)

    # Realistic matte dark charcoal-black PETG shaders contrasting cleanly against light-gray studio backdrop
    m_petg_dark = mat_principled("PETG_Charcoal", (0.050, 0.053, 0.059), roughness=0.60, specular=0.35, coat=0.0)
    m_petg_baffle = mat_principled("PETG_Baffle", (0.028, 0.030, 0.035), roughness=0.68, specular=0.28, coat=0.0)
    m_petg_accent = mat_principled("PETG_Slate", (0.075, 0.080, 0.090), roughness=0.54, specular=0.38, coat=0.0)
    m_resin_clear = mat_optical_glass("SLA_8001_Clear", ior=1.512, tint=(0.86, 0.96, 1.0))
    m_glass_main = mat_optical_glass("NBK7_Main", ior=1.5168, tint=(0.88, 0.97, 0.99))
    m_screen_frost = mat_principled("FrostedAcrylic", (0.88, 0.92, 0.96), roughness=0.28, transmission=0.78, ior=1.49)
    m_film = mat_film_mask("FilmBacklit", backlit_display=True)

    # Tight, non-overlapping exploded Z offsets along optical axis (total span ~239 mm -> ~12% horizontal margin!)
    dz = {
        "screws": -74.0,
        "l1_xiao": -64.0,
        "pcb": -45.0,
        "l2_baffle": -33.0,
        "film": -22.0,
        "clamp": -12.0,
        "l3_front_baffle": -4.0,
        "l3_mono_lens": +6.0,
        "l3_cover": +16.0,
        "l3_barrel": +38.0,
        "main_lens": +68.0,
        "main_ret": +76.0,
        "scr_ret": +67.0,
        "screen": +75.0,
        "l4_bezel": +90.0,
        "inserts": +104.0,
    }

    screws, inserts = build_m2_hardware(z_screw_offset=dz["screws"], z_insert_offset=dz["inserts"])
    l1 = import_stl(STL_DIR / "layer1_pcb_carrier_xiao.stl", "L1_XIAO", m_petg_dark, z_offset_mm=dz["l1_xiao"])
    pcba = build_variant3_xiao_pcba(z_offset_mm=dz["pcb"], lit_led_indices=(4,))
    l2 = import_stl(STL_DIR / "layer2_approach_a_honeycomb_baffle.stl", "L2_Baffle", m_petg_baffle, z_offset_mm=dz["l2_baffle"])
    film = build_film_mask_plane("FilmMask", m_film, z_mm=12.0 + dz["film"])
    clamp = import_stl(STL_DIR / "layer2_approach_a_film_clamp.stl", "L2_Clamp", m_petg_accent, z_offset_mm=dz["clamp"])
    l3_fb = import_stl(STL_DIR / "layer3_approach_a_front_baffle_monolithic.stl", "L3_FrontBaffle", m_petg_baffle, z_offset_mm=dz["l3_front_baffle"])
    l3_ml = import_stl(STL_DIR / "layer3_approach_a_monolithic_lenslet_array.stl", "L3_MonoLenslet", m_resin_clear, smooth_angle_deg=18.0, z_offset_mm=dz["l3_mono_lens"])
    l3_cv = import_stl(STL_DIR / "layer3_approach_a_lenslet_cover.stl", "L3_Cover", m_petg_accent, z_offset_mm=dz["l3_cover"])
    l3_br = import_stl(STL_DIR / "layer3_approach_a_barrel.stl", "L3_Barrel", m_petg_dark, z_offset_mm=dz["l3_barrel"])
    main_l = build_analytical_main_lens("MainLens", m_glass_main, z_offset_mm=dz["main_lens"])
    main_r = import_stl(STL_DIR / "layer3_approach_a_main_retainer.stl", "L3_MainRet", m_petg_accent, z_offset_mm=dz["main_ret"])
    scr_r = import_stl(STL_DIR / "layer4_approach_a_screen_retainer.stl", "L4_ScrRet", m_petg_accent, z_offset_mm=dz["scr_ret"])
    screen = build_box("FrostedScreen", -11.2, 11.2, -14.7, 14.7, 50.0 + dz["screen"], 51.8 + dz["screen"], m_screen_frost, bevel_mm=0.15)
    l4 = import_stl(STL_DIR / "layer4_approach_a_front_bezel.stl", "L4_Bezel", m_petg_dark, z_offset_mm=dz["l4_bezel"])

    rot_mat = Matrix(((0.0, 0.0, 1.0, 0.0), (-1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    all_parts = [l1, l2, film, clamp, l3_fb, l3_ml, l3_cv, l3_br, main_l, main_r, scr_r, screen, l4] + pcba + screws + inserts
    pivot = bpy.data.objects.new("ExplodedRoot", None)
    bpy.context.collection.objects.link(pivot)
    for o in all_parts:
        o.parent = pivot
    pivot.matrix_world = rot_mat

    # Seamless infinite-horizon studio floor + brighter ambient match so no dark edge band appears at top
    set_world_color(scene, (0.88, 0.90, 0.92), strength=0.62)
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.036, 0.0, -0.027))
    floor = bpy.context.active_object
    floor.data.materials.append(mat_principled("StudioFloor", (0.85, 0.87, 0.90), roughness=0.76, specular=0.04))

    # Calibrated 3-point + top rim studio lighting for SI millimeter scale (crisp matte charcoal PETG!)
    center = (0.036, 0.0, 0.0)
    add_area_light("KeyLight", (0.14, -0.36, 0.28), center, energy=1.45, size=0.36, size_y=0.22, color=(1.0, 0.98, 0.95))
    add_area_light("RimLight", (-0.14, 0.28, 0.24), center, energy=1.7, size=0.42, size_y=0.18, color=(0.84, 0.92, 1.0))
    add_area_light("FillFront", (0.30, -0.28, 0.06), center, energy=0.55, size=0.30, size_y=0.20, color=(0.95, 0.97, 1.0))
    add_area_light("TopEdge", (0.04, -0.02, 0.34), center, energy=0.75, size=0.50, size_y=0.14, color=(1.0, 1.0, 1.0))

    # Framed to fit ALL parts from M2 Screws & Layer 1 XIAO (+X USB-C!) on far left to Layer 4 Bezel & Inserts on far right!
    cam = add_camera(
        "ExplodedCam",
        location=(0.095, -0.505, 0.112),
        target=(0.036, 0.0, -0.005),
        lens_mm=54.0,
        up_axis="Z",
    )
    # CRITICAL: update view layer AFTER placing camera so world_to_camera_view uses the true camera transform!
    bpy.context.view_layer.update()

    # Log projected 2D screen bounds of all exploded parts to guarantee zero cropping
    us, vs = [], []
    for o in all_parts:
        for corner in o.bound_box:
            co = world_to_camera_view(scene, cam, o.matrix_world @ Vector(corner))
            us.append(co.x)
            vs.append(1.0 - co.y)
    print(f"[exploded] Projected 2D bounds: u=[{min(us):.3f}, {max(us):.3f}], v_top=[{min(vs):.3f}, {max(vs):.3f}]")

    # (num, label, (x_mod, top_y_mod, z_mod)) — exact top edge of each physical part so leader dots land precisely!
    callout_items = [
        (1, "Layer 1 XIAO Carrier (+X USB-C)", Vector((0.0, 21.5 * MM, (-4.5 + dz["l1_xiao"]) * MM))),
        (2, "AIO_XIAO_TypeC PCB + XIAO + 12 LEDs", Vector((0.0, 19.2 * MM, (-1.0 + dz["pcb"]) * MM))),
        (3, "Layer 2 Honeycomb Baffle", Vector((0.0, 21.5 * MM, (6.5 + dz["l2_baffle"]) * MM))),
        (4, "Reticle Film (mask_artwork_a)", Vector((0.0, 14.8 * MM, (12.0 + dz["film"]) * MM))),
        (5, "L3 Monolithic Front Baffle", Vector((0.0, 18.8 * MM, (18.5 + dz["l3_front_baffle"]) * MM))),
        (6, "L3 Clear-Resin 3×4 Lenslet Plate", Vector((0.0, 18.8 * MM, (23.5 + dz["l3_mono_lens"]) * MM))),
        (7, "L3 12-Hole Retaining Cover", Vector((0.0, 18.8 * MM, (24.3 + dz["l3_cover"]) * MM))),
        (8, "L3 Optical Barrel", Vector((0.0, 21.5 * MM, (30.0 + dz["l3_barrel"]) * MM))),
        (9, "Ø20 f=50 N-BK7 Main Lens", Vector((0.0, 10.2 * MM, (28.5 + dz["main_lens"]) * MM))),
        (10, "Frosted Rear-Proj Screen", Vector((0.0, 15.0 * MM, (51.0 + dz["screen"]) * MM))),
        (11, "Layer 4 Front Bezel + M2 Inserts", Vector((0.0, 21.5 * MM, (51.5 + dz["l4_bezel"]) * MM))),
    ]
    projected_badges = []
    for num, label, top_mod in callout_items:
        w_pt = rot_mat @ top_mod
        co_2d = world_to_camera_view(scene, cam, w_pt)
        projected_badges.append((num, label, float(co_2d.x), float(1.0 - co_2d.y)))

    raw_path = RENDER_DIR / "_tmp_exploded_raw.png"
    out_path = RENDER_DIR / "blender_exploded_view.png"
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(raw_path)
    bpy.ops.render.render(write_still=True)

    meta_path = RENDER_DIR / "_tmp_exploded_meta.json"
    meta_path.write_text(json.dumps(projected_badges, indent=2), encoding="utf-8")
    print(f"[exploded] Rendered raw Cycles PNG in {time.time() - t0:.1f}s -> {raw_path}")
    return out_path


# ---------------------------------------------------------------------------
# Render 2: Longitudinal Cutaway Section (1600x1100)
# ---------------------------------------------------------------------------
def _apply_cutaway_box(
    obj: bpy.types.Object, cutter: bpy.types.Object
) -> None:
    mod = obj.modifiers.new("Cutaway", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter


def render_cutaway_section() -> Path:
    t0 = time.time()
    scene = reset_scene()
    configure_cycles_gpu(scene, samples=224, width=1600, height=1100)
    set_world_color(scene, (0.86, 0.88, 0.91), strength=0.45)

    # Realistic matte charcoal-black exterior (~0.055) + medium-gray cutaway cross-section (~0.24)
    m_petg_dark = mat_principled("PETG_Charcoal", (0.052, 0.055, 0.062), roughness=0.60, specular=0.35, coat=0.0)
    m_petg_baffle = mat_principled("PETG_Baffle", (0.026, 0.028, 0.033), roughness=0.68, specular=0.25, coat=0.0)
    m_petg_accent = mat_principled("PETG_Slate", (0.078, 0.084, 0.094), roughness=0.54, specular=0.38, coat=0.0)
    m_cut_face = mat_principled("CutSectionGray", (0.24, 0.255, 0.28), roughness=0.52, specular=0.30, coat=0.0)
    m_resin_clear = mat_optical_glass("SLA_8001_Clear", ior=1.512, tint=(0.86, 0.96, 1.0))
    m_glass_main = mat_optical_glass("NBK7_Main", ior=1.5168, tint=(0.88, 0.97, 0.99))
    m_screen_frost = mat_principled("FrostedAcrylic", (0.90, 0.93, 0.96), roughness=0.28, transmission=0.80, ior=1.49)
    m_film = mat_film_mask("FilmBacklit", backlit_display=True)

    # Import all assembled Variant 3 XIAO + Monolithic Resin A2 parts at exact nominal coordinates!
    l1 = import_stl(STL_DIR / "layer1_pcb_carrier_xiao.stl", "L1_XIAO", m_petg_dark)
    pcba = build_variant3_xiao_pcba(z_offset_mm=0.0, lit_led_indices=(4,))
    l2 = import_stl(STL_DIR / "layer2_approach_a_honeycomb_baffle.stl", "L2_Baffle", m_petg_baffle)
    film = build_film_mask_plane("FilmMask", m_film, z_mm=12.0)
    clamp = import_stl(STL_DIR / "layer2_approach_a_film_clamp.stl", "L2_Clamp", m_petg_accent)
    l3_fb = import_stl(STL_DIR / "layer3_approach_a_front_baffle_monolithic.stl", "L3_FrontBaffle", m_petg_baffle)
    l3_ml = import_stl(STL_DIR / "layer3_approach_a_monolithic_lenslet_array.stl", "L3_MonoLenslet", m_resin_clear, smooth_angle_deg=18.0)
    l3_cv = import_stl(STL_DIR / "layer3_approach_a_lenslet_cover.stl", "L3_Cover", m_petg_accent)
    l3_br = import_stl(STL_DIR / "layer3_approach_a_barrel.stl", "L3_Barrel", m_petg_dark)
    main_l = build_analytical_main_lens("MainLens", m_glass_main)
    main_r = import_stl(STL_DIR / "layer3_approach_a_main_retainer.stl", "L3_MainRet", m_petg_accent)
    scr_r = import_stl(STL_DIR / "layer4_approach_a_screen_retainer.stl", "L4_ScrRet", m_petg_accent)
    screen = build_box("FrostedScreen", -11.2, 11.2, -14.7, 14.7, 50.0, 51.8, m_screen_frost, bevel_mm=0.1)
    l4 = import_stl(STL_DIR / "layer4_approach_a_front_bezel.stl", "L4_Bezel", m_petg_dark)
    screws, inserts = build_m2_hardware()

    # Slice away the -X half (X < -0.15 mm) on opaque housing/baffles/retainers/screen!
    # Keep +X wall (with right-side USB-C cutout!), XIAO module, PCB, Monolithic Resin Lenslet,
    # and Ø20 f=50 Main Lens completely intact so you see BOTH the cutaway darkbox AND the full gleaming lenses + USB-C port!
    cutter = build_box("CutterBox", -30.0, -0.15, -30.0, 30.0, -20.0, 70.0, m_cut_face)
    cutter.hide_render = True
    cutter.hide_viewport = True

    cut_targets = [l1, l2, clamp, l3_fb, l3_cv, l3_br, main_r, scr_r, screen, l4]
    for obj in cut_targets:
        obj.data.materials.append(m_cut_face)
        _apply_cutaway_box(obj, cutter)
    # Remove the -X side M2 screws/inserts cleanly (indices 0 and 2 are at X=-10.3)
    for idx in (0, 2):
        screws[idx].hide_render = True
        inserts[idx].hide_render = True

    # Subtle glowing translucent amber ray-cone guide from center channel '4' (0, +3.25) -> dome (0, +2.573) -> main lens -> screen (0,0)
    m_ray = bpy.data.materials.new("OpticalRayGlow")
    nt = m_ray.node_tree; nt.nodes.clear()
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.62, 0.14, 1.0)
    em.inputs["Strength"].default_value = 2.6
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs["Fac"].default_value = 0.20
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
    nt.links.new(em.outputs["Emission"], mx.inputs[2])
    nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])

    # Build 3 connected translucent ray-cone frustums: film(0,3.25,12)->lenslet(0,2.57,23.8)->main(0,2.37,28.5)->screen(0,0,50)
    ray_pts = [
        (0.0, 3.25, 12.0, 1.2),
        (0.0, 2.573, 23.83, 1.65),
        (0.0, 2.37, 28.5, 4.2),
        (0.0, 0.0, 49.9, 5.1),
    ]
    bm = bmesh.new()
    rings = []
    for x, y, z, rad in ray_pts:
        ring = [bm.verts.new(((x + rad * math.cos(2 * math.pi * k / 32)) * MM, (y + rad * math.sin(2 * math.pi * k / 32)) * MM, z * MM)) for k in range(32)]
        rings.append(ring)
    for s in range(len(rings) - 1):
        for k in range(32):
            k2 = (k + 1) % 32
            bm.faces.new((rings[s][k], rings[s][k2], rings[s + 1][k2], rings[s + 1][k]))
    me_r = bpy.data.meshes.new("OpticalRayCone")
    bm.to_mesh(me_r); bm.free()
    me_r.polygons.foreach_set("use_smooth", [True] * len(me_r.polygons))
    ray_obj = bpy.data.objects.new("OpticalRayCone", me_r)
    bpy.context.collection.objects.link(ray_obj)
    ray_obj.data.materials.append(m_ray)

    # Rotate module so optical Z runs horizontally left-to-right (+X_world), module upright (+Y_mod -> +Z_world),
    # and the SLICED -X face points directly toward the camera (-Y_world)!
    # Mapping: (x, y, z)_mod -> (z, +x, y)_world? Check det: [[0,0,1],[1,0,0],[0,1,0]] -> det = +1!!
    # Let's check:
    #   +Z_mod (rear->front) -> +X_world (left to right!)
    #   +X_mod (+X wall w/ USB-C) -> +Y_world (far wall, so we look right INTO the sliced -X side toward the +X USB-C wall!)
    #   +Y_mod (up) -> +Z_world (up!)
    rot_mat = Matrix(((0.0, 0.0, 1.0, 0.0), (1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    all_objs = [l1, l2, film, clamp, l3_fb, l3_ml, l3_cv, l3_br, main_l, main_r, scr_r, screen, l4, cutter, ray_obj] + pcba + screws + inserts
    pivot = bpy.data.objects.new("CutawayRoot", None)
    bpy.context.collection.objects.link(pivot)
    for o in all_objs:
        o.parent = pivot
    pivot.matrix_world = rot_mat
    bpy.context.view_layer.update()

    # Seamless infinite-horizon light-gray studio floor
    set_world_color(scene, (0.88, 0.90, 0.92), strength=0.60)
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.023, 0.0, -0.0225))
    floor = bpy.context.active_object
    floor.data.materials.append(mat_principled("StudioFloor", (0.85, 0.87, 0.90), roughness=0.76, specular=0.04))

    # Calibrated studio lighting for SI millimeter scale (rich matte charcoal housing + crisp medium-gray cut face!)
    center = (0.021, 0.002, 0.0)
    add_area_light("KeyLight", (0.08, -0.22, 0.18), center, energy=0.65, size=0.18, size_y=0.14, color=(1.0, 0.98, 0.95))
    add_area_light("RimLight", (-0.09, 0.18, 0.16), center, energy=0.95, size=0.22, size_y=0.12, color=(0.82, 0.91, 1.0))
    add_area_light("InsideFill", (0.025, -0.20, -0.01), center, energy=0.30, size=0.14, size_y=0.08, color=(1.0, 0.97, 0.92))

    add_camera(
        "CutawayCam",
        location=(0.056, -0.168, 0.042),
        target=(0.021, 0.002, -0.001),
        lens_mm=60.0,
        up_axis="Z",
    )

    out_path = RENDER_DIR / "blender_cutaway_section.png"
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"[cutaway] Rendered Cycles cutaway in {time.time() - t0:.1f}s -> {out_path}")
    return out_path


# ---------------------------------------------------------------------------
# Render 3: GENUINE Cycles Physical Optical Projection Simulation (3-panel)
# ---------------------------------------------------------------------------
def _render_single_optical_panel(
    out_file: Path,
    channels_and_strengths: List[Tuple[int, float]],
    samples: int = 512,
    width: int = 480,
    height: int = 640,
) -> None:
    """
    Build the exact sealed Approach A2 + Monolithic Clear-Resin SLA 3x4 Lenslet darkbox
    and run GENUINE Blender Cycles CPU+OpenPGL Path Guiding through both real refractive lenses!
    """
    opt_data = json.loads(OPT_JSON.read_text(encoding="utf-8"))
    scene = reset_scene()
    configure_cycles_path_guiding(scene, samples=samples, width=width, height=height, training_samples=48)
    set_world_color(scene, (0.008, 0.010, 0.014), strength=0.35)

    m_blk = mat_optical_black("OpticalBlack")
    m_bezel = mat_principled("BezelDark", (0.035, 0.038, 0.044), roughness=0.45, specular=0.45)
    m_resin = mat_optical_glass("SLA_8001_Optics", ior=1.512, tint=(0.996, 0.998, 1.0))
    m_main = mat_optical_glass("NBK7_Optics", ior=1.5168, tint=(0.996, 0.998, 1.0))

    # Full sealed darkbox (real STLs!)
    for fn in [
        "layer1_pcb_carrier_xiao.stl",
        "layer2_approach_a_honeycomb_baffle.stl",
        "layer2_approach_a_film_clamp.stl",
        "layer3_approach_a_front_baffle_monolithic.stl",
        "layer3_approach_a_lenslet_cover.stl",
        "layer3_approach_a_barrel.stl",
        "layer3_approach_a_main_retainer.stl",
        "layer4_approach_a_screen_retainer.stl",
    ]:
        import_stl(STL_DIR / fn, fn.replace(".stl", ""), m_blk)

    import_stl(STL_DIR / "layer4_approach_a_front_bezel.stl", "L4_Bezel", m_bezel)

    # Real refractive monolithic clear-resin 3x4 lenslet plate (IOR=1.512) + Ø20 f=50 N-BK7 main lens (IOR=1.5168)
    import_stl(STL_DIR / "layer3_approach_a_monolithic_lenslet_array.stl", "MonolithicLenslet", m_resin, smooth_angle_deg=18.0)
    build_analytical_main_lens("MainObjective", m_main)

    # Real alpha-cutout phototypesetting film mask at Z = 12.0 mm
    build_film_mask_plane("FilmMask", mat_film_mask("PhysicalFilm", backlit_display=False), z_mm=12.0)

    # Energize specified channel LED(s) at 2700K behind the film inside their honeycomb cell(s)!
    for cid, strength in channels_and_strengths:
        ch = opt_data["channels"][cid]
        cx, cy = float(ch["x"]), float(ch["y"])
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(cx * MM, cy * MM, 11.55 * MM))
        em_plane = bpy.context.active_object
        em_plane.name = f"LED_Ch{cid}"
        em_plane.scale = (5.4 * MM, 5.4 * MM, 1.0)
        em_plane.data.materials.append(mat_emission(f"LED_2700K_{cid}", (1.0, 0.56, 0.18), strength))

    # Real translucent frosted projection screen at Z = 50.0 mm
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, 50.0 * MM))
    scr = bpy.context.active_object
    scr.name = "FrostedScreen"
    scr.scale = (22.4 * MM, 29.4 * MM, 1.0)
    scr.data.materials.append(mat_frosted_projection_screen("FrostedDiffuser", add_subtle_gloss=False))

    # Very subtle grazing rim light on the outer front bezel ONLY (does not wash out screen contrast!)
    add_area_light("BezelRim", (0.045, 0.055, 0.095), (0.0, 0.0, 0.055), energy=0.055, size=0.05, color=(0.75, 0.85, 1.0))

    # Orthographic front camera framing the entire front bezel + frosted screen
    add_camera("FrontCam", location=(0.0, 0.0, 0.14), target=(0.0, 0.0, 0.05), ortho_scale=0.045, up_axis="Y")

    scene.render.filepath = str(out_file)
    bpy.ops.render.render(write_still=True)


def render_optical_projection_sim() -> Path:
    t0 = time.time()
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    panels = [
        ("_tmp_opt_ch4.png", [(4, 340.0)]),                  # Center channel '4' (0.0, +3.25)
        ("_tmp_opt_ch0.png", [(0, 420.0)]),                  # Extreme corner channel '0' (-6.5, +9.75)
        ("_tmp_opt_xfade.png", [(4, 210.0), (0, 240.0)]),    # Live 2-channel tungsten cross-fade '4' + '0'
    ]
    for fn, chs in panels:
        tp = time.time()
        _render_single_optical_panel(RENDER_DIR / fn, chs, samples=512, width=480, height=640)
        print(f"[optical] Rendered {fn} (512 spp Path Guiding) in {time.time() - tp:.1f}s")
    print(f"[optical] All 3 genuine Cycles optical panels finished in {time.time() - t0:.1f}s")
    return RENDER_DIR / "blender_optical_projection_sim.png"


# ---------------------------------------------------------------------------
# Render 4: Assembled Hero Product Shot (1600x1000) with USB-C Cable & Live Cycles Projection!
# ---------------------------------------------------------------------------
def build_usbc_cable_assembly() -> List[bpy.types.Object]:
    """
    Build a realistic molded 12.0 x 6.5 mm USB-C plug seated flush into the right-side (+X)
    cutout of layer1_pcb_carrier_xiao (at Y=-2.5, Z=-4.65, X>=13.90 mm) + smooth curved braided cable.
    """
    m_boot = mat_principled("USBC_Overmold", (0.04, 0.042, 0.048), roughness=0.48, specular=0.45)
    m_metal = mat_principled("USBC_Collar", (0.75, 0.77, 0.80), roughness=0.22, metallic=0.95)
    m_cable = mat_principled("BraidedCable", (0.032, 0.034, 0.040), roughness=0.65, specular=0.30)

    objs: List[bpy.types.Object] = []
    # Overmold body: 12.0 mm (Y in [-8.5, +3.5]) x 6.5 mm (Z in [-7.9, -1.4]) x 14.5 mm long (X in [14.0, 28.5])
    objs.append(build_box("USBC_PlugBody", 14.0, 28.5, -8.5, 3.5, -7.9, -1.4, m_boot, bevel_mm=1.6))
    # Strain relief collar (X in [28.2, 35.5])
    objs.append(build_box("USBC_StrainRelief", 28.2, 35.5, -5.8, 0.8, -6.7, -2.6, m_boot, bevel_mm=1.2))
    # Decorative brushed-metal accent ring around boot
    objs.append(build_box("USBC_AccentRing", 15.2, 17.0, -8.65, 3.65, -8.05, -1.25, m_metal, bevel_mm=0.4))

    # Smooth Bezier cable curving gracefully out (+X), down to desk (-Y=-19.0), and away toward rear (-Z)
    curve_data = bpy.data.curves.new("USBC_CableCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 2.0 * MM  # Ø4.0 mm braided USB-C cable
    curve_data.bevel_resolution = 8
    curve_data.resolution_u = 24
    spline = curve_data.splines.new("BEZIER")
    pts = [
        (35.0, -2.5, -4.65),
        (56.0, -10.0, -6.0),
        (82.0, -19.25, -24.0),
        (115.0, -19.25, -70.0),
    ]
    spline.bezier_points.add(len(pts) - 1)
    for bp, p in zip(spline.bezier_points, pts):
        bp.co = Vector((p[0] * MM, p[1] * MM, p[2] * MM))
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    cable_obj = bpy.data.objects.new("USBC_Cable", curve_data)
    bpy.context.collection.objects.link(cable_obj)
    cable_obj.data.materials.append(m_cable)
    objs.append(cable_obj)
    return objs


def build_hero_projected_screen(
    name: str,
    opt_png_path: Path,
    z_mm: float = 50.0,
    emission_strength: float = 5.5,
) -> bpy.types.Object:
    """
    Build the 22.4 x 29.4 mm frosted rear-projection screen textured with our genuine Cycles
    CPU+OpenPGL physical refractive projection (_tmp_opt_ch4.png), mapped 1:1 to exact optical aperture UVs!
    """
    # _tmp_opt_ch4.png was rendered at 480x640 with ortho_scale=0.045m (45.0mm tall x 33.75mm wide)
    u0, u1 = 0.5 - (11.2 / 33.75), 0.5 + (11.2 / 33.75)
    v0, v1 = 0.5 - (14.7 / 45.0), 0.5 + (14.7 / 45.0)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    hx, hy, zf = 11.2 * MM, 14.7 * MM, z_mm * MM
    vs = [
        bm.verts.new((-hx, -hy, zf)),
        bm.verts.new((+hx, -hy, zf)),
        bm.verts.new((+hx, +hy, zf)),
        bm.verts.new((-hx, +hy, zf)),
    ]
    f = bm.faces.new(vs)
    for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)

    m = bpy.data.materials.new("HeroProjectedScreenMat")
    nt = m.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(opt_png_path))
    tex.image.colorspace_settings.name = "sRGB"

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.018, 0.020, 0.024, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Specular IOR Level"].default_value = 0.45
    bsdf.inputs["Coat Weight"].default_value = 0.18
    bsdf.inputs["Coat Roughness"].default_value = 0.12
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    obj.data.materials.append(m)
    return obj


def render_assembled_hero() -> Path:
    t0 = time.time()
    scene = reset_scene()
    # Fast, crisp Metal GPU Cycles using our already-verified genuine Cycles refractive projection (_tmp_opt_ch4.png)!
    configure_cycles_gpu(scene, samples=256, width=1600, height=1000)
    set_world_color(scene, (0.016, 0.020, 0.028), strength=0.35)

    m_housing = mat_principled("PETG_HeroBlack", (0.050, 0.053, 0.059), roughness=0.54, specular=0.38, coat=0.04)
    m_bezel = mat_principled("PETG_HeroBezel", (0.044, 0.047, 0.053), roughness=0.50, specular=0.40, coat=0.05)
    m_opt_blk = mat_optical_black("InteriorOpticalBlack")

    # Exterior housing parts (tactile matte charcoal-black PETG) + interior retainers
    ext_parts = [
        import_stl(STL_DIR / "layer1_pcb_carrier_xiao.stl", "L1_XIAO", m_housing),
        import_stl(STL_DIR / "layer2_approach_a_honeycomb_baffle.stl", "L2_Baffle", m_housing),
        import_stl(STL_DIR / "layer3_approach_a_barrel.stl", "L3_Barrel", m_housing),
        import_stl(STL_DIR / "layer4_approach_a_front_bezel.stl", "L4_Bezel", m_bezel),
    ]
    int_parts = [
        import_stl(STL_DIR / "layer4_approach_a_screen_retainer.stl", "L4_ScrRet", m_opt_blk),
    ]
    screws, inserts = build_m2_hardware()
    cable_parts = build_usbc_cable_assembly()

    # Frosted front viewing screen glowing with the genuine Cycles-projected warm 2700K '4' (_tmp_opt_ch4.png)
    opt_ch4_path = RENDER_DIR / "_tmp_opt_ch4.png"
    if not opt_ch4_path.exists():
        _render_single_optical_panel(opt_ch4_path, [(4, 340.0)], samples=512, width=480, height=640)
    scr = build_hero_projected_screen("HeroFrostedScreen", opt_ch4_path, z_mm=50.15, emission_strength=6.0)

    # Stand module upright on desk: module bottom Y=-21.25 mm -> world Z=0!
    rot_hero = Matrix((
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 0.0, -1.0, 0.0),
        (0.0, 1.0, 0.0, 21.25 * MM),
        (0.0, 0.0, 0.0, 1.0),
    ))
    pivot = bpy.data.objects.new("HeroRoot", None)
    bpy.context.collection.objects.link(pivot)
    for o in ext_parts + int_parts + screws + inserts + cable_parts + [scr]:
        o.parent = pivot
    pivot.matrix_world = rot_hero
    bpy.context.view_layer.update()

    # Rich dark matte walnut desk surface at Z_world = 0.0
    bpy.ops.mesh.primitive_plane_add(size=1.8, location=(0.0, 0.0, 0.0))
    desk = bpy.context.active_object
    desk.name = "WalnutDesk"
    desk.data.materials.append(mat_walnut_desk("WalnutDeskMat"))

    # Moody atmospheric desk lighting (calibrated for SI millimeter scale: rich dark walnut wood grain,
    # crisp matte charcoal-black PETG edges & right-side USB-C cable, glowing 2700K '4' on frosted screen!)
    target = (0.012, -0.020, 0.022)
    add_area_light("CoolRimLeft", (-0.16, -0.05, 0.14), target, energy=0.55, size=0.14, size_y=0.09, color=(0.74, 0.85, 1.0))
    add_area_light("WarmSideRight", (0.20, -0.10, 0.12), (0.026, 0.002, 0.018), energy=0.50, size=0.12, size_y=0.08, color=(1.0, 0.88, 0.74))
    add_area_light("BackEdgeLight", (-0.02, 0.16, 0.13), (0.0, -0.01, 0.032), energy=0.55, size=0.16, size_y=0.07, color=(0.82, 0.90, 1.0))
    add_area_light("FrontSoftFill", (-0.05, -0.24, 0.09), (0.0, -0.050, 0.022), energy=0.18, size=0.16, size_y=0.10, color=(0.94, 0.96, 1.0))

    # Hero 3/4 front-right product camera with generous framing showing the ENTIRE module,
    # glowing warm 2700K '4' front screen, AND right-side USB-C plug + curved braided cable on walnut desk!
    cam = add_camera(
        "HeroCam",
        location=(0.112, -0.232, 0.074),
        target=(0.014, -0.020, 0.021),
        lens_mm=56.0,
        up_axis="Z",
    )
    # Crisp product photography depth of field (both front screen and right-side USB-C plug tack-sharp!)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (Vector((0.112, -0.232, 0.074)) - Vector((0.012, -0.028, 0.021))).length
    cam.data.dof.aperture_fstop = 11.0

    out_path = RENDER_DIR / "blender_assembled_hero.png"
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"[hero] Rendered Cycles hero shot (256 spp GPU Metal) in {time.time() - t0:.1f}s -> {out_path}")
    return out_path


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", choices=["exploded", "cutaway", "optical", "hero", "all"], default="all")
    args = parser.parse_args(argv)

    if args.render in ("exploded", "all"):
        render_exploded_view()
    if args.render in ("cutaway", "all"):
        render_cutaway_section()
    if args.render in ("optical", "all"):
        render_optical_projection_sim()
    if args.render in ("hero", "all"):
        render_assembled_hero()


if __name__ == "__main__":
    main()
