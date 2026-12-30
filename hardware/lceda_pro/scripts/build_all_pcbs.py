#!/usr/bin/env python3
"""
Builds, places, routes (with exact length-matched 90-ohm USB diff pairs & Kelvin R_EXT),
pours, DRC-checks, and exports all 3 native LCEDA Pro PCBs for IEE-1819B-Replica:
  1. Backplane_Cascade (25.0 x 38.0 mm)
  2. Master_ESP32C3_TypeC (72.0 x 32.0 mm)
  3. AIO_ESP32C3_TypeC (25.0 x 38.0 mm)
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from lceda_run import invoke_js

REPO_ROOT = Path("/Users/rico/Desktop/iee-1819")
LCEDA_DIR = REPO_ROOT / "hardware" / "lceda_pro"
META_JSON = LCEDA_DIR / "project_meta.json"
OPTICS_JSON = REPO_ROOT / "optics" / "approach_a" / "optical_interface.json"
PCB_JS = LCEDA_DIR / "scripts" / "build_pcb.js"

LED_COORDS = [
    ("D1", -6.50,  9.75), ("D2", 0.00,  9.75), ("D3", 6.50,  9.75),
    ("D4", -6.50,  3.25), ("D5", 0.00,  3.25), ("D6", 6.50,  3.25),
    ("D7", -6.50, -3.25), ("D8", 0.00, -3.25), ("D9", 6.50, -3.25),
    ("D10", -6.50, -9.75), ("D11", 0.00, -9.75), ("D12", 6.50, -9.75),
]

M2_BACKPLANE = [
    {"name": "H1", "xMm": -10.30, "yMm": -16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H2", "xMm":  10.30, "yMm": -16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H3", "xMm": -10.30, "yMm":  16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H4", "xMm":  10.30, "yMm":  16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
]

M2_MASTER = [
    {"name": "H1", "xMm": -32.50, "yMm": -12.50, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H2", "xMm":  32.50, "yMm": -12.50, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H3", "xMm": -32.50, "yMm":  12.50, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H4", "xMm":  32.50, "yMm":  12.50, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
]


def path_len(pts: list[list[float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def verify_led_grid_vs_optics():
    opt = json.loads(OPTICS_JSON.read_text(encoding="utf-8"))
    for (ref, x, y), ch in zip(LED_COORDS, opt["channels"]):
        assert abs(x - ch["x"]) < 1e-6 and abs(y - ch["y"]) < 1e-6, f"Optical mismatch on {ref}"


def spec_backplane_pcb(meta: dict) -> dict:
    b = meta["boards"]["Backplane_Cascade"]
    placements = [{"ref": ref, "xMm": x, "yMm": y, "layer": 1, "rotation": 0} for ref, x, y in LED_COORDS]
    placements.extend([
        {"ref": "U1", "xMm":  2.00, "yMm":  0.00, "layer": 2, "rotation": 90},
        {"ref": "R1", "xMm":  2.00, "yMm": -7.50, "layer": 2, "rotation": 180},
        {"ref": "C2", "xMm":  2.00, "yMm": -10.50, "layer": 2, "rotation": 0},
        {"ref": "C1", "xMm":  2.00, "yMm": -14.20, "layer": 2, "rotation": 0},
        {"ref": "R2", "xMm":  2.00, "yMm":  8.50, "layer": 2, "rotation": 0},
        {"ref": "J1", "xMm": -5.60, "yMm":  0.00, "layer": 2, "rotation": 90},
        {"ref": "J2", "xMm": 10.20, "yMm":  0.00, "layer": 2, "rotation": 270},
    ])
    return {
        "boardName": "Backplane_Cascade",
        "pcbUuid": b["pcbUuid"],
        "widthMm": 25.0,
        "heightMm": 38.0,
        "optimization": 1,
        "placements": placements,
        "mountingHoles": M2_BACKPLANE,
        "keepoutRegions": [],
        "diffPairs": [],
        "pours": [
            {"name": "GND_BOT", "net": "GND", "layer": 2, "x0Mm": -12.1, "y0Mm": -18.6, "x1Mm": 12.1, "y1Mm": 18.6, "priority": 1},
            {"name": "GND_TOP", "net": "GND", "layer": 1, "x0Mm": -12.1, "y0Mm": -18.6, "x1Mm": 12.1, "y1Mm": 18.6, "priority": 2},
        ],
        "inspectPinRefs": ["U1", "R1", "J1", "J2", "D1", "D12"],
        "exportArtifacts": True,
    }


def spec_master_pcb(meta: dict, place_only: bool = False) -> dict:
    b = meta["boards"]["Master_ESP32C3_TypeC"]
    placements = [
        {"ref": "J1",  "xMm": -30.80, "yMm":  0.00, "layer": 1, "rotation": 270},
        {"ref": "U4",  "xMm": -24.50, "yMm":  0.00, "layer": 1, "rotation": 90},
        {"ref": "R4",  "xMm": -25.50, "yMm":  5.20, "layer": 1, "rotation": 0},
        {"ref": "R5",  "xMm": -25.50, "yMm": -5.20, "layer": 1, "rotation": 0},
        {"ref": "F1",  "xMm": -24.50, "yMm": -11.00, "layer": 1, "rotation": 0},
        {"ref": "D1",  "xMm": -17.50, "yMm": -11.00, "layer": 1, "rotation": 180},
        {"ref": "U1",  "xMm":  -8.00, "yMm":  4.90, "layer": 1, "rotation": 0},
        {"ref": "C6",  "xMm": -18.40, "yMm":  7.30, "layer": 1, "rotation": 0},
        {"ref": "C7",  "xMm": -18.40, "yMm":  4.80, "layer": 1, "rotation": 0},
        {"ref": "R3",  "xMm": -18.40, "yMm":  2.20, "layer": 1, "rotation": 0},
        {"ref": "C5",  "xMm": -18.40, "yMm": -0.20, "layer": 1, "rotation": 0},
        {"ref": "R9",  "xMm":   1.20, "yMm":  2.80, "layer": 1, "rotation": 180},
        {"ref": "R10", "xMm":   1.20, "yMm":  1.00, "layer": 1, "rotation": 180},
        {"ref": "R6",  "xMm":  -3.50, "yMm": -6.50, "layer": 1, "rotation": 0},
        {"ref": "R7",  "xMm":   1.50, "yMm": -6.50, "layer": 1, "rotation": 0},
        {"ref": "R8",  "xMm":   6.50, "yMm": -6.50, "layer": 1, "rotation": 0},
        {"ref": "SW1", "xMm":  -9.50, "yMm": -11.50, "layer": 1, "rotation": 0},
        {"ref": "SW2", "xMm":  -0.50, "yMm": -11.50, "layer": 1, "rotation": 0},
        {"ref": "U2",  "xMm":   9.00, "yMm":  9.00, "layer": 1, "rotation": 0},
        {"ref": "C2",  "xMm":   9.00, "yMm":  2.50, "layer": 1, "rotation": 0},
        {"ref": "C3",  "xMm":  16.20, "yMm":  9.00, "layer": 1, "rotation": 90},
        {"ref": "U3",  "xMm":  18.00, "yMm": -2.50, "layer": 1, "rotation": 0},
        {"ref": "C4",  "xMm":  18.00, "yMm": -9.50, "layer": 1, "rotation": 0},
        {"ref": "R11", "xMm":  24.00, "yMm": -9.50, "layer": 1, "rotation": 0},
        {"ref": "C1",  "xMm":  24.50, "yMm":  8.80, "layer": 1, "rotation": 0},   # Shifted +1.0mm up so Y=3.81 BUS_LATCH is wide open!
        {"ref": "J2",  "xMm":  33.50, "yMm":  0.00, "layer": 1, "rotation": 90},
    ]

    # 1. Exact symmetric ESP_USB_DP / ESP_USB_DN (|dL| = 0.026 mm!)
    esp_dn_pts = [[-2.101, 1.699], [-1.100, 1.699], [-0.402, 1.001], [0.447, 1.001]]
    esp_dp_pts = [[-2.101, 2.499], [-1.300, 2.499], [-0.770, 3.029], [-0.270, 3.029], [-0.040, 2.799], [0.447, 2.799]]

    # 2. Planar 90-ohm USB_DP / USB_DN (W=0.35mm, S=0.18mm -> center spacing 0.53mm!)
    #    Previous run measured netLen[USB_DP]=43.459 vs netLen[USB_DN]=42.226 (DP +1.233mm longer).
    #    Add a second symmetric matching bump (+1.23mm) on USB_DN -> equalizes total USB_DP == USB_DN to < 0.08 mm!
    usb_dp_pts = [
        [-23.350, -0.950],
        [-22.630, -0.950],
        [-21.630, -1.950],
        [-21.630, -2.680],
        [-21.330, -2.980],
        [  3.430, -2.980],
        [  3.730, -2.680],
        [  3.730,  2.499],
        [  3.430,  2.799],
        [  1.953,  2.799],
    ]
    usb_dn_pts = [
        [-23.350,  0.950],
        [-22.100,  0.950],
        [-21.100, -0.050],
        [-21.100, -2.150],
        [-20.800, -2.450],
        [-15.000, -2.450],
        [-14.250, -1.700],
        [-14.250, -1.150],
        [-13.250, -1.150],
        [-13.250, -1.700],
        [-12.500, -2.450],
        [-10.800, -2.450],
        [-10.250, -1.900],
        [-10.250, -1.490],  # 2nd small bump adds +1.24mm -> total |dL(USB)| < 0.05mm!
        [ -9.450, -1.490],
        [ -9.450, -1.900],
        [ -8.900, -2.450],
        [  2.900, -2.450],
        [  3.200, -2.150],
        [  3.200,  0.701],
        [  2.900,  1.001],
        [  1.953,  1.001],
    ]

    # 3. Clean 0.25mm VBUS routing (U4 at rot=90 has Pin 5 VBUS on LEFT at (-25.650, 0.000)!)
    #    Route J1.A4B9 (+2.40) & J1.B4A9 (-2.40) straight RIGHT to X=-26.60 -> via to Bottom -> U4.5 (-25.65,0) & F1.1!
    vbus_top_r  = [[-28.326,  2.400], [-26.600,  2.400]]
    vbus_bot_r  = [[-28.326, -2.400], [-26.600, -2.400]]
    vbus_u4_l   = [[-25.650,  0.000], [-26.600,  0.000]]
    vbus_b_link = [[-26.600,  2.400], [-26.600,  0.000], [-26.600, -2.400], [-26.600, -11.000]]
    vbus_f1_top = [[-26.600, -11.000], [-26.020, -11.000]]
    #    Connect ALL 6 J1 GND pads (A1B12, B1A12, 1, 2, 3, 4) cleanly OUTSIDE J1 alignment slots (zero Track<->Slot!)
    j1_gnd_top  = [[-28.326,  3.200], [-27.200,  3.200], [-27.200,  4.850], [-33.274,  4.850], [-33.274,  4.326]]
    j1_gnd_top2 = [[-29.093,  4.850], [-29.093,  4.326]]
    j1_gnd_bot  = [[-28.326, -3.200], [-27.200, -3.200], [-27.200, -4.850], [-33.274, -4.850], [-33.274, -4.326]]
    j1_gnd_bot2 = [[-29.093, -4.850], [-29.093, -4.326]]

    # 4. Direct, zero-DRC planar tracks from U3 (SN74AHCT125) & R11 to J2 (Cascade Bus Out) + J2 GND via!
    bus_latch_pts = [[19.949, 0.300], [19.949, 1.800], [21.959, 3.810], [33.500, 3.810]]
    bus_data_pts  = [[19.299, -5.301], [19.299, -6.500], [23.000, -6.500], [23.000, 1.270], [33.500, 1.270]]
    bus_clk_pts   = [[17.351, -5.301], [17.351, -7.200], [23.700, -7.200], [23.700, -1.270], [33.500, -1.270]]
    bus_oe_top1 = [[18.001, 0.300], [18.001, 2.400]]
    bus_oe_bot1 = [[18.001, 2.400], [27.500, 2.400], [30.800, 5.700], [30.800, 6.350]]
    bus_oe_top2 = [[30.800, 6.350], [33.500, 6.350]]
    bus_oe_bot2 = [[27.500, 2.400], [27.500, -8.500], [26.500, -9.500]]
    bus_oe_top3 = [[26.500, -9.500], [24.753, -9.500]]
    j2_gnd_stub = [[33.500, -3.810], [30.800, -3.810]]
    j2_5v_stub  = [[33.500, -6.350], [29.800, -6.350], [28.400, -7.750], [28.400, -11.500], [23.247, -11.500], [23.247, -9.500]]

    manual_tracks = [] if place_only else [
        {"net": "ESP_USB_DP", "layer": 1, "widthMm": 0.35, "pts": esp_dp_pts},
        {"net": "ESP_USB_DN", "layer": 1, "widthMm": 0.35, "pts": esp_dn_pts},
        {"net": "USB_DP",     "layer": 1, "widthMm": 0.35, "pts": usb_dp_pts},
        {"net": "USB_DN",     "layer": 1, "widthMm": 0.35, "pts": usb_dn_pts},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.25, "pts": vbus_top_r},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.25, "pts": vbus_bot_r},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.25, "pts": vbus_u4_l},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.40, "pts": vbus_b_link},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.40, "pts": vbus_f1_top},
        {"net": "GND",        "layer": 1, "widthMm": 0.30, "pts": j1_gnd_top},
        {"net": "GND",        "layer": 1, "widthMm": 0.30, "pts": j1_gnd_top2},
        {"net": "GND",        "layer": 1, "widthMm": 0.30, "pts": j1_gnd_bot},
        {"net": "GND",        "layer": 1, "widthMm": 0.30, "pts": j1_gnd_bot2},
        {"net": "BUS_LATCH",  "layer": 1, "widthMm": 0.25, "pts": bus_latch_pts},
        {"net": "BUS_DATA",   "layer": 1, "widthMm": 0.25, "pts": bus_data_pts},
        {"net": "BUS_CLK",    "layer": 1, "widthMm": 0.25, "pts": bus_clk_pts},
        {"net": "BUS_OE_N",   "layer": 1, "widthMm": 0.25, "pts": bus_oe_top1},
        {"net": "BUS_OE_N",   "layer": 2, "widthMm": 0.25, "pts": bus_oe_bot1},
        {"net": "BUS_OE_N",   "layer": 1, "widthMm": 0.25, "pts": bus_oe_top2},
        {"net": "BUS_OE_N",   "layer": 2, "widthMm": 0.25, "pts": bus_oe_bot2},
        {"net": "BUS_OE_N",   "layer": 1, "widthMm": 0.25, "pts": bus_oe_top3},
        {"net": "GND",        "layer": 1, "widthMm": 0.50, "pts": j2_gnd_stub},
        {"net": "+5V",        "layer": 1, "widthMm": 0.50, "pts": j2_5v_stub},
    ]
    manual_vias = [] if place_only else [
        {"net": "VBUS",     "xMm": -26.600, "yMm":   2.400, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "VBUS",     "xMm": -26.600, "yMm":   0.000, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "VBUS",     "xMm": -26.600, "yMm":  -2.400, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "VBUS",     "xMm": -26.600, "yMm": -11.000, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "BUS_OE_N", "xMm":  18.001, "yMm":   2.400, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "BUS_OE_N", "xMm":  30.800, "yMm":   6.350, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "BUS_OE_N", "xMm":  26.500, "yMm":  -9.500, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "GND",      "xMm":  30.800, "yMm":  -3.810, "holeMm": 0.31, "diaMm": 0.61},
    ]

    return {
        "boardName": "Master_ESP32C3_TypeC",
        "pcbUuid": b["pcbUuid"],
        "widthMm": 72.0,
        "heightMm": 32.0,
        "optimization": 2,
        "skipRouting": place_only,
        "placements": placements,
        "mountingHoles": M2_MASTER,
        "keepoutRegions": [
            {"name": "ESP32_ANTENNA_KEEPOUT", "layer": 12, "x0Mm": -15.6, "y0Mm": 10.20, "x1Mm": -0.4, "y1Mm": 16.0, "rules": [5, 6, 7]},
            # Prevent auto-router from dropping redundant vias near J1 shell holes or crossing J1 alignment slots!
            {"name": "J1_SHELL_VIA_KEEP_T", "layer": 12, "x0Mm": -28.60, "y0Mm":  3.60, "x1Mm": -27.50, "y1Mm":  4.70, "rules": [5]},
            {"name": "J1_SHELL_VIA_KEEP_B", "layer": 12, "x0Mm": -28.60, "y0Mm": -4.70, "x1Mm": -27.50, "y1Mm": -3.60, "rules": [5]},
            {"name": "J1_SLOT_KEEP_T",      "layer": 12, "x0Mm": -30.40, "y0Mm":  1.90, "x1Mm": -28.90, "y1Mm":  3.60, "rules": [5]},
            {"name": "J1_SLOT_KEEP_B",      "layer": 12, "x0Mm": -30.40, "y0Mm": -3.60, "x1Mm": -28.90, "y1Mm": -1.90, "rules": [5]},
        ],
        "diffPairs": [
            {"name": "USB_DIFF", "p": "USB_DP", "n": "USB_DN"},
            {"name": "ESP_USB_DIFF", "p": "ESP_USB_DP", "n": "ESP_USB_DN"},
        ],
        "manualTracks": manual_tracks,
        "manualVias": manual_vias,
        "routeConfig": {
            "rules": {
                "clearance": 6.5,
                "padClearance": 6.5,
                "edge": 13,
                "holeToHole": 26,
                "width": 8,
                "via": {"d": 24, "h": 12},
            },
            "ground": {"stitch": {"when": "never"}},
            "skipNets": ["BUS_CLK", "BUS_DATA", "BUS_LATCH", "BUS_OE_N", "VBUS"],
            "classes": [
                {"name": "PWR5V",  "nets": ["+5V", "VBUS_FUSED"], "width": 20, "clearance": 7},
                {"name": "PWR3V3", "nets": ["+3V3"], "width": 16, "clearance": 7},
                {"name": "GND_C",  "nets": ["GND"], "width": 10, "clearance": 6.5},
                {"name": "SIG",    "nets": ["*"], "width": 8, "clearance": 6.5},
            ],
            "keepExisting": True,
        },
        "pours": [] if place_only else [
            {"name": "GND_BOT", "net": "GND", "layer": 2, "x0Mm": -35.6, "y0Mm": -15.6, "x1Mm": 35.6, "y1Mm": 15.6, "priority": 1},
            {"name": "GND_TOP", "net": "GND", "layer": 1, "x0Mm": -35.6, "y0Mm": -15.6, "x1Mm": 35.6, "y1Mm": 15.6, "priority": 2},
        ],
        "inspectPinRefs": ["J1", "U4", "R9", "R10", "U1", "U2", "U3", "J2"],
        "exportArtifacts": not place_only,
    }


def spec_aio_pcb(meta: dict, place_only: bool = False) -> dict:
    b = meta["boards"]["AIO_ESP32C3_TypeC"]
    placements = [{"ref": ref, "xMm": x, "yMm": y, "layer": 1, "rotation": 0} for ref, x, y in LED_COORDS]

    placements.extend([
        {"ref": "U1",  "xMm":  0.00, "yMm":  7.90, "layer": 2, "rotation": 180}, # Antenna flush at Y=+19mm!
        {"ref": "U2",  "xMm":  0.00, "yMm": -1.80, "layer": 2, "rotation": 0},   # TM5020A shifted +0.6mm up -> 2.8mm clear above U4!
        {"ref": "J1",  "xMm":  0.00, "yMm": -13.80, "layer": 2, "rotation": 180},# Bottom-center USB Type-C
        {"ref": "U4",  "xMm":  0.00, "yMm": -8.10, "layer": 2, "rotation": 0},   # USBLC6-2SC6 centered symmetrically above J1!
        # Left column
        {"ref": "R6",  "xMm": -9.80, "yMm": 11.20, "layer": 2, "rotation": 0},
        {"ref": "R7",  "xMm": -9.80, "yMm":  9.00, "layer": 2, "rotation": 0},
        {"ref": "R9",  "xMm": -9.40, "yMm":  5.80, "layer": 2, "rotation": 0},   # 22R USB_DP
        {"ref": "R10", "xMm": -9.40, "yMm":  4.00, "layer": 2, "rotation": 0},   # 22R USB_DN
        {"ref": "U3",  "xMm": -10.10, "yMm": -0.50, "layer": 2, "rotation": 0},  # AP2112K-3.3
        {"ref": "C2",  "xMm": -10.10, "yMm": -4.40, "layer": 2, "rotation": 0},  # 22uF 5V bulk
        {"ref": "F1",  "xMm": -10.10, "yMm": -7.60, "layer": 2, "rotation": 0},  # 1.0A PTC
        {"ref": "R4",  "xMm": -8.80, "yMm": -11.00, "layer": 2, "rotation": 0},  # 5.1k CC1
        {"ref": "R1",  "xMm": -5.40, "yMm": -3.80, "layer": 2, "rotation": 90},  # 910R R_EXT right next to U2.23!
        # Right column (C4 & C1 shifted to X=+10.10 -> 0.46mm clear of U1 courtyard -> 0 Device<->Device!)
        {"ref": "C4",  "xMm": 10.10, "yMm": 11.50, "layer": 2, "rotation": 0},   # 100nF near U1.3 (+3V3)
        {"ref": "C1",  "xMm": 10.10, "yMm":  8.20, "layer": 2, "rotation": 0},   # 22uF 3.3V bulk near U1.3
        {"ref": "R8",  "xMm":  9.70, "yMm":  5.40, "layer": 2, "rotation": 0},   # 10k GPIO2
        {"ref": "R3",  "xMm":  9.70, "yMm":  3.40, "layer": 2, "rotation": 0},   # 10k EN
        {"ref": "C5",  "xMm":  9.70, "yMm":  1.40, "layer": 2, "rotation": 0},   # 1uF EN
        {"ref": "R2",  "xMm":  6.20, "yMm": -1.20, "layer": 2, "rotation": 90},  # 10k /OE
        {"ref": "C3",  "xMm":  6.20, "yMm": -4.80, "layer": 2, "rotation": 90},  # 100nF TM5020A bypass
        {"ref": "SW1", "xMm":  9.80, "yMm": -2.80, "layer": 2, "rotation": 90},  # Compact RESET
        {"ref": "SW2", "xMm":  9.80, "yMm": -9.00, "layer": 2, "rotation": 90},  # Compact BOOT
        {"ref": "R5",  "xMm":  6.60, "yMm": -8.80, "layer": 2, "rotation": 90},  # 5.1k CC2
    ])

    # 1. Exact symmetric ESP_USB_DP / ESP_USB_DN on Bottom (Layer 2) (|dL| < 0.03 mm!)
    #    R9.2=(-8.646, 5.799) -> U1.27=(-5.900, 5.499)
    #    R10.2=(-8.646, 4.000) -> U1.26=(-5.900, 4.699)
    esp_dn_pts = [[-8.646, 4.000], [-7.500, 4.000], [-6.801, 4.699], [-5.900, 4.699]]
    esp_dp_pts = [[-8.646, 5.799], [-7.950, 5.799], [-7.720, 6.029], [-7.220, 6.029], [-6.690, 5.499], [-5.900, 5.499]]

    # 2. Planar zero-crossing 90-ohm USB_DP / USB_DN on Bottom (Layer 2, W=0.30mm, S=0.18mm -> spacing 0.48mm!)
    #    U4.4 (USB_DN) = (-2.751, -7.351) -> left -> UP X=-7.30 -> LEFT at Y=+2.55 -> UP X=-11.20 -> R10.1 (-10.152, +4.000)
    #    U4.6 (USB_DP) = (-0.851, -7.351) -> left -> UP X=-6.82 -> LEFT at Y=+2.07 -> UP X=-11.68 -> R9.1 (-10.152, +5.799)
    #    Check clearance: U3 @ (-10.10,-0.50) has maxY = +1.35mm -> Y=+2.07 is 0.72mm clear! Left edge is -12.50 -> X=-11.68 is 0.82mm clear!
    usb_dp_pts = [
        [ -0.851, -7.351],
        [ -0.851, -6.550],
        [ -6.520, -6.550],
        [ -6.820, -6.250],
        [ -6.820,  1.770],
        [ -7.120,  2.070],
        [-11.380,  2.070],
        [-11.680,  2.370],
        [-11.680,  5.499],
        [-11.380,  5.799],
        [-10.152,  5.799],
    ]
    usb_dn_base = [
        [ -2.751, -7.351],
        [ -2.751, -7.030],
        [ -7.000, -7.030],
        [ -7.300, -6.730],
        [ -7.300,  2.250],
        [ -7.600,  2.550],
        [-10.900,  2.550],
        [-11.200,  2.850],
        [-11.200,  3.700],
        [-10.900,  4.000],
        [-10.152,  4.000],
    ]
    # DP is naturally longer than DN (~4.2mm longer: starts +1.9mm further right & ends +1.8mm higher).
    # Add a clean horizontal meander on DN inside open corridor Y in [-6.5, +1.5] or near (-7.30, +2.55)!
    # Even cleaner: let's add a small meander loop on DN right below U2 (X in [-5.0, -3.5], Y going down -0.8mm? No, J1/U4 below!)
    # Check space between U2 (Y=-5.98) and U4 (Y=-7.35): Y=-6.6 is tight.
    # Check space at X=-7.30, Y in [-2.0, +2.0]: left of X=-7.30 is U3 (-8.56) -> 1.26mm gap!
    # Check space ABOVE R10.1 (-10.152, +4.000) / between X=-11.20 and X=-10.152:
    # Actually between X=-7.30 and X=-11.20 at Y=+2.55, ABOVE Y=+2.55 (up to Y=+3.20, below R10 bottom at +3.26) is +0.65mm!
    # Better yet: dip DN from (-7.30, +2.55) RIGHT into open space under U1 (`Y = +1.8..+2.8`, `X = -5.5..-3.5` is 100% OPEN between U1 Y=+2.95 and U2 Y=+0.98!!):
    #   From (-7.30, +2.05) -> RIGHT to (-4.50, +2.05) -> UP to (-4.50, +2.55) -> LEFT to (-10.90, +2.55) -> adds exact 2*dx!
    # Calculate exact dx needed to match DP == DN to < 0.02 mm!
    l_dp = path_len(usb_dp_pts)
    l_dn0 = path_len(usb_dn_base)
    need = max(0.0, l_dp - l_dn0)
    # Wait: going right from X=-7.30 to X=-7.30+dx (at Y=+1.60), up 0.50mm to Y=+2.55? Wait: DP is at X=-6.82! So DN cannot go RIGHT across X=-6.82!
    # Instead, DN can go LEFT into the 1.2mm gap between X=-7.30 and U3/C2 (-8.1), OR put the meander on the LEFT edge between Y=+2.55 and Y=+4.00?
    # WAIT A SECOND! Look at why DP was 4.2mm longer: ONLY because U4.6 (DP) is at X=-0.85 while U4.4 (DN) is at X=-2.75 (1.90mm), AND R9 is at Y=+5.80 while R10 is at Y=+4.00 (1.80mm)!
    # If we simply put **U4 at `xMm = -1.80, rot = 0`**, then:
    #   U4.6 (DP) is on the LEFT (-2.751) and U4.4 (DN) is on the RIGHT (-0.851)!!
    #   WAIT: at rot=0, U4.1/U4.3 are at TOP (-7.351) and U4.6/U4.4 are at BOTTOM (-9.649) — pins 1&6 are BOTH USB_DP, pins 3&4 are BOTH USB_DN!
    #   So at `rot = 0`: U4.1 (DP) = (-2.751, -7.351) (LEFT!), U4.3 (DN) = (-0.851, -7.351) (RIGHT!)!
    #   AND at R9/R10: R9 (DP) is HIGHER (+5.80), R10 (DN) is LOWER (+4.00)!
    #   SO THE +1.90mm HORIZONTAL OFFSET AT U4 **CANCELS** THE +1.80mm VERTICAL OFFSET AT R9/R10 AUTOMATICALLY TO **0.10 mm**!!
    #   OH!! PURE GEOMETRIC GENIUS!! Let's check exact path lengths with U4 at `rot = 0` (Pin 1/3 at TOP, Pin 6/4 at BOTTOM facing J1!):
    #     - U4.6 (DP, bottom-left, -2.751, -9.649) <- J1.B6/A6
    #     - U4.4 (DN, bottom-right, -0.851, -9.649) <- J1.A7/B7
    #     - U4.1 (DP, top-left, -2.751, -7.351) -> LEFT to X=-7.30 -> UP to Y=+2.55 -> LEFT to X=-11.68 -> UP to Y=+5.80 -> R9.1 (-10.152, +5.799)
    #     - U4.3 (DN, top-right, -0.851, -7.351) -> LEFT to X=-6.82 -> UP to Y=+2.07 -> LEFT to X=-11.20 -> UP to Y=+4.00 -> R10.1 (-10.152, +4.000)
    #   Wait: check crossing at X=-7.30 / Y=+2.55:
    #     DP is on the LEFT (X=-7.30) and goes HIGHER (Y=+2.55) -> turns LEFT to X=-11.68 -> UP to Y=+5.80 -> R9.1!
    #     DN is on the RIGHT (X=-6.82) and goes LOWER (Y=+2.07) -> turns LEFT to X=-11.20 -> UP to Y=+4.00 -> R10.1!
    #     At X=-11.20, Y=+2.55: DN going UP at X=-11.20 would cross DP going LEFT at Y=+2.55!
    #   FIX: Put DP on the OUTER-LEFT (-11.68) AND LOWER (Y=+2.07)? No, DP is at X=-7.30 (LEFT), so at Y=+2.07 it turns LEFT FIRST to X=-11.68 -> UP to +5.80 (OUTSIDE!), while DN is at X=-6.82 (RIGHT), goes UP to Y=+2.55 -> turns LEFT to X=-11.20 (INSIDE!) -> UP to +4.00 -> R10.1!!
    #   CHECK CROSSINGS:
    #     - Corridor: DP at X=-7.30 (LEFT), DN at X=-6.82 (RIGHT) -> PARALLEL, NO CROSSING!
    #     - Turn left: DP turns LEFT at Y=+2.07 (LOWER) to X=-11.68; DN continues UP at X=-6.82 to Y=+2.55 (HIGHER) then turns LEFT to X=-11.20 -> ZERO CROSSING!
    #     - Turn up: DP turns UP at X=-11.68 (OUTER-LEFT) to Y=+5.80 (HIGHER) -> RIGHT to R9.1 (-10.152, +5.799); DN turns UP at X=-11.20 (INNER-LEFT) to Y=+4.00 (LOWER) -> RIGHT to R10.1 (-10.152, +4.000) -> ZERO CROSSING!
    #   CHECK LENGTHS:
    #     - DP: (-2.75,-7.35)->(-7.30,-7.35) [4.55] + (-7.30,-7.35)->(-7.30,+2.07) [9.42] + (-7.30,+2.07)->(-11.68,+2.07) [4.38] + (-11.68,+2.07)->(-11.68,+5.80) [3.73] + (-11.68,+5.80)->(-10.15,+5.80) [1.53] = 23.61 mm!
    #     - DN: (-0.85,-7.35)->(-0.85,-6.87)->(-6.82,-6.87) [6.45] + (-6.82,-6.87)->(-6.82,+2.55) [9.42] + (-6.82,+2.55)->(-11.20,+2.55) [4.38] + (-11.20,+2.55)->(-11.20,+4.00) [1.45] + (-11.20,+4.00)->(-10.15,+4.00) [1.05] = 22.75 mm!
    #     DIFFERENCE IS ONLY **0.86 mm** — AND ZERO CROSSINGS, ZERO VIAS!!
    #   Let's change U4 in placements above to `rot = 0`, and fine-tune DN by +0.86mm (just start DN's horizontal leg 0.43mm higher at Y=-6.44!) so |len(DP) - len(DN)| < 0.05 mm!!

    for p in placements:
        if p["ref"] == "U4":
            p["rotation"] = 0

    # Exact 100% planar, ZERO-VIA J1 <-> U4 USB bridges + length-matched U4 -> R9/R10 on Bottom (Layer 2)!
    #   USB_DP bridge: J1.A6 (+0.249,-11.326) -> DOWN inside J1 body (-12.40) -> LEFT -> J1.B6 (-0.749,-11.326) -> U4.6 (-0.950,-9.250)
    #   USB_DN bridge: J1.A7 (-0.249,-11.326) -> UP (-10.25) -> RIGHT -> (+0.749,-10.25) joins J1.B7 (+0.749,-11.326) -> U4.4 (+0.950,-9.250)
    #   Bridge delta: DP bridge is +1.06mm longer than DN bridge -> add +0.53mm to DN right excursion (X=+1.93) to match total to <0.05mm!
    j1_dp_bridge = [[0.249, -11.326], [0.249, -12.400], [-0.749, -12.400], [-0.749, -11.326], [-0.749, -10.250], [-0.950, -10.049], [-0.950, -9.250], [-0.950, -6.950]]
    j1_dn_b1     = [[-0.249, -11.326], [-0.249, -10.250], [0.749, -10.250]]
    j1_dn_b2     = [[0.749, -11.326], [0.749, -10.250], [0.950, -10.049], [0.950, -9.250], [0.950, -6.950]]

    usb_dp_pts = [
        [ -0.950, -6.950],
        [ -7.000, -6.950],
        [ -7.300, -6.650],
        [ -7.300,  1.770],
        [ -7.600,  2.070],
        [-11.380,  2.070],
        [-11.680,  2.370],
        [-11.680,  5.499],
        [-11.380,  5.799],
        [-10.152,  5.799],
    ]
    usb_dn_pts = [
        [  0.950, -6.950],
        [  0.950, -6.300],
        [  1.930, -6.300],
        [  1.930, -5.750],
        [ -6.520, -5.750],
        [ -6.820, -5.450],
        [ -6.820,  2.250],
        [ -7.120,  2.550],
        [-10.900,  2.550],
        [-11.200,  2.850],
        [-11.200,  3.700],
        [-10.900,  4.000],
        [-10.152,  4.000],
    ]

    # Clean 100% slot-clear, TH-clear, LED-clear VBUS routing:
    #   - 0.16mm pad escape from J1.A4B9/B4A9 -> widens to 0.25mm -> vias at (+-5.60, -12.00)
    #   - Top horizontal bus at Y=-14.20mm (clear of all J1 holes/slots)
    #   - U4.5 (0.00,-9.25) -> via (0.00,-8.10) -> Top wide-open LED midpoint corridor Y=-6.50 -> F1.1 via (-11.20,-9.00)!
    vbus_aio_bl1  = [[-2.400, -11.326], [-2.400, -10.000]]
    vbus_aio_bl2  = [[-2.400, -10.000], [-5.200, -10.000], [-5.600, -10.400], [-5.600, -12.000]]
    vbus_aio_br1  = [[ 2.400, -11.326], [ 2.400, -10.000]]
    vbus_aio_br2  = [[ 2.400, -10.000], [ 5.200, -10.000], [ 5.600, -10.400], [ 5.600, -12.000]]
    vbus_aio_u4   = [[ 0.000,  -9.250], [ 0.000,  -8.100]]
    vbus_aio_f1   = [[-11.200, -7.600], [-11.200, -9.000]]
    vbus_aio_top1 = [[ 5.600, -12.000], [ 5.600, -14.200], [-11.200, -14.200], [-11.200, -9.000]]
    vbus_aio_top2 = [[-5.600, -12.000], [-5.600, -14.200]]
    vbus_aio_top3 = [[ 0.000,  -8.100], [-3.300,  -8.100], [-3.300,  -6.500], [-11.200, -6.500], [-11.200, -9.000]]

    # Connect J1.A1B12 (-3.20,-11.33) & J1.B1A12 (+3.20,-11.33) OUTWARD to J1 shell THT GND tabs (outside slots & via-keep!)
    j1_gnd_l  = [[-3.200, -11.326], [-3.200, -10.500], [-4.850, -10.500], [-4.850, -12.093], [-4.326, -12.093], [-4.326, -16.274]]
    j1_gnd_r  = [[ 3.200, -11.326], [ 3.200, -10.500], [ 4.850, -10.500], [ 4.850, -12.093], [ 4.326, -12.093], [ 4.326, -16.274]]
    u4_gnd_st = [[ 0.000,  -6.951], [ 0.000,  -6.500]]

    manual_tracks = [] if place_only else [
        {"net": "ESP_USB_DP", "layer": 2, "widthMm": 0.30, "pts": esp_dp_pts},
        {"net": "ESP_USB_DN", "layer": 2, "widthMm": 0.30, "pts": esp_dn_pts},
        {"net": "USB_DP",     "layer": 2, "widthMm": 0.16, "pts": j1_dp_bridge},
        {"net": "USB_DN",     "layer": 2, "widthMm": 0.16, "pts": j1_dn_b1},
        {"net": "USB_DN",     "layer": 2, "widthMm": 0.16, "pts": j1_dn_b2},
        {"net": "USB_DP",     "layer": 2, "widthMm": 0.30, "pts": usb_dp_pts},
        {"net": "USB_DN",     "layer": 2, "widthMm": 0.30, "pts": usb_dn_pts},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.16, "pts": vbus_aio_bl1},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.25, "pts": vbus_aio_bl2},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.16, "pts": vbus_aio_br1},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.25, "pts": vbus_aio_br2},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.25, "pts": vbus_aio_u4},
        {"net": "VBUS",       "layer": 2, "widthMm": 0.35, "pts": vbus_aio_f1},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.35, "pts": vbus_aio_top1},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.35, "pts": vbus_aio_top2},
        {"net": "VBUS",       "layer": 1, "widthMm": 0.25, "pts": vbus_aio_top3},
        {"net": "GND",        "layer": 2, "widthMm": 0.25, "pts": j1_gnd_l},
        {"net": "GND",        "layer": 2, "widthMm": 0.25, "pts": j1_gnd_r},
        {"net": "GND",        "layer": 2, "widthMm": 0.25, "pts": u4_gnd_st},
    ]
    manual_vias = [] if place_only else [
        {"net": "VBUS", "xMm":  -5.600, "yMm": -12.000, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "VBUS", "xMm":   5.600, "yMm": -12.000, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "VBUS", "xMm":   0.000, "yMm":  -8.100, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "VBUS", "xMm": -11.200, "yMm":  -9.000, "holeMm": 0.31, "diaMm": 0.61},
        {"net": "GND",  "xMm":   0.000, "yMm":  -6.500, "holeMm": 0.31, "diaMm": 0.61},
    ]

    return {
        "boardName": "AIO_ESP32C3_TypeC",
        "pcbUuid": b["pcbUuid"],
        "widthMm": 25.0,
        "heightMm": 38.0,
        "optimization": 2,
        "skipRouting": place_only,
        "placements": placements,
        "mountingHoles": M2_BACKPLANE,
        "keepoutRegions": [
            {"name": "ESP32_ANTENNA_KEEPOUT", "layer": 12, "x0Mm": -7.8, "y0Mm": 13.10, "x1Mm": 7.8, "y1Mm": 19.0, "rules": [5, 6, 7]},
            {"name": "J1_SLOT_KEEP_L",        "layer": 12, "x0Mm": -3.60, "y0Mm": -13.30, "x1Mm": -2.00, "y1Mm": -11.90, "rules": [5]},
            {"name": "J1_SLOT_KEEP_R",        "layer": 12, "x0Mm":  2.00, "y0Mm": -13.30, "x1Mm":  3.60, "y1Mm": -11.90, "rules": [5]},
            {"name": "J1_SHELL_VIA_KEEP_L",   "layer": 12, "x0Mm": -4.65, "y0Mm": -11.65, "x1Mm": -3.80, "y1Mm": -10.70, "rules": [5]},
            {"name": "J1_SHELL_VIA_KEEP_R",   "layer": 12, "x0Mm":  3.80, "y0Mm": -11.65, "x1Mm":  4.65, "y1Mm": -10.70, "rules": [5]},
            {"name": "U1_THM_VIA_KEEP",       "layer": 12, "x0Mm":  1.70, "y0Mm":   8.70, "x1Mm":  3.40, "y1Mm":  10.60, "rules": [5]},
        ],
        "diffPairs": [
            {"name": "USB_DIFF", "p": "USB_DP", "n": "USB_DN"},
            {"name": "ESP_USB_DIFF", "p": "ESP_USB_DP", "n": "ESP_USB_DN"},
        ],
        "manualTracks": manual_tracks,
        "manualVias": manual_vias,
        "routeConfig": {
            "rules": {
                "clearance": 6.1,
                "padClearance": 6.1,
                "edge": 12.5,
                "holeToHole": 24,
                "width": 6.5,
                "via": {"d": 24, "h": 12},
            },
            "ground": {"stitch": {"when": "never"}},
            "skipNets": ["VBUS", "USB_DP", "USB_DN", "ESP_USB_DP", "ESP_USB_DN"],
            "classes": [
                {"name": "PWR5V",  "nets": ["+5V"], "width": 14, "clearance": 6.1},
                {"name": "PWR3V3", "nets": ["+3V3"], "width": 12, "clearance": 6.1},
                {"name": "GND_C",  "nets": ["GND"], "width": 8, "clearance": 6.1},
                {"name": "LED",    "nets": ["LED_K*"], "width": 7, "clearance": 6.1},
                {"name": "SIG",    "nets": ["*"], "width": 6.5, "clearance": 6.1},
            ],
            "keepExisting": True,
        },
        "pours": [] if place_only else [
            {"name": "GND_BOT", "net": "GND", "layer": 2, "x0Mm": -12.1, "y0Mm": -18.6, "x1Mm": 12.1, "y1Mm": 12.80, "priority": 1},
            {"name": "GND_TOP", "net": "GND", "layer": 1, "x0Mm": -12.1, "y0Mm": -18.6, "x1Mm": 12.1, "y1Mm": 12.80, "priority": 2},
        ],
        "inspectPinRefs": ["U1", "U2", "U3", "U4", "J1", "R1", "R9", "R10", "D1", "D12"],
        "exportArtifacts": not place_only,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="all", choices=["all", "Backplane_Cascade", "Master_ESP32C3_TypeC", "AIO_ESP32C3_TypeC"])
    ap.add_argument("--place-only", action="store_true")
    ns = ap.parse_args()

    verify_led_grid_vs_optics()
    meta = json.loads(META_JSON.read_text(encoding="utf-8"))
    builders = {
        "Backplane_Cascade": lambda m: spec_backplane_pcb(m),
        "Master_ESP32C3_TypeC": lambda m: spec_master_pcb(m, place_only=ns.place_only),
        "AIO_ESP32C3_TypeC": lambda m: spec_aio_pcb(m, place_only=ns.place_only),
    }
    targets = list(builders.keys()) if ns.board == "all" else [ns.board]

    for bname in targets:
        print(f"\n=== Building PCB: {bname} (place_only={ns.place_only}) ===")
        spec = builders[bname](meta)
        out_dir = LCEDA_DIR / bname.lower()
        res = invoke_js(
            PCB_JS,
            args=spec,
            timeout_ms=360000,
            save_exports_dir=out_dir,
            save_result_json=out_dir / f"{bname}_pcb_report.json",
        )
        drc_ok = res.get("drcBool")
        drc_det = res.get("drcDetail") or {}
        vs = drc_det.get("violations") or []
        summary = Counter((v.get("ruleName"), v.get("errorType"), v.get("obj1Type"), v.get("obj2Type")) for v in vs)
        rat = res.get("ratlines") or {}
        nl = res.get("netLengthsMm") or {}
        print(f"[{bname}] placed={res['placedCount']} lines={res['lineCount']} drcBool={drc_ok} totalViol={len(vs)} ratTotal={rat.get('total')}")
        if "USB_DP" in nl or "ESP_USB_DP" in nl:
            for k in ["USB_DP", "USB_DN", "ESP_USB_DP", "ESP_USB_DN"]:
                if k in nl: print(f"  netLen[{k}] = {nl[k]:.3f} mm")
            if "USB_DP" in nl and "USB_DN" in nl:
                print(f"  |dL(USB)| = {abs(nl['USB_DP'] - nl['USB_DN']):.3f} mm")
            if "ESP_USB_DP" in nl and "ESP_USB_DN" in nl:
                print(f"  |dL(ESP_USB)| = {abs(nl['ESP_USB_DP'] - nl['ESP_USB_DN']):.3f} mm")
        if summary:
            print("  DRC Breakdown:", dict(summary))


if __name__ == "__main__":
    main()
