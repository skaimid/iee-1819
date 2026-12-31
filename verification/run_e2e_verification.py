"""
Independent End-to-End Cross-Subsystem Verification Suite for the Modern IEE 1819-B Replica.

Audits all three engineering domains and their cross-domain interfaces:
  1. OpenPE Circuit & Electrical/Thermal Verification (hardware/)
  2. Approach A2 3D Snell Optical Physics Verification (optics/approach_a/)
  3. 3D-Printable Mechanical CAD, Collision & Printability Verification (mechanical/)
  4. End-to-End Dimensional & Coordinate Synchronization (PCB <-> Optics A2 <-> Mechanical CAD)

Outputs: verification/e2e_verification_results.json
"""

from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HW_DIR = PROJECT_ROOT / "hardware"
OPT_A_DIR = PROJECT_ROOT / "optics" / "approach_a"
MECH_DIR = PROJECT_ROOT / "mechanical"
VER_DIR = PROJECT_ROOT / "verification"


def verify_circuit_and_openpe() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    # 1. Verify OpenPE native KiCad 10 project files exist and carry generator="openpe"
    bp_pro = HW_DIR / "openpe_backplane" / "iee1819b_backplane.kicad_pro"
    bp_sch = HW_DIR / "openpe_backplane" / "iee1819b_backplane.kicad_sch"
    bp_pcb = HW_DIR / "openpe_backplane" / "iee1819b_backplane.kicad_pcb"
    ms_pro = HW_DIR / "openpe_master" / "iee1819b_master.kicad_pro"
    ms_pcb = HW_DIR / "openpe_master" / "iee1819b_master.kicad_pcb"

    files_ok = all(p.exists() for p in (bp_pro, bp_sch, bp_pcb, ms_pro, ms_pcb))
    bp_pcb_txt = bp_pcb.read_text(encoding="utf-8") if bp_pcb.exists() else ""
    ms_pcb_txt = ms_pcb.read_text(encoding="utf-8") if ms_pcb.exists() else ""

    openpe_header_ok = ('(generator "openpe")' in bp_pcb_txt) and ('(version 20260206)' in bp_pcb_txt)
    closed_edge_ok = (bp_pcb_txt.count('(layer "Edge.Cuts")') == 4) and (ms_pcb_txt.count('(layer "Edge.Cuts")') == 4)
    filled_zone_ok = ("(filled_polygon" in bp_pcb_txt) and ("(filled_polygon" in ms_pcb_txt)
    checks.append({"gate": "openpe_kicad10_native_format", "passed": files_ok and openpe_header_ok and closed_edge_ok and filled_zone_ok})

    # 2. Verify BOM & CPL completeness (explicit non-blank LCSC part # on every BOM line)
    for label, d in [("backplane", HW_DIR / "openpe_backplane"), ("master", HW_DIR / "openpe_master")]:
        bom_p = d / "BOM_JLCPCB.csv"
        cpl_p = d / "CPL_JLCPCB.csv"
        rows = list(csv.DictReader(bom_p.open(encoding="utf-8"))) if bom_p.exists() else []
        cpl_rows = list(csv.DictReader(cpl_p.open(encoding="utf-8"))) if cpl_p.exists() else []
        lcsc_ok = len(rows) > 0 and all(r.get("LCSC Part #", "").startswith("C") for r in rows)
        cpl_ok = len(cpl_rows) > 0
        checks.append({
            "gate": f"{label}_jlcpcb_bom_and_cpl",
            "bom_lines": len(rows),
            "cpl_parts": len(cpl_rows),
            "passed": lcsc_ok and cpl_ok,
        })

    # 3. Verify ngspice-47 electrical & thermal simulation results
    sim_p = HW_DIR / "sim" / "sim_results.json"
    sim = json.loads(sim_p.read_text(encoding="utf-8"))
    i_led = sim["measured_peak_led_current_ma"]
    ripple = sim["vcc_ripple_mv"]
    t_nom = sim["thermal_analysis"]["nominal_20pct_pwm_1ch"]["temp_c"]
    t_fault = sim["thermal_analysis"]["fault_100pct_2ch"]["temp_c"]
    elec_ok = (30.0 <= i_led <= 40.0) and (ripple < 50.0) and (t_nom < 40.0) and (t_fault < 60.0) and sim["thermal_analysis"]["thermal_pass"]
    checks.append({
        "gate": "ngspice47_electrical_and_thermal_safety",
        "i_led_ma": i_led,
        "vcc_ripple_mv": ripple,
        "t_nom_c": t_nom,
        "t_2ch_fault_c": t_fault,
        "passed": elec_ok,
    })

    # 4. Verify 3.3V->5V level shifter present on Master Baseboard BOM
    ms_bom = (HW_DIR / "openpe_master" / "BOM_JLCPCB.csv").read_text(encoding="utf-8")
    shifter_ok = "SN74AHCT125" in ms_bom and "C51423" in ms_bom
    checks.append({"gate": "master_3v3_to_5v_level_shifter_present", "passed": shifter_ok})

    # 5. Verify Variant 2 All-in-One Standalone ESP32-C3 Backplane (OpenPE KiCad 10 + BOM + ngspice-47)
    aio_d = HW_DIR / "openpe_aio_esp32"
    aio_ok = all((aio_d / f).exists() for f in ("iee1819b_aio_esp32.kicad_pro", "iee1819b_aio_esp32.kicad_sch", "iee1819b_aio_esp32.kicad_pcb", "BOM_JLCPCB.csv", "CPL_JLCPCB.csv"))
    aio_sim = json.loads((HW_DIR / "sim" / "aio_esp32_sim_results.json").read_text(encoding="utf-8"))
    aio_th_ok = bool(aio_sim["thermal_analysis"]["thermal_pass"]) and (30.0 <= aio_sim["measured_peak_led_current_ma"] <= 40.0)
    checks.append({
        "gate": "variant2_aio_esp32_openpe_and_thermal",
        "i_led_ma": aio_sim["measured_peak_led_current_ma"],
        "t_ntp_c": aio_sim["thermal_analysis"]["typical_ntp_clock_20pct_pwm"]["temp_c"],
        "t_stress_c": aio_sim["thermal_analysis"]["stress_wifi_plus_100pct_led"]["temp_c"],
        "passed": aio_ok and aio_th_ok,
    })

    return {"passed": all(c["passed"] for c in checks), "checks": checks}


def verify_optics_a2() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    # 1. Independently re-run raytrace_engine physics self-test (Snell's law + thick lens BFL + spherical aberration)
    py_exec = OPT_A_DIR / ".venv" / "bin" / "python"
    res = subprocess.run(
        [str(py_exec) if py_exec.exists() else sys.executable, str(OPT_A_DIR / "raytrace_engine.py")],
        capture_output=True, text=True, timeout=30
    )
    checks.append({
        "gate": "snell_engine_physics_self_test",
        "output": res.stdout.strip(),
        "passed": res.returncode == 0 and "[SELF-TEST PASS]" in res.stdout,
    })

    # 2. Audit optical_interface.json quantitative metrics
    opt = json.loads((OPT_A_DIR / "optical_interface.json").read_text(encoding="utf-8"))
    max_reg = max(c["reg_err_mm"] for c in opt["channels"])
    max_rms_c = max(c["rms_center_poly_mm"] for c in opt["channels"])
    min_h = min(c["screen_char_h_mm"] for c in opt["channels"])
    max_h = max(c["screen_char_h_mm"] for c in opt["channels"])
    xtalk_baffled = opt["crosstalk_verification"]["with_front_baffle_ghost_pct"]
    wall_inter = opt["micro_lens_prescription"]["min_inter_lens_wall_mm"]

    checks.append({
        "gate": "a2_registration_and_sharpness",
        "max_reg_err_mm": round(max_reg, 5),
        "max_center_poly_rms_mm": round(max_rms_c, 4),
        "char_height_range_mm": [round(min_h, 2), round(max_h, 2)],
        "passed": max_reg < 0.01 and max_rms_c < 0.25 and abs(max_h - min_h) < 0.15,
    })
    checks.append({
        "gate": "a2_zero_crosstalk_with_front_baffle",
        "ghost_pct": xtalk_baffled,
        "micro_lens_inter_wall_mm": wall_inter,
        "passed": xtalk_baffled <= 0.05 and wall_inter >= 0.80,
    })
    checks.append({
        "gate": "a2_mask_artwork_exists",
        "passed": (OPT_A_DIR / "mask_artwork_a.svg").exists() and (OPT_A_DIR / "mask_artwork_a.png").exists(),
    })

    # 3. Audit drop-in Monolithic Clear-Resin SLA 3x4 Micro-Lens Array optical report
    mono_p = OPT_A_DIR / "monolithic_resin_optical_report.json"
    mono_fig = OPT_A_DIR / "fig_monolithic_resin_verification.png"
    mono_rep = json.loads(mono_p.read_text(encoding="utf-8")) if mono_p.exists() else {}
    ms = mono_rep.get("summary_metrics", {})
    mp_res = mono_rep.get("monolithic_plate_prescription", {})
    mono_ok = bool(
        mono_rep.get("passed", False)
        and mono_fig.exists()
        and float(ms.get("max_reg_err_mm", 99.0)) <= 0.05
        and float(ms.get("max_rms_center_poly_mm", 99.0)) <= 0.20
        and float(ms.get("with_monolithic_front_baffle_ghost_pct", 99.0)) <= 0.05
    )
    checks.append({
        "gate": "a2_monolithic_clear_resin_lenslet_optics",
        "R2_mm": mp_res.get("R2_mm"),
        "dome_sag_mm": mp_res.get("dome_sag_mm"),
        "max_reg_err_mm": ms.get("max_reg_err_mm"),
        "max_rms_poly_mm": ms.get("max_rms_center_poly_mm"),
        "char_h_range_mm": ms.get("char_h_range_mm"),
        "ghost_pct": ms.get("with_monolithic_front_baffle_ghost_pct"),
        "passed": mono_ok,
    })

    return {"passed": all(c["passed"] for c in checks), "checks": checks}


def verify_cross_subsystem_alignment() -> Dict[str, Any]:
    pcb = json.loads((HW_DIR / "pcb_mechanical_interface.json").read_text(encoding="utf-8"))
    pcb_xiao = json.loads((HW_DIR / "pcb_xiao_mechanical_interface.json").read_text(encoding="utf-8"))
    opt = json.loads((OPT_A_DIR / "optical_interface.json").read_text(encoding="utf-8"))
    mech = json.loads((MECH_DIR / "assembly_manifest.json").read_text(encoding="utf-8"))

    # 1. Exact 12-LED XY alignment between PCB and Optics A2
    max_xy_err = 0.0
    for led, och in zip(pcb["leds"], opt["channels"]):
        err = math.hypot(led["x_mm"] - och["x"], led["y_mm"] - och["y"])
        max_xy_err = max(max_xy_err, err)

    # 1b. Exact 12-LED XY alignment between Variant 3 XIAO PCB and Optics A2
    max_xiao_xy_err = 0.0
    for led, och in zip(pcb_xiao["leds"], opt["channels"]):
        err = math.hypot(led["x_mm"] - och["x"], led["y_mm"] - och["y"])
        max_xiao_xy_err = max(max_xiao_xy_err, err)

    # 2. Exact Z-stack sync between Optics A2 and Mechanical CAD manifest
    asm_a = mech["assemblies"]["approach_a"]
    z_film_err = abs(asm_a["layer2_meta"]["z_film_seat"] + 0.02 - opt["z_coordinates_from_pcb_front_mm"]["film_plane"])
    z_scr_err = abs(asm_a["layer4_meta"]["z_screen_in"] - opt["z_coordinates_from_pcb_front_mm"]["screen_matte_surface"])
    synced_flags_ok = bool(mech["synced"]["pcb"] and mech["synced"]["approach_a"] and mech["synced"].get("pcb_xiao", False))

    # 2b. Variant 3 Layer 1 XIAO cavity & rear envelope sync against pcb_xiao_mechanical_interface.json
    xiao_part = mech["printable_parts"].get("layer1_pcb_carrier_xiao", {})
    xiao_meta = xiao_part.get("meta", {})
    xiao_env = pcb_xiao["rear_carrier_layer1_xiao_envelope"]
    xiao_z_sync = (
        abs(float(xiao_meta.get("z_cavity_floor", 0.0)) - float(xiao_env["z_cavity_floor_mm"])) < 1e-4
        and abs(float(xiao_meta.get("z_min", 0.0)) - float(xiao_env["z_rear_exterior_mm"])) < 1e-4
    )

    # 3. Verify integrated anti-ghosting front baffle flag in Layer 3
    l3_seats = asm_a["layer3_meta"]["lens_seats"]
    has_front_baffle = any(s.get("integrated_front_anti_ghosting_baffle", False) for s in l3_seats)

    checks = [
        {"gate": "pcb_vs_optics_12led_xy_alignment", "max_err_mm": round(max_xy_err, 6), "passed": max_xy_err < 1e-4},
        {"gate": "variant3_xiao_pcb_vs_optics_12led_xy_alignment", "max_err_mm": round(max_xiao_xy_err, 6), "passed": max_xiao_xy_err < 1e-4},
        {"gate": "optics_vs_cad_z_stack_alignment", "z_film_err_mm": round(z_film_err, 4), "z_screen_err_mm": round(z_scr_err, 4), "synced": synced_flags_ok, "passed": synced_flags_ok and z_film_err < 0.05 and z_scr_err < 0.05},
        {"gate": "variant3_xiao_cad_envelope_sync", "z_cavity_floor_mm": xiao_meta.get("z_cavity_floor"), "z_rear_mm": xiao_meta.get("z_min"), "passed": xiao_z_sync},
        {"gate": "cad_includes_front_antighost_baffle", "passed": has_front_baffle},
    ]
    return {"passed": all(c["passed"] for c in checks), "checks": checks}


def verify_mechanical_assembly() -> Dict[str, Any]:
    rep_p = MECH_DIR / "verification_report.json"
    rep = json.loads(rep_p.read_text(encoding="utf-8"))
    col_a = rep["collisions"]["approach_a"]
    col_4d = rep["collisions"]["ganged_4digit"]
    col_v3 = rep["collisions"]["variant3_aio_xiao_typec"]
    col_mono = rep["collisions"]["approach_a_monolithic_resin"]
    v3_usbc = rep["variant3_usbc_clearance"]
    v3_mesh = rep["mesh_integrity"]["layer1_pcb_carrier_xiao"]
    mono_ver = rep["monolithic_resin_verification"]
    opt_clr = rep["optical_clearance"]["approach_a"]
    opt_mono_clr = rep["optical_clearance"]["approach_a_monolithic_resin"]
    wc = rep["walls_and_clearances"]
    all_wt = all(
        m["watertight"] and m["manifold_edges_ok"] and m.get("single_body_ok", False) and m["fits_fdm_bed"]
        for m in rep["mesh_integrity"].values()
    )

    checks = [
        {"gate": "all_stls_watertight_manifold_single_body_bedfit", "part_count": len(rep["mesh_integrity"]), "max_bodies": max(m.get("connected_bodies", 0) for m in rep["mesh_integrity"].values()), "passed": all_wt},
        {"gate": "min_wall_ge_080_and_fdm_clearances", "min_wall_mm": wc["min_wall_mm"], "passed": wc["passed"]},
        {"gate": "single_module_a2_zero_collisions", "pairs_checked": col_a["total_pairs"], "collisions": col_a["collision_count"], "passed": col_a["passed"]},
        {"gate": "ganged_4digit_cradle_zero_collisions", "pairs_checked": col_4d["total_pairs"], "collisions": col_4d["collision_count"], "passed": col_4d["passed"]},
        {"gate": "variant3_xiao_stl_watertight_and_support_free", "watertight": v3_mesh["watertight"], "overhang_pct": v3_mesh["overhang_pct"], "supports_required": v3_usbc["printability"]["supports_required"], "passed": v3_mesh["passed"] and v3_usbc["printability"]["support_free_ok"]},
        {"gate": "variant3_xiao_full_assembly_zero_collisions", "part_count": col_v3["part_count"], "pairs_checked": col_v3["total_pairs"], "collisions": col_v3["collision_count"], "passed": col_v3["passed"]},
        {"gate": "variant3_xiao_usbc_shell_and_overmold_clearance", "shell_overlap_mm3": v3_usbc["usbc_shell_vs_layer1_overlap_mm3"], "overmold_overlap_mm3": v3_usbc["overmold_12x6p5_coaxial_vs_layer1_mm3"], "passed": v3_usbc["passed"]},
        {"gate": "monolithic_resin_lenslet_and_baffle_step_stl_support_free", "step_spheres": mono_ver["step_spherical_surface_count"], "domes_360_sym": mono_ver["all_12_domes_symmetric_360"], "jlc3dp_lens_min_mm": mono_ver["jlc3dp_min_extent_mm"], "jlc3dp_cover_min_mm": mono_ver["cover_jlc3dp_min_extent_mm"], "lens_bodies": mono_ver["lenslet_array_connected_bodies"], "baffle_bodies": mono_ver["front_baffle_connected_bodies"], "lens_tris": mono_ver["lenslet_array_triangles"], "supports_required": mono_ver["supports_required"], "passed": mono_ver["passed"] and mono_ver.get("jlc3dp_min_dim_ge_2mm_ok", False) and mono_ver.get("cover_jlc3dp_min_dim_ge_2mm_ok", False)},
        {"gate": "monolithic_resin_full_assembly_zero_collisions", "part_count": col_mono["part_count"], "pairs_checked": col_mono["total_pairs"], "collisions": col_mono["collision_count"], "passed": col_mono["passed"]},
        {"gate": "monolithic_resin_optical_cone_and_baffle_blocking", "blocked_active": opt_mono_clr["active_rays_blocked"], "xtalk_blocked_pct": opt_mono_clr["crosstalk_blocked_pct"], "passed": opt_mono_clr["passed"]},
        {"gate": "3d_optical_cone_and_100pct_baffle_blocking", "blocked_active": opt_clr["active_rays_blocked"], "xtalk_blocked_pct": opt_clr["crosstalk_blocked_pct"], "passed": opt_clr["passed"]},
    ]
    return {"passed": all(c["passed"] for c in checks) and rep["overall_pass"], "checks": checks}


def main() -> None:
    VER_DIR.mkdir(parents=True, exist_ok=True)
    results = {
        "circuit_openpe": verify_circuit_and_openpe(),
        "optics_a2": verify_optics_a2(),
        "cross_subsystem_sync": verify_cross_subsystem_alignment(),
        "mechanical_3d_assembly": verify_mechanical_assembly(),
    }
    overall = all(v["passed"] for v in results.values())
    results["overall_pass"] = overall

    out_p = VER_DIR / "e2e_verification_results.json"
    out_p.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("=" * 72)
    print(f"END-TO-END IEE 1819-B VERIFICATION MATRIX: {'ALL PASS' if overall else 'FAIL'}")
    print("=" * 72)
    for domain, d in results.items():
        if domain == "overall_pass":
            continue
        print(f"\n[{ 'PASS' if d['passed'] else 'FAIL' }] {domain}")
        for c in d["checks"]:
            print(f"   - {'PASS' if c['passed'] else 'FAIL'} | {c['gate']} | { {k:v for k,v in c.items() if k not in ('gate','passed')} }")

    sys.exit(0 if overall else 1)


if __name__ == "__main__":
    main()
