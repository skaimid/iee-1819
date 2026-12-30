#!/usr/bin/env python3
"""
Builds Board 4 (Variant 3: AIO_XIAO_TypeC — 25.0 x 38.0 mm Seeed Studio XIAO
horizontal castellated SMD + right-side USB Type-C backplane) natively in LCEDA Pro
inside IEE-1819B-Replica without modifying the 3 existing verified boards.

Exports SCH & PCB PNG, BOM CSV, CPL CSV, Protel2 Netlist, Gerber ZIP, and DRC JSON
into hardware/lceda_pro/aio_xiao_typec/.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from lceda_run import invoke_js

REPO_ROOT = Path("/Users/rico/Desktop/iee-1819")
BOM_JSON = REPO_ROOT / "hardware" / "lceda_bom_verified.json"
MECH_JSON = REPO_ROOT / "hardware" / "pcb_xiao_mechanical_interface.json"
LCEDA_DIR = REPO_ROOT / "hardware" / "lceda_pro"
META_JSON = LCEDA_DIR / "project_meta.json"
OUT_DIR = LCEDA_DIR / "aio_xiao_typec"
SCH_JS = LCEDA_DIR / "scripts" / "build_schematic.js"
PCB_JS = LCEDA_DIR / "scripts" / "build_pcb.js"

LED_COORDS = [
    ("D1", -6.5, 9.75), ("D2", 0.0, 9.75), ("D3", 6.5, 9.75),
    ("D4", -6.5, 3.25), ("D5", 0.0, 3.25), ("D6", 6.5, 3.25),
    ("D7", -6.5, -3.25), ("D8", 0.0, -3.25), ("D9", 6.5, -3.25),
    ("D10", -6.5, -9.75), ("D11", 0.0, -9.75), ("D12", 6.5, -9.75),
]

M2_HOLES = [
    {"name": "H1", "xMm": -10.30, "yMm": -16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H2", "xMm": 10.30, "yMm": -16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H3", "xMm": -10.30, "yMm": 16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
    {"name": "H4", "xMm": 10.30, "yMm": 16.80, "drillMm": 2.20, "keepoutRadiusMm": 2.25},
]


def load_specs():
    bom = json.loads(BOM_JSON.read_text(encoding="utf-8"))
    meta = json.loads(META_JSON.read_text(encoding="utf-8"))
    mech = json.loads(MECH_JSON.read_text(encoding="utf-8"))
    return bom, meta, mech


def part_name(bom: dict, key: str) -> str:
    return bom["parts"][key]["name"]


def spec_xiao_sch(bom: dict, meta: dict) -> dict:
    b = meta["boards"]["AIO_XIAO_TypeC"]
    comps = []

    # 1. 12x 2835 LEDs in neat 4x3 array on right side (strictly above A4 title block Y>=260)
    for idx in range(12):
        r = idx // 3
        c = idx % 3
        comps.append({
            "ref": f"D{idx+1}",
            "name": part_name(bom, "led_2835_2700k"),
            "x": 700 + c * 145,
            "y": 720 - r * 140,
            "rotation": 90,
            "mirror": False,
            "pins": {"1": "+5V", "2": f"LED_K{idx}"},
        })

    # 2. U1 Seeed Studio XIAO (14-pad universal castellated SMD footprint C9900180491 -> zero underside pads!)
    # Cross-model safe GPIO mapping (XIAO ESP32C3 / ESP32C6 / ESP32S3):
    #   D1 (Pad 2) -> OE_N (+10k pull-up to +3V3)
    #   D3 (Pad 4) -> SPI_LATCH
    #   D4 (Pad 5) -> SPI_DATA
    #   D5 (Pad 6) -> SPI_CLK
    #   3V3 (Pad 12) -> +3V3, GND (Pad 13) -> GND, 5V (Pad 14) -> +5V
    #   All unused/strapping/UART0 pins explicitly NC
    xiao_pins = {
        "1": "NC",          # D0 (C3 GPIO2 / C6 GPIO0 strapping)
        "2": "OE_N",        # D1 (C3 GPIO3 / C6 GPIO1 / S3 GPIO2)
        "3": "NC",          # D2 (S3 GPIO3 JTAG strapping)
        "4": "SPI_LATCH",   # D3 (C3 GPIO5 / C6 GPIO21 / S3 GPIO4)
        "5": "SPI_DATA",    # D4 (C3 GPIO6 / C6 GPIO22 / S3 GPIO5)
        "6": "SPI_CLK",     # D5 (C3 GPIO7 / C6 GPIO23 / S3 GPIO6)
        "7": "NC",          # D6 (UART0 TX)
        "8": "NC",          # D7 (UART0 RX)
        "9": "NC",          # D8 (C3 GPIO8 strapping)
        "10": "NC",         # D9 (C3 GPIO9 BOOT strapping)
        "11": "NC",         # D10 (spare)
        "12": "+3V3",       # 3V3 regulated output
        "13": "GND",        # GND
        "14": "+5V",        # 5V USB VBUS output
    }
    comps.append({
        "ref": "U1",
        "name": "XIAO-RA4M1",  # LCEDA system library 14-pad universal castellated SMD (COMM-SMD_14P-L21.2-W17.8-P2.54-TL)
        "x": 270,
        "y": 670,
        "rotation": 0,
        "mirror": False,
        "addPowerFlags": False,
        "stubLen": 45,
        "pins": xiao_pins,
        "modifyProps": {
            "name": "Seeed XIAO ESP32C3/C6/S3 (LCSC: C18212168 / C20467913)",
            "manufacturer": "Seeed Studio",
            "manufacturerId": "113991054 (XIAO ESP32C3/C6/S3)",
            "supplier": "LCSC",
            "supplierId": "C18212168",
        },
    })

    # 3. U2 TM5020A (VDD=+3V3, 910R R_EXT -> 19.45mA <= 20mA datasheet limit)
    tm_pins = {
        "1": "GND",
        "2": "SPI_DATA",
        "3": "SPI_CLK",
        "4": "SPI_LATCH",
        "21": "OE_N",
        "22": "NC",
        "23": "REXT",
        "24": "+3V3",
    }
    for idx in range(12):
        tm_pins[str(5 + idx)] = f"LED_K{idx}"
    for unused in [17, 18, 19, 20]:
        tm_pins[str(unused)] = "NC"

    comps.append({
        "ref": "U2",
        "name": part_name(bom, "led_driver_tm5020a"),
        "x": 290,
        "y": 400,
        "rotation": 0,
        "mirror": False,
        "addPowerFlags": False,
        "pins": tm_pins,
    })

    # 4. 5x Passives in lower-left (X <= 420, strictly clear of A4 title block X>=460, Y<=200)
    # rotation=270 puts Pin 1 on TOP and Pin 2 on BOTTOM
    comps.extend([
        {
            "ref": "R1", "name": part_name(bom, "res_910r_0603"),
            "x": 100, "y": 180, "rotation": 270, "mirror": False,
            "pins": {"1": "REXT", "2": "GND"},
        },
        {
            "ref": "R2", "name": part_name(bom, "res_10k_0603"),
            "x": 180, "y": 180, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "OE_N"},
        },
        {
            "ref": "C1", "name": part_name(bom, "cap_10uf_0805"),
            "x": 260, "y": 180, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "C2", "name": part_name(bom, "cap_100nf_0603"),
            "x": 340, "y": 180, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "C3", "name": part_name(bom, "cap_100nf_0603"),
            "x": 410, "y": 180, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
    ])

    return {
        "projectId": meta["projectUuid"],
        "schematicName": b["schematicName"],
        "pageName": b["pageName"],
        "pageUuid": b["pageUuid"],
        "systemLibraryUuid": bom["systemLibraryUuid"],
        "boardName": "AIO_XIAO_TypeC",
        "components": comps,
    }


def spec_xiao_pcb(meta: dict) -> dict:
    b = meta["boards"]["AIO_XIAO_TypeC"]
    placements = []
    # Top layer (F.Cu, layer=1): 12x 2835 LEDs ONLY at exact 6.50mm pitch
    for ref, x, y in LED_COORDS:
        placements.append({"ref": ref, "xMm": x, "yMm": y, "layer": 1, "rotation": 0})

    # Bottom layer (B.Cu, layer=2):
    #   U1 XIAO horizontal (USB-C pointing +X -> rot=90 on layer=2):
    #     Body center (+2.00, -2.50) -> PCB X in [-8.50, +12.50], Y in [-11.40, +6.40]
    #     Top row (+Y=+6.14): D7(8)..5V(14) facing TM5020A; Bottom row (-Y=-11.14): D6(7)..D0(1)
    #   U2 TM5020A horizontal (rot=0 on layer=2):
    #     Center (0.00, +13.00) -> X in [-4.35, +4.35], Y in [+10.00, +16.00]
    #     Pin 1 (GND) = (-3.49, +15.59), Pin 24 (+3V3) = (-3.49, +10.41), Pin 23 (REXT) = (-2.86, +10.41)
    placements.extend([
        {"ref": "U1", "xMm": 2.00, "yMm": -2.50, "layer": 2, "rotation": 90},
        {"ref": "U2", "xMm": 0.00, "yMm": 13.00, "layer": 2, "rotation": 0},
        # Left of U2 (all strictly clear of H3 boss X<=-7.60/Y>=14.10, U2 courtyard X=-4.52, and U1 top pads Y<=7.64):
        #   C3 (100nF U2 VDD bypass): Pin 1 (+3V3) at (-5.45, +10.40) -> 1.96mm <= 2.00mm from U2 Pin 24!
        #   R1 (910R R_EXT): Pin 1 (REXT) at (-5.80, +12.25), Pin 2 (GND) at (-5.80, +13.75) -> Kelvin to U2 Pin 1!
        {"ref": "C3", "xMm": -6.15, "yMm": 10.40, "layer": 2, "rotation": 180},
        {"ref": "R1", "xMm": -5.80, "yMm": 13.00, "layer": 2, "rotation": 90},
        # Right of U2 (right above U1 Pin 12=+3V3, Pin 13=GND, Pin 14=+5V; clear of H4 boss X>=7.60/Y>=14.10):
        {"ref": "R2", "xMm": 5.80, "yMm": 10.40, "layer": 2, "rotation": 90},    # 10k OE_N pull-up to +3V3
        {"ref": "C1", "xMm": 8.80, "yMm": 10.00, "layer": 2, "rotation": 180},   # 10uF +5V bulk (Pin 1 +5V right, Pin 2 GND left)
        {"ref": "C2", "xMm": 8.80, "yMm": 12.20, "layer": 2, "rotation": 180},   # 100nF +5V HF bypass
    ])

    keepouts = [
        # Strict B.Cu keepout under XIAO body: ZERO tracks, ZERO vias, ZERO fills, ZERO pours
        # inside X in [-7.50, +11.50], Y in [-9.50, +4.50] on Bottom (layer=2)!
        {
            "name": "XIAO_BOTTOM_KEEPOUT",
            "layer": 2,
            "x0Mm": -7.50, "y0Mm": -9.50, "x1Mm": 11.50, "y1Mm": 4.50,
            "rules": [5, 6, 7],
        },
        # Left -X RF / IPEX antenna clearance zone:
        #   - ZERO Top & Bottom copper pours/fills across X in [-12.50, -8.50], Y in [-11.40, +6.40]
        #   - ZERO Bottom tracks/vias across X in [-12.50, -8.50], Y in [-11.40, +6.40]
        {
            "name": "XIAO_RF_KEEPOUT_POUR",
            "layer": 12,
            "x0Mm": -12.50, "y0Mm": -11.40, "x1Mm": -8.50, "y1Mm": 6.40,
            "rules": [6, 7],
        },
        {
            "name": "XIAO_RF_KEEPOUT_BOT",
            "layer": 2,
            "x0Mm": -12.50, "y0Mm": -11.40, "x1Mm": -8.50, "y1Mm": 6.40,
            "rules": [5, 6, 7],
        },
    ]

    # Deterministic pre-routed critical tracks:
    # 1. C3 100nF -> U2 Pin 24 (+3V3) direct 1.91mm bypass on Bottom
    # 2. R1 (910R) Kelvin ground directly to U2 Pin 1 (GND) on Bottom
    # 3. Fat 0.50mm +5V power feed from U1 Pin 14 (+9.62, +6.14) -> C1 -> C2 -> via (+9.80, +8.40) -> Top LED anode bus!
    #    LED 2835 anode (Pin 1) is at x_led + 1.077mm: cols at -5.423, +1.077, +7.577; rows at +9.75, +3.25, -3.25, -9.75
    manual_tracks = [
        # C3 -> U2 Pin 24 (+3V3)
        {"net": "+3V3", "layer": 2, "widthMm": 0.35, "pts": [[-5.45, 10.40], [-3.49, 10.41]]},
        # R1 Pin 2 (GND) -> U2 Pin 1 (GND) dedicated Kelvin ground trace
        {"net": "GND", "layer": 2, "widthMm": 0.30, "pts": [[-5.80, 13.75], [-5.80, 15.59], [-3.49, 15.59]]},
        # +5V 0.50mm on Bottom: U1 Pin 14 -> C1 Pin 1 -> C2 Pin 1 -> via (+9.80, +8.40)
        {"net": "+5V", "layer": 2, "widthMm": 0.50, "pts": [[9.62, 6.14], [9.80, 8.40], [9.80, 10.00], [9.50, 12.20]]},
        # +5V 0.50mm on Top: via (+9.80, +8.40) -> all 3 LED anode columns (x = +7.58, +1.08, -5.42)
        {"net": "+5V", "layer": 1, "widthMm": 0.50, "pts": [[9.80, 8.40], [7.58, 9.75], [7.58, 3.25], [7.58, -3.25], [7.58, -9.75]]},
        {"net": "+5V", "layer": 1, "widthMm": 0.50, "pts": [[7.58, -9.75], [7.58, -11.60], [1.08, -11.60], [1.08, -9.75], [1.08, -3.25], [1.08, 3.25], [1.08, 9.75]]},
        {"net": "+5V", "layer": 1, "widthMm": 0.50, "pts": [[1.08, -11.60], [-5.42, -11.60], [-5.42, -9.75], [-5.42, -3.25], [-5.42, 3.25], [-5.42, 9.75]]},
    ]
    manual_vias = [
        {"net": "+5V", "xMm": 9.80, "yMm": 8.40, "holeMm": 0.305, "diaMm": 0.610},
    ]

    pours = [
        # Top GND pour (excluding left RF zone via XIAO_RF_KEEPOUT)
        {"name": "GND_TOP", "net": "GND", "layer": 1, "x0Mm": -12.1, "y0Mm": -18.6, "x1Mm": 12.1, "y1Mm": 18.6, "priority": 1},
        # Bottom GND pour (excluding XIAO underside via XIAO_BOTTOM_KEEPOUT & left RF zone via XIAO_RF_KEEPOUT)
        {"name": "GND_BOT", "net": "GND", "layer": 2, "x0Mm": -12.1, "y0Mm": -18.6, "x1Mm": 12.1, "y1Mm": 18.6, "priority": 1},
    ]

    return {
        "boardName": "AIO_XIAO_TypeC",
        "pcbUuid": b["pcbUuid"],
        "widthMm": 25.0,
        "heightMm": 38.0,
        "placements": placements,
        "mountingHoles": M2_HOLES,
        "keepoutRegions": keepouts,
        "diffPairs": [],
        "manualTracks": manual_tracks,
        "manualVias": manual_vias,
        "pours": pours,
        "inspectPinRefs": ["U1", "U2", "R1", "R2", "C1", "C2", "C3"],
        "optimization": 1,
        "routeTimeoutSec": 120,
        "exportArtifacts": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sch", action="store_true")
    ap.add_argument("--pcb", action="store_true")
    ap.add_argument("--skip-routing", action="store_true")
    ns = ap.parse_args()
    if not ns.sch and not ns.pcb:
        ns.sch = True
        ns.pcb = True

    bom, meta, _ = load_specs()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if ns.sch:
        print("=== Building SCH: AIO_XIAO_TypeC ===")
        res = invoke_js(
            SCH_JS,
            args=spec_xiao_sch(bom, meta),
            timeout_ms=180000,
            save_exports_dir=OUT_DIR,
            save_result_json=OUT_DIR / "AIO_XIAO_TypeC_sch_report.json",
        )
        print(
            f"[SCH AIO_XIAO_TypeC] placed={res['placedCount']} drcBool={res['drcBool']} "
            f"violations={res['drcViolationCount']} wireErr={len(res['wireErrors'])} ncErr={len(res['ncErrors'])}"
        )

    if ns.pcb:
        print("=== Building PCB: AIO_XIAO_TypeC ===")
        pcb_args = spec_xiao_pcb(meta)
        if ns.skip_routing:
            pcb_args["skipRouting"] = True
            pcb_args["exportArtifacts"] = False
        res = invoke_js(
            PCB_JS,
            args=pcb_args,
            timeout_ms=240000,
            save_exports_dir=OUT_DIR if not ns.skip_routing else None,
            save_result_json=OUT_DIR / "AIO_XIAO_TypeC_pcb_report.json",
        )
        drc_cnt = res.get("drcDetail", {}).get("totalCount", "?")
        rats = res.get("ratlines")
        rat_cnt = len(rats) if isinstance(rats, list) else rats
        print(
            f"[PCB AIO_XIAO_TypeC] placed={res['placedCount']} drcBool={res['drcBool']} "
            f"drcViolations={drc_cnt} ratlines={rat_cnt} lines={res['lineCount']}"
        )


if __name__ == "__main__":
    main()
