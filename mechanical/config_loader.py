"""
Parametric configuration loader for the IEE 1819-B replica mechanical CAD.

Reads synchronized interface JSON files produced by:
  - hardware/pcb_mechanical_interface.json
  - optics/approach_a/optical_interface.json
  - optics/approach_b/optical_interface.json

Falls back cleanly to baseline specs during initial skeleton development,
and explicitly records whether synchronized JSONs were loaded.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MECHANICAL_DIR = PROJECT_ROOT / "mechanical"
PCB_JSON_PATH = PROJECT_ROOT / "hardware" / "pcb_mechanical_interface.json"
XIAO_JSON_PATH = PROJECT_ROOT / "hardware" / "pcb_xiao_mechanical_interface.json"
OPTICS_A_JSON_PATH = PROJECT_ROOT / "optics" / "approach_a" / "optical_interface.json"
OPTICS_B_JSON_PATH = PROJECT_ROOT / "optics" / "approach_b" / "optical_interface.json"
MONOLITHIC_RESIN_JSON_PATH = PROJECT_ROOT / "optics" / "approach_a" / "monolithic_resin_optical_report.json"


@dataclass
class LEDSite:
    index: int
    row: int
    col: int
    x: float
    y: float
    width: float = 2.8
    length: float = 3.5
    height: float = 0.8


@dataclass
class HeaderSpec:
    name: str
    side: str  # "left", "right", "top", "bottom"
    x: float
    y: float
    z_min: float  # relative to PCB front (Z=0), typically negative (bottom side)
    z_max: float
    width_x: float
    height_y: float
    pins: int = 6
    pitch: float = 2.54


@dataclass
class MountingHole:
    x: float
    y: float
    diameter: float = 2.2


@dataclass
class PCBSpec:
    synced: bool
    width: float = 25.0
    height: float = 38.0
    thickness: float = 1.6
    grid_cols: int = 3
    grid_rows: int = 4
    pitch_x: float = 6.6
    pitch_y: float = 6.6
    leds: List[LEDSite] = field(default_factory=list)
    mounting_holes: List[MountingHole] = field(default_factory=list)
    rear_component_max_height: float = 2.5
    top_component_max_height: float = 0.8
    headers: List[HeaderSpec] = field(default_factory=list)
    master_pcb_width: float = 60.0
    master_pcb_height: float = 32.0
    master_pcb_thickness: float = 1.6
    master_component_max_height: float = 6.0
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LensElement:
    name: str
    kind: str  # "array_lenslet", "main_objective", "wedge_plate", "prism", "aperture"
    z_center: float  # optical center Z from PCB front (Z=0)
    z_rear_vertex: float
    z_front_vertex: float
    diameter: float
    center_thickness: float
    edge_thickness: float
    r1: float = 0.0
    r2: float = 0.0
    focal_length: float = 0.0
    material: str = "PMMA"
    positions: List[Tuple[float, float]] = field(default_factory=list)  # (x, y) centers
    width_x: Optional[float] = None  # for rectangular plates/wedges
    height_y: Optional[float] = None
    tilt_deg: float = 0.0
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OpticalSpec:
    approach: str  # "approach_a" or "approach_b"
    synced: bool
    z_led_emit: float = 0.8
    baffle_height: float = 12.0
    z_film: float = 12.8
    film_thickness: float = 0.18
    film_width: float = 22.0
    film_height: float = 30.0
    z_screen_inner: float = 52.0  # frosted diffusing plane (inward face)
    screen_thickness: float = 2.0
    screen_aperture_x: float = 18.0
    screen_aperture_y: float = 24.0
    screen_plate_x: float = 23.0
    screen_plate_y: float = 30.0
    lenses: List[LensElement] = field(default_factory=list)
    z_tolerance: float = 0.20
    xy_tolerance: float = 0.15
    # Optional optical cone bounding envelopes: list of (z, half_x, half_y, radius)
    ray_envelope: List[Dict[str, float]] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MechanicalParams:
    """3D-printing and mechanical design parameters (FDM matte black PETG/ABS, 0.4mm nozzle)."""
    nozzle_dia: float = 0.40
    layer_height: float = 0.20
    min_wall: float = 0.80

    # Clearances (nominal FDM tolerances: 0.20-0.30mm)
    clearance_pcb: float = 0.25        # per side around 25x38mm PCB
    clearance_rabbet: float = 0.20     # per side on layer-to-layer light-trap joints
    clearance_lens_rad: float = 0.15   # radial clearance (+0.30mm diametral) for lenses
    clearance_film: float = 0.25       # per side for phototypesetting film sheet
    clearance_screen: float = 0.25     # per side for frosted acrylic/glass
    clearance_dovetail: float = 0.20   # sliding clearance on side interlocking dovetails
    clearance_header: float = 0.35     # per side on cascade header cutouts

    # Structural wall dimensions
    wall_side_x: float = 2.00          # side wall thickness (enables strong body & clean joints)
    wall_top_y: float = 2.00           # top/bottom wall thickness
    baffle_wall_min: float = 0.90      # >=0.80mm for 0.4mm nozzle (2 perimeters)
    rear_wall_z: float = 2.00          # solid rear backplate thickness
    rear_cavity_extra_z: float = 2.00  # extra clearance behind tallest rear IC/component
    rabbet_depth: float = 1.60         # light-trap tongue-and-groove overlap
    rabbet_step_w: float = 0.95        # lip thickness (>=0.80mm)

    # Fasteners (M2 SHCS + M2x3.2x4.0mm brass heat-set inserts)
    screw_dia: float = 2.0
    screw_clearance_dia: float = 2.30
    screw_head_dia: float = 4.20       # M2 SHCS head 3.8mm + 0.4mm clearance
    screw_head_depth: float = 2.40
    insert_hole_dia: float = 3.20      # M2 brass heat-set insert hole
    insert_depth: float = 4.20
    boss_outer_dia: float = 5.40       # >=1.1mm wall around insert

    # Front bezel hood
    bezel_front_wall: float = 1.80
    bezel_hood_depth: float = 2.40
    bezel_chamfer: float = 1.20

    # Side interlocking dovetail (60 deg self-supporting overhang)
    dovetail_depth: float = 1.20
    dovetail_base_w: float = 2.40
    dovetail_tip_w: float = 3.80


def _default_leds(pitch_x: float = 6.6, pitch_y: float = 6.6) -> List[LEDSite]:
    leds: List[LEDSite] = []
    idx = 0
    for r in range(4):
        y = (1.5 - r) * pitch_y
        for c in range(3):
            x = (c - 1.0) * pitch_x
            leds.append(LEDSite(index=idx, row=r, col=c, x=round(x, 4), y=round(y, 4)))
            idx += 1
    return leds


def _default_pcb_spec() -> PCBSpec:
    return PCBSpec(
        synced=False,
        width=25.0,
        height=38.0,
        thickness=1.6,
        grid_cols=3,
        grid_rows=4,
        pitch_x=6.6,
        pitch_y=6.6,
        leds=_default_leds(6.6, 6.6),
        mounting_holes=[
            MountingHole(-10.5, -16.8, 2.2),
            MountingHole(+10.5, -16.8, 2.2),
            MountingHole(-10.5, +16.8, 2.2),
            MountingHole(+10.5, +16.8, 2.2),
        ],
        rear_component_max_height=2.6,
        top_component_max_height=0.8,
        headers=[
            HeaderSpec("J_IN", "left", -12.5, 0.0, -4.2, -1.6, 3.0, 15.6, 6, 2.54),
            HeaderSpec("J_OUT", "right", +12.5, 0.0, -4.2, -1.6, 3.0, 15.6, 6, 2.54),
        ],
    )


def _get_nested(d: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    cur: Any = d
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur


def load_pcb_spec(path: Path = PCB_JSON_PATH) -> PCBSpec:
    """Load hardware/pcb_mechanical_interface.json robustly across schema variations."""
    if not path.exists():
        return _default_pcb_spec()

    raw = json.loads(path.read_text(encoding="utf-8"))
    spec = _default_pcb_spec()
    spec.synced = True
    spec.raw = raw

    # PCB dimensions
    pcb_obj = raw.get("pcb", raw.get("backplane_pcb", raw.get("outline", raw)))
    spec.width = float(
        pcb_obj.get("width_mm", pcb_obj.get("width", pcb_obj.get("size_x_mm", spec.width)))
    )
    spec.height = float(
        pcb_obj.get("height_mm", pcb_obj.get("height", pcb_obj.get("size_y_mm", spec.height)))
    )
    spec.thickness = float(
        pcb_obj.get("thickness_mm", pcb_obj.get("thickness", spec.thickness))
    )

    # LEDs
    led_list = raw.get("leds", raw.get("led_positions", _get_nested(raw, "led_grid", "leds")))
    if isinstance(led_list, list) and len(led_list) == 12:
        pkg = raw.get("led_package", _get_nested(raw, "led_grid", "package", default={})) or {}
        pkg_w = float(pkg.get("width_mm", pkg.get("width", 2.8)))
        pkg_l = float(pkg.get("length_mm", pkg.get("length", 3.5)))
        pkg_h = float(pkg.get("height_mm", pkg.get("height", 0.8)))
        parsed_leds: List[LEDSite] = []
        for i, item in enumerate(led_list):
            parsed_leds.append(
                LEDSite(
                    index=int(item.get("index", item.get("channel", i))),
                    row=int(item.get("row", i // 3)),
                    col=int(item.get("col", i % 3)),
                    x=float(item.get("x_mm", item.get("x", 0.0))),
                    y=float(item.get("y_mm", item.get("y", 0.0))),
                    width=float(item.get("width_mm", item.get("width", pkg_w))),
                    length=float(item.get("length_mm", item.get("length", pkg_l))),
                    height=float(item.get("height_mm", item.get("height", pkg_h))),
                )
            )
        spec.leds = parsed_leds
        xs = sorted({round(l.x, 3) for l in parsed_leds})
        ys = sorted({round(l.y, 3) for l in parsed_leds})
        if len(xs) >= 2:
            spec.pitch_x = round(xs[1] - xs[0], 4)
        if len(ys) >= 2:
            spec.pitch_y = round(ys[1] - ys[0], 4)
        spec.top_component_max_height = max(l.height for l in parsed_leds)

    # Mounting holes
    mh_list = raw.get("mounting_holes", _get_nested(raw, "pcb", "mounting_holes"))
    if isinstance(mh_list, list) and len(mh_list) > 0:
        spec.mounting_holes = [
            MountingHole(
                x=float(m.get("x_mm", m.get("x", 0.0))),
                y=float(m.get("y_mm", m.get("y", 0.0))),
                diameter=float(m.get("diameter_mm", m.get("diameter", 2.2))),
            )
            for m in mh_list
        ]

    # Rear component max height
    rear_h = raw.get(
        "rear_component_max_height_mm",
        raw.get(
            "bottom_component_max_height_mm",
            _get_nested(raw, "keepouts", "rear_max_height_mm", default=None),
        ),
    )
    if rear_h is not None:
        spec.rear_component_max_height = float(rear_h)

    # Cascade headers
    hdr_list = raw.get("cascade_headers", raw.get("headers", raw.get("connectors")))
    if isinstance(hdr_list, list) and len(hdr_list) > 0:
        parsed_hdrs: List[HeaderSpec] = []
        for idx, h in enumerate(hdr_list):
            hx = float(h.get("x_mm", h.get("x", 0.0)))
            hy = float(h.get("y_mm", h.get("y", 0.0)))
            side = str(h.get("side", h.get("edge", ""))).lower()
            if not side:
                if abs(hx) >= abs(hy):
                    side = "right" if hx >= 0 else "left"
                else:
                    side = "top" if hy >= 0 else "bottom"
            body_h = float(h.get("height_z_mm", h.get("protrusion_z_mm", 2.6)))
            wx = float(h.get("width_x_mm", h.get("size_x_mm", 3.0 if side in ("left", "right") else 15.6)))
            wy = float(h.get("height_y_mm", h.get("size_y_mm", 15.6 if side in ("left", "right") else 3.0)))
            parsed_hdrs.append(
                HeaderSpec(
                    name=str(h.get("name", f"J{idx+1}")),
                    side=side,
                    x=hx,
                    y=hy,
                    z_min=-spec.thickness - body_h,
                    z_max=-spec.thickness,
                    width_x=wx,
                    height_y=wy,
                    pins=int(h.get("pins", 6)),
                    pitch=float(h.get("pitch_mm", 2.54)),
                )
            )
        spec.headers = parsed_hdrs

    # Master baseboard PCB info if provided
    master = raw.get("master_baseboard", raw.get("master_pcb"))
    if isinstance(master, dict):
        spec.master_pcb_width = float(master.get("width_mm", master.get("width", spec.master_pcb_width)))
        spec.master_pcb_height = float(master.get("height_mm", master.get("height", spec.master_pcb_height)))
        spec.master_pcb_thickness = float(master.get("thickness_mm", spec.master_pcb_thickness))
        spec.master_component_max_height = float(
            master.get("max_component_height_mm", spec.master_component_max_height)
        )

    return spec


def _default_optics_a(pcb: PCBSpec) -> OpticalSpec:
    # Baseline Approach A: 3x4 decentered micro-lenslet array (Ø6mm) + common main objective (Ø25mm)
    lenslet_positions = [(round(l.x * 0.85, 3), round(l.y * 0.85, 3)) for l in pcb.leds]
    return OpticalSpec(
        approach="approach_a",
        synced=False,
        z_led_emit=pcb.top_component_max_height,
        baffle_height=12.0,
        z_film=12.8,
        film_thickness=0.18,
        film_width=22.4,
        film_height=29.2,
        z_screen_inner=53.0,
        screen_thickness=1.8,
        screen_aperture_x=18.0,
        screen_aperture_y=24.0,
        screen_plate_x=23.0,
        screen_plate_y=30.0,
        lenses=[
            LensElement(
                name="micro_lenslet_array",
                kind="array_lenslet",
                z_center=21.5,
                z_rear_vertex=20.3,
                z_front_vertex=22.7,
                diameter=6.0,
                center_thickness=2.4,
                edge_thickness=1.0,
                focal_length=12.0,
                material="PMMA",
                positions=lenslet_positions,
            ),
            LensElement(
                name="main_objective_a",
                kind="main_objective",
                z_center=31.0,
                z_rear_vertex=28.0,
                z_front_vertex=34.0,
                diameter=25.0,
                center_thickness=6.0,
                edge_thickness=1.8,
                focal_length=25.0,
                material="PMMA",
                positions=[(0.0, 0.0)],
            ),
        ],
    )


def _default_optics_b(pcb: PCBSpec) -> OpticalSpec:
    # Baseline Approach B: wedge/prism deflector plate + single large-aperture Ø25mm short-focal convex lens
    return OpticalSpec(
        approach="approach_b",
        synced=False,
        z_led_emit=pcb.top_component_max_height,
        baffle_height=12.0,
        z_film=12.8,
        film_thickness=0.18,
        film_width=22.4,
        film_height=29.2,
        z_screen_inner=54.0,
        screen_thickness=1.8,
        screen_aperture_x=18.0,
        screen_aperture_y=24.0,
        screen_plate_x=23.0,
        screen_plate_y=30.0,
        lenses=[
            LensElement(
                name="steering_wedge_plate",
                kind="wedge_plate",
                z_center=15.5,
                z_rear_vertex=14.5,
                z_front_vertex=16.5,
                diameter=24.0,
                center_thickness=2.0,
                edge_thickness=2.0,
                material="PMMA",
                width_x=22.4,
                height_y=29.2,
                positions=[(0.0, 0.0)],
            ),
            LensElement(
                name="main_objective_b",
                kind="main_objective",
                z_center=29.5,
                z_rear_vertex=26.0,
                z_front_vertex=33.0,
                diameter=25.0,
                center_thickness=7.0,
                edge_thickness=1.8,
                focal_length=18.0,
                material="N-BK7",
                positions=[(0.0, 0.0)],
            ),
        ],
    )


def _parse_radius(val: Any) -> float:
    if val is None or val == "inf" or val == "Infinity":
        return 0.0
    try:
        f = float(val)
        return 0.0 if (math.isinf(f) or abs(f) > 1e6) else f
    except Exception:
        return 0.0


def load_optical_spec(approach: str, pcb: PCBSpec) -> OpticalSpec:
    """Load optics/approach_{a,b}/optical_interface.json with exact finalized prescriptions."""
    path = OPTICS_A_JSON_PATH if approach == "approach_a" else OPTICS_B_JSON_PATH
    spec = _default_optics_a(pcb) if approach == "approach_a" else _default_optics_b(pcb)
    if not path.exists():
        return spec

    raw = json.loads(path.read_text(encoding="utf-8"))
    spec.synced = True
    spec.raw = raw

    z_map = raw.get(
        "z_coordinates_from_pcb_front_mm",
        raw.get("z_stack_mm", raw.get("z_positions_mm", raw.get("z_coordinates_mm", raw))),
    )
    if isinstance(z_map, dict):
        if "led_emit_plane" in z_map:
            spec.z_led_emit = float(z_map["led_emit_plane"])
        if "film_plane" in z_map or "film_z_mm" in z_map or "z_film" in z_map:
            spec.z_film = float(z_map.get("film_plane", z_map.get("film_z_mm", z_map.get("z_film", spec.z_film))))
        if "screen_matte_surface" in z_map or "screen_inner_z_mm" in z_map or "z_screen" in z_map:
            spec.z_screen_inner = float(
                z_map.get(
                    "screen_matte_surface",
                    z_map.get("screen_inner_z_mm", z_map.get("z_screen", spec.z_screen_inner)),
                )
            )
        spec.baffle_height = round(spec.z_film - spec.z_led_emit, 3)

    # Active screen window
    sw = raw.get("active_screen_window_mm")
    if isinstance(sw, dict):
        spec.screen_aperture_x = float(sw.get("width", spec.screen_aperture_x))
        spec.screen_aperture_y = float(sw.get("height", spec.screen_aperture_y))
        spec.screen_plate_x = max(spec.screen_aperture_x + 3.4, 22.4)
        # Keep screen plate strictly inside Y = +/-14.8mm so it clears M2 corner inserts at Y = +/-15.25mm!
        spec.screen_plate_y = min(29.4, max(spec.screen_aperture_y + 2.4, 29.4))

    # Exact Approach A2 prescription parsing
    if approach == "approach_a" and "micro_lens_prescription" in raw and "main_lens_prescription" in raw:
        mp = raw["micro_lens_prescription"]
        ml = raw["main_lens_prescription"]
        chs = raw.get("channels", [])
        positions = [(float(c["micro_x"]), float(c["micro_y"])) for c in chs] if len(chs) == 12 else [
            (round(l.x * float(mp.get("decenter_scale_alpha", 0.8242)), 4),
             round(l.y * float(mp.get("decenter_scale_alpha", 0.8242)), 4))
            for l in pcb.leds
        ]
        # Note convention: optics JSON 'front_vertex' = smaller Z (facing film), 'rear_vertex' = larger Z (facing screen)
        # Mechanical CAD convention: z_rear_vertex = smaller Z (facing PCB), z_front_vertex = larger Z (facing screen)
        z_m_lo = float(z_map["micro_lens_front_vertex"])
        z_m_hi = float(z_map["micro_lens_rear_vertex"])
        z_main_lo = float(z_map["main_lens_front_vertex"])
        z_main_hi = float(z_map["main_lens_rear_vertex"])

        spec.lenses = [
            LensElement(
                name="micro_lenslet_array",
                kind="array_lenslet",
                z_center=0.5 * (z_m_lo + z_m_hi),
                z_rear_vertex=z_m_lo,
                z_front_vertex=z_m_hi,
                diameter=float(mp["diameter_mm"]),
                center_thickness=float(mp["center_thickness_mm"]),
                edge_thickness=float(mp["edge_thickness_mm"]),
                r1=_parse_radius(mp.get("R1_mm")),
                r2=_parse_radius(mp.get("R2_mm")),
                focal_length=float(mp["efl_mm"]),
                material=str(mp.get("material", "N-BK7")),
                positions=positions,
                extra={
                    "front_baffle_end_z": float(z_map.get("front_baffle_end", z_m_lo - 0.30)),
                    "decenter_alpha": float(mp.get("decenter_scale_alpha", 0.8242)),
                },
            ),
            LensElement(
                name="main_objective_a",
                kind="main_objective",
                z_center=0.5 * (z_main_lo + z_main_hi),
                z_rear_vertex=z_main_lo,
                z_front_vertex=z_main_hi,
                diameter=float(ml["diameter_mm"]),
                center_thickness=float(ml["center_thickness_mm"]),
                edge_thickness=float(ml["edge_thickness_mm"]),
                r1=_parse_radius(ml.get("R1_mm")),
                r2=_parse_radius(ml.get("R2_mm")),
                focal_length=float(ml["efl_mm"]),
                material=str(ml.get("material", "N-BK7")),
                positions=[(0.0, 0.0)],
            ),
        ]

    return spec


def load_xiao_interface_spec(path: Path = XIAO_JSON_PATH) -> Dict[str, Any]:
    """Load hardware/pcb_xiao_mechanical_interface.json for Variant 3 (AIO_XIAO_TypeC)."""
    if not path.exists():
        raise FileNotFoundError(f"Variant 3 XIAO mechanical interface JSON not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_monolithic_resin_spec(path: Path = MONOLITHIC_RESIN_JSON_PATH) -> Dict[str, Any]:
    """Load optics/approach_a/monolithic_resin_optical_report.json for drop-in clear-resin 3x4 lenslet."""
    if not path.exists():
        raise FileNotFoundError(f"Monolithic resin optical report not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def compute_housing_envelope(pcb: PCBSpec, mp: MechanicalParams) -> Dict[str, float]:
    """Compute synchronized outer housing dimensions and corner bolt coordinates."""
    pocket_x = pcb.width + 2.0 * mp.clearance_pcb
    pocket_y = pcb.height + 2.0 * mp.clearance_pcb
    outer_x = round(pocket_x + 2.0 * mp.wall_side_x, 3)
    outer_y = round(pocket_y + 2.0 * mp.wall_top_y, 3)

    # Corner tie-bolt positions: match PCB mounting holes if 4 symmetric holes exist
    if len(pcb.mounting_holes) == 4:
        bolt_coords = [(h.x, h.y) for h in pcb.mounting_holes]
    else:
        bx = pcb.width / 2.0 - 2.0
        by = pcb.height / 2.0 - 2.2
        bolt_coords = [(-bx, -by), (+bx, -by), (-bx, +by), (+bx, +by)]

    return {
        "pocket_x": pocket_x,
        "pocket_y": pocket_y,
        "outer_x": outer_x,
        "outer_y": outer_y,
        "bolt_coords": bolt_coords,
    }
