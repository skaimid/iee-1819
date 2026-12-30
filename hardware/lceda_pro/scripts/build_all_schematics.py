#!/usr/bin/env python3
"""
Builds all 3 native LCEDA Pro schematics for IEE-1819B-Replica using verified LCSC parts
from hardware/lceda_bom_verified.json and exports netlists, BOMs, and PNG screenshots.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from lceda_run import invoke_js

REPO_ROOT = Path("/Users/rico/Desktop/iee-1819")
BOM_JSON = REPO_ROOT / "hardware" / "lceda_bom_verified.json"
LCEDA_DIR = REPO_ROOT / "hardware" / "lceda_pro"
META_JSON = LCEDA_DIR / "project_meta.json"
SCH_JS = LCEDA_DIR / "scripts" / "build_schematic.js"


def load_specs():
    bom = json.loads(BOM_JSON.read_text(encoding="utf-8"))
    meta = json.loads(META_JSON.read_text(encoding="utf-8"))
    return bom, meta


def part_name(bom: dict, key: str) -> str:
    return bom["parts"][key]["name"]


def build_esp32_pins(io_map: dict[str, str]) -> dict[str, str]:
    pins: dict[str, str] = {}
    for p in [1, 2, 11, 14] + list(range(36, 54)):
        pins[str(p)] = "GND"
    pins["3"] = "+3V3"
    pins["5"] = "STRAPPING_GPIO2"
    pins["8"] = "ESP_EN"
    pins["22"] = "STRAPPING_GPIO8"
    pins["23"] = "ESP_BOOT"
    pins["26"] = "ESP_USB_DN"
    pins["27"] = "ESP_USB_DP"
    for pnum, net in io_map.items():
        pins[str(pnum)] = net
    for p in range(1, 54):
        if str(p) not in pins:
            pins[str(p)] = "NC"
    return pins


def spec_backplane(bom: dict, meta: dict) -> dict:
    b = meta["boards"]["Backplane_Cascade"]
    comps = []

    # 12x LEDs arranged neatly in a 4x3 schematic array on right side (strictly above title block Y>=260)
    for idx in range(12):
        r = idx // 3
        c = idx % 3
        comps.append({
            "ref": f"D{idx+1}",
            "name": part_name(bom, "led_2835_2700k"),
            "x": 690 + c * 150,
            "y": 720 - r * 140,
            "rotation": 90,
            "mirror": False,
            "pins": {"1": "+5V", "2": f"LED_K{idx}"},
        })

    # U1 TM5020A (5V logic) at center-left
    tm_pins = {
        "1": "GND", "2": "DATA_IN", "3": "SPI_CLK", "4": "SPI_LATCH",
        "21": "OE_N", "22": "DATA_OUT", "23": "REXT", "24": "+5V",
    }
    for idx in range(12):
        tm_pins[str(5 + idx)] = f"LED_K{idx}"
    for unused in [17, 18, 19, 20]:
        tm_pins[str(unused)] = "NC"

    comps.append({
        "ref": "U1",
        "name": part_name(bom, "led_driver_tm5020a"),
        "x": 420,
        "y": 530,
        "rotation": 0,
        "mirror": False,
        "addPowerFlags": False,
        "pins": tm_pins,
    })

    # Passives in lower-left (X <= 420, completely clear of A4 title block X>=460, Y<=200!)
    # rotation=270 puts Pin 1 on TOP (+5V/REXT) and Pin 2 on BOTTOM (GND/OE_N)
    comps.extend([
        {
            "ref": "R1", "name": part_name(bom, "res_536r_0603"),
            "x": 120, "y": 170, "rotation": 270, "mirror": False,
            "pins": {"1": "REXT", "2": "GND"},
        },
        {
            "ref": "R2", "name": part_name(bom, "res_10k_0603"),
            "x": 220, "y": 170, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "OE_N"},
        },
        {
            "ref": "C1", "name": part_name(bom, "cap_10uf_0805"),
            "x": 320, "y": 170, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "C2", "name": part_name(bom, "cap_100nf_0603"),
            "x": 400, "y": 170, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        # J1 Left Cascade IN & J2 Right Cascade OUT
        {
            "ref": "J1", "name": part_name(bom, "cascade_socket_1x6_smd_ra"),
            "x": 140, "y": 650, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "+5V", "2": "GND", "3": "SPI_CLK", "4": "DATA_IN", "5": "SPI_LATCH", "6": "OE_N"},
        },
        {
            "ref": "J2", "name": part_name(bom, "cascade_header_1x6_smd_ra"),
            "x": 140, "y": 420, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "+5V", "2": "GND", "3": "SPI_CLK", "4": "DATA_OUT", "5": "SPI_LATCH", "6": "OE_N"},
        },
    ])

    return {
        "projectId": meta["projectUuid"],
        "schematicName": b["schematicName"],
        "pageName": b["pageName"],
        "pageUuid": b["pageUuid"],
        "systemLibraryUuid": bom["systemLibraryUuid"],
        "boardName": "Backplane_Cascade",
        "components": comps,
    }


def spec_master(bom: dict, meta: dict) -> dict:
    b = meta["boards"]["Master_ESP32C3_TypeC"]
    # Title block occupies X>=460, Y<=200. Keep all X>=440 components at Y>=280!
    comps = [
        # USB-C J1 (Top-left)
        {
            "ref": "J1", "name": part_name(bom, "usb_c_16p"),
            "x": 130, "y": 650, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {
                "A1B12": "GND", "B1A12": "GND", "1": "GND", "2": "GND", "3": "GND", "4": "GND",
                "A4B9": "VBUS", "B4A9": "VBUS",
                "A5": "USB_CC1", "B5": "USB_CC2",
                "A6": "USB_DP", "B6": "USB_DP",
                "A7": "USB_DN", "B7": "USB_DN",
                "A8": "NC", "B8": "NC",
            },
        },
        # Dedicated 5.1k CC1 & CC2 pulldowns
        {
            "ref": "R4", "name": part_name(bom, "res_5k1_0603"),
            "x": 90, "y": 430, "rotation": 270, "mirror": False,
            "pins": {"1": "USB_CC1", "2": "GND"},
        },
        {
            "ref": "R5", "name": part_name(bom, "res_5k1_0603"),
            "x": 170, "y": 430, "rotation": 270, "mirror": False,
            "pins": {"1": "USB_CC2", "2": "GND"},
        },
        # USBLC6-2SC6 ESD + 2x 22R series resistors
        {
            "ref": "U4", "name": part_name(bom, "usb_esd_usblc6"),
            "x": 310, "y": 680, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VBUS"},
        },
        {
            "ref": "R9", "name": part_name(bom, "res_22r_0603"),
            "x": 330, "y": 540, "rotation": 0, "mirror": False,
            "pins": {"1": "USB_DP", "2": "ESP_USB_DP"},
        },
        {
            "ref": "R10", "name": part_name(bom, "res_22r_0603"),
            "x": 330, "y": 480, "rotation": 0, "mirror": False,
            "pins": {"1": "USB_DN", "2": "ESP_USB_DN"},
        },
        # Power Input & LDO (Bottom-left X<=420, clear of title block!)
        {
            "ref": "F1", "name": part_name(bom, "ptc_fuse_1_5a_1206"),
            "x": 110, "y": 280, "rotation": 0, "mirror": False,
            "pins": {"1": "VBUS", "2": "VBUS_FUSED"},
        },
        {
            "ref": "D1", "name": part_name(bom, "schottky_diode_ss34"),
            "x": 260, "y": 280, "rotation": 180, "mirror": False,
            "pins": {"2": "VBUS_FUSED", "1": "+5V"},
        },
        {
            "ref": "C1", "name": part_name(bom, "cap_470uf_16v_smd"),
            "x": 390, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "U2", "name": part_name(bom, "ldo_3v3_sot223"),
            "x": 140, "y": 140, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "GND", "2": "+3V3", "3": "+5V", "4": "+3V3"},
        },
        {
            "ref": "C2", "name": part_name(bom, "cap_22uf_0805"),
            "x": 260, "y": 140, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "C3", "name": part_name(bom, "cap_22uf_0805"),
            "x": 330, "y": 140, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
        {
            "ref": "C6", "name": part_name(bom, "cap_100nf_0603"),
            "x": 400, "y": 140, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
        # ESP32-C3-MINI-1-N4 (Center-top)
        {
            "ref": "U1", "name": part_name(bom, "mcu_esp32c3_mini"),
            "x": 580, "y": 560, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": build_esp32_pins({
                "18": "MCU_CLK", "19": "MCU_LATCH", "20": "MCU_DATA", "21": "MCU_OE_N",
            }),
        },
        # C7 10uF bulk + EN RC + Strapping Pull-ups (Y=300, strictly above title block!)
        {
            "ref": "C7", "name": part_name(bom, "cap_10uf_0805"),
            "x": 490, "y": 290, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
        {
            "ref": "R3", "name": part_name(bom, "res_10k_0603"),
            "x": 560, "y": 290, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "ESP_EN"},
        },
        {
            "ref": "C5", "name": part_name(bom, "cap_1uf_0603"),
            "x": 630, "y": 290, "rotation": 270, "mirror": False,
            "pins": {"1": "ESP_EN", "2": "GND"},
        },
        {
            "ref": "R6", "name": part_name(bom, "res_10k_0603"),
            "x": 700, "y": 290, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "STRAPPING_GPIO8"},
        },
        {
            "ref": "R7", "name": part_name(bom, "res_10k_0603"),
            "x": 770, "y": 290, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "ESP_BOOT"},
        },
        {
            "ref": "R8", "name": part_name(bom, "res_10k_0603"),
            "x": 840, "y": 290, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "STRAPPING_GPIO2"},
        },
        # RESET (SW1) & BOOT (SW2) Switches (Y=290 on right, clear of title block!)
        {
            "ref": "SW1", "name": part_name(bom, "sw_tact_5x5_smd"),
            "x": 960, "y": 320, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "ESP_EN", "2": "ESP_EN", "3": "GND", "4": "GND"},
        },
        {
            "ref": "SW2", "name": part_name(bom, "sw_tact_5x5_smd"),
            "x": 960, "y": 230, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "ESP_BOOT", "2": "ESP_BOOT", "3": "GND", "4": "GND"},
        },
        # SN74AHCT125PWR Level Shifter + Bypass + OE Pullup + Cascade Out J2 (Top-right)
        {
            "ref": "U3", "name": part_name(bom, "level_shifter_ahct125"),
            "x": 850, "y": 650, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {
                "1": "GND", "4": "GND", "10": "GND", "13": "GND", "7": "GND",
                "14": "+5V",
                "2": "MCU_CLK", "3": "BUS_CLK",
                "5": "MCU_DATA", "6": "BUS_DATA",
                "9": "MCU_LATCH", "8": "BUS_LATCH",
                "12": "MCU_OE_N", "11": "BUS_OE_N",
            },
        },
        {
            "ref": "C4", "name": part_name(bom, "cap_100nf_0603"),
            "x": 830, "y": 470, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "R11", "name": part_name(bom, "res_10k_0603"),
            "x": 910, "y": 470, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "BUS_OE_N"},
        },
        {
            "ref": "J2", "name": part_name(bom, "cascade_header_1x6_smd_ra"),
            "x": 1080, "y": 650, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "+5V", "2": "GND", "3": "BUS_CLK", "4": "BUS_DATA", "5": "BUS_LATCH", "6": "BUS_OE_N"},
        },
    ]

    return {
        "projectId": meta["projectUuid"],
        "schematicName": b["schematicName"],
        "pageName": b["pageName"],
        "pageUuid": b["pageUuid"],
        "systemLibraryUuid": bom["systemLibraryUuid"],
        "boardName": "Master_ESP32C3_TypeC",
        "components": comps,
    }


def spec_aio(bom: dict, meta: dict) -> dict:
    b = meta["boards"]["AIO_ESP32C3_TypeC"]
    comps = []

    # 12x LEDs on right side (Y>=320, strictly above title block!)
    for idx in range(12):
        r = idx // 3
        c = idx % 3
        comps.append({
            "ref": f"D{idx+1}",
            "name": part_name(bom, "led_2835_2700k"),
            "x": 910 + c * 95,
            "y": 730 - r * 120,
            "rotation": 90,
            "mirror": False,
            "pins": {"1": "+5V", "2": f"LED_K{idx}"},
        })

    # USB-C + ESD + 22R + CC1/CC2 (Top-left)
    comps.extend([
        {
            "ref": "J1", "name": part_name(bom, "usb_c_16p"),
            "x": 115, "y": 660, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {
                "A1B12": "GND", "B1A12": "GND", "1": "GND", "2": "GND", "3": "GND", "4": "GND",
                "A4B9": "VBUS", "B4A9": "VBUS",
                "A5": "USB_CC1", "B5": "USB_CC2",
                "A6": "USB_DP", "B6": "USB_DP",
                "A7": "USB_DN", "B7": "USB_DN",
                "A8": "NC", "B8": "NC",
            },
        },
        {
            "ref": "R4", "name": part_name(bom, "res_5k1_0603"),
            "x": 85, "y": 440, "rotation": 270, "mirror": False,
            "pins": {"1": "USB_CC1", "2": "GND"},
        },
        {
            "ref": "R5", "name": part_name(bom, "res_5k1_0603"),
            "x": 155, "y": 440, "rotation": 270, "mirror": False,
            "pins": {"1": "USB_CC2", "2": "GND"},
        },
        {
            "ref": "U4", "name": part_name(bom, "usb_esd_usblc6"),
            "x": 285, "y": 690, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VBUS"},
        },
        {
            "ref": "R9", "name": part_name(bom, "res_22r_0603"),
            "x": 285, "y": 540, "rotation": 0, "mirror": False,
            "pins": {"1": "USB_DP", "2": "ESP_USB_DP"},
        },
        {
            "ref": "R10", "name": part_name(bom, "res_22r_0603"),
            "x": 285, "y": 470, "rotation": 0, "mirror": False,
            "pins": {"1": "USB_DN", "2": "ESP_USB_DN"},
        },
        # Power Stage (Bottom-left X<=420, completely clear of title block!)
        {
            "ref": "F1", "name": part_name(bom, "ptc_fuse_1a_0805"),
            "x": 100, "y": 300, "rotation": 0, "mirror": False,
            "pins": {"1": "VBUS", "2": "+5V"},
        },
        {
            "ref": "U3", "name": part_name(bom, "ldo_3v3_sot23_5"),
            "x": 275, "y": 300, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": {"1": "+5V", "2": "GND", "3": "+5V", "4": "NC", "5": "+3V3"},
        },
        {
            "ref": "C2", "name": part_name(bom, "cap_22uf_0805"),
            "x": 90, "y": 150, "rotation": 270, "mirror": False,
            "pins": {"1": "+5V", "2": "GND"},
        },
        {
            "ref": "C1", "name": part_name(bom, "cap_22uf_0805"),
            "x": 165, "y": 150, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
        {
            "ref": "C4", "name": part_name(bom, "cap_100nf_0603"),
            "x": 240, "y": 150, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
        {
            "ref": "SW1", "name": part_name(bom, "sw_tact_3x4_smd"),
            "x": 360, "y": 190, "rotation": 0, "mirror": False,
            "pins": {"1": "ESP_EN", "2": "GND"},
        },
        {
            "ref": "SW2", "name": part_name(bom, "sw_tact_3x4_smd"),
            "x": 360, "y": 110, "rotation": 0, "mirror": False,
            "pins": {"1": "ESP_BOOT", "2": "GND"},
        },
        # U1 ESP32-C3-MINI-1-N4 (Center-top)
        {
            "ref": "U1", "name": part_name(bom, "mcu_esp32c3_mini"),
            "x": 500, "y": 580, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": build_esp32_pins({
                "18": "SPI_CLK", "19": "SPI_LATCH", "20": "SPI_DATA", "21": "OE_N",
            }),
        },
        # Pull-ups & TM5020A Passives (Y=290, strictly above title block!)
        {
            "ref": "R3", "name": part_name(bom, "res_10k_0603"),
            "x": 470, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "ESP_EN"},
        },
        {
            "ref": "C5", "name": part_name(bom, "cap_1uf_0603"),
            "x": 530, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "ESP_EN", "2": "GND"},
        },
        {
            "ref": "R6", "name": part_name(bom, "res_10k_0603"),
            "x": 590, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "STRAPPING_GPIO8"},
        },
        {
            "ref": "R7", "name": part_name(bom, "res_10k_0603"),
            "x": 650, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "ESP_BOOT"},
        },
        {
            "ref": "R8", "name": part_name(bom, "res_10k_0603"),
            "x": 710, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "STRAPPING_GPIO2"},
        },
    ])

    # U2 TM5020A (VDD = +3V3, LED anodes on +5V)
    tm_pins = {
        "1": "GND", "2": "SPI_DATA", "3": "SPI_CLK", "4": "SPI_LATCH",
        "21": "OE_N", "22": "NC", "23": "REXT", "24": "+3V3",
    }
    for idx in range(12):
        tm_pins[str(5 + idx)] = f"LED_K{idx}"
    for unused in [17, 18, 19, 20]:
        tm_pins[str(unused)] = "NC"

    comps.extend([
        {
            "ref": "U2", "name": part_name(bom, "led_driver_tm5020a"),
            "x": 730, "y": 580, "rotation": 0, "mirror": False, "addPowerFlags": False,
            "pins": tm_pins,
        },
        # R1 R_EXT = 910R 1% (C23264) -> 19.45mA @ VDD=3.3V
        {
            "ref": "R1", "name": part_name(bom, "res_910r_0603"),
            "x": 775, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "REXT", "2": "GND"},
        },
        {
            "ref": "R2", "name": part_name(bom, "res_10k_0603"),
            "x": 835, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "OE_N"},
        },
        {
            "ref": "C3", "name": part_name(bom, "cap_100nf_0603"),
            "x": 895, "y": 280, "rotation": 270, "mirror": False,
            "pins": {"1": "+3V3", "2": "GND"},
        },
    ])

    return {
        "projectId": meta["projectUuid"],
        "schematicName": b["schematicName"],
        "pageName": b["pageName"],
        "pageUuid": b["pageUuid"],
        "systemLibraryUuid": bom["systemLibraryUuid"],
        "boardName": "AIO_ESP32C3_TypeC",
        "components": comps,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="all", choices=["all", "Backplane_Cascade", "Master_ESP32C3_TypeC", "AIO_ESP32C3_TypeC"])
    ns = ap.parse_args()

    bom, meta = load_specs()
    builders = {
        "Backplane_Cascade": spec_backplane,
        "Master_ESP32C3_TypeC": spec_master,
        "AIO_ESP32C3_TypeC": spec_aio,
    }
    targets = list(builders.keys()) if ns.board == "all" else [ns.board]

    for bname in targets:
        print(f"\n=== Building Schematic: {bname} ===")
        spec = builders[bname](bom, meta)
        out_dir = LCEDA_DIR / bname.lower()
        res = invoke_js(
            SCH_JS,
            args=spec,
            timeout_ms=240000,
            save_exports_dir=out_dir,
            save_result_json=out_dir / f"{bname}_sch_report.json",
        )
        errs = [v for v in (res["drcViolations"] or []) if isinstance(v, dict) and v.get("type") in ("error", "fatalError")]
        warns = [v for v in (res["drcViolations"] or []) if isinstance(v, dict) and v.get("type") == "warn"]
        print(
            f"[{bname}] placed={res['placedCount']} errors={len(errs)} warns={len(warns)} "
            f"wireErrors={len(res['wireErrors'])} ncErrors={len(res['ncErrors'])}"
        )
        if errs or any(w.get("rule") != "ATTRMATCHCODE" for w in warns):
            print("DRC Details:", json.dumps(res["drcViolations"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
