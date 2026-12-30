# Independent LCEDA Pro Schematic & PCB Verification Report — IEE 1819-B Replica

- **Project:** `IEE-1819B-Replica` (`projectUuid`: `64379e0b7d334e5f8a7c69cd60ff3306`)
- **Auditor:** `@pcb-verifier` (Independent PCB & Schematic Verification Engineer)
- **Audit Method:** Live READ-ONLY inspection inside 嘉立创EDA(专业版) (`LCEDA-Pro` CLI V4.1.148) via [verify_lceda_boards.js](file:///Users/rico/Desktop/iee-1819/verification/verify_lceda_boards.js), independent Protel2 netlist & BOM/CPL/Gerber archive parsing, and visual inspection of all 6 exported schematic & PCB PNGs.
- **Reference Standards:**
  - [docs/pcb_design_guidelines.md](file:///Users/rico/Desktop/iee-1819/docs/pcb_design_guidelines.md)
  - [hardware/lceda_bom_verified.json](file:///Users/rico/Desktop/iee-1819/hardware/lceda_bom_verified.json)
  - [optics/approach_a/optical_interface.json](file:///Users/rico/Desktop/iee-1819/optics/approach_a/optical_interface.json)
  - [hardware/pcb_mechanical_interface.json](file:///Users/rico/Desktop/iee-1819/hardware/pcb_mechanical_interface.json) & [hardware/pcb_aio_mechanical_interface.json](file:///Users/rico/Desktop/iee-1819/hardware/pcb_aio_mechanical_interface.json)

---

## Executive Verdict: **APPROVED (100% PASS ACROSS ALL 3 BOARDS)**

| Audit Gate | `Backplane_Cascade` (V1) | `Master_ESP32C3_TypeC` (V1) | `AIO_ESP32C3_TypeC` (V2) | Status |
| :--- | :---: | :---: | :---: | :---: |
| **1. LCSC BOM Integrity** | 19/19 verified LCSC | 26/26 verified LCSC | 35/35 verified LCSC | **PASS** |
| **2. USB Type-C 16-pin (`C165948`)** | N/A (Cascade Bus) | Verified (`C165948`, 16 pads) | Verified (`C165948`, 16 pads) | **PASS** |
| **3. Schematic DRC (`SCH_Drc.check`)** | **0 errors** (1 benign attr warn) | **0 errors** (1 benign attr warn) | **0 errors** (1 benign attr warn) | **PASS** |
| **4. Netlist Critical Connections** | 100% verified (20 nets) | 100% verified (23 nets) | 100% verified (31 nets) | **PASS** |
| **5. PCB DRC (`PCB_Drc.check` + Detailed)** | **`drcPassed=true` (0 violations, 0 ratlines)** | **`drcPassed=true` (0 violations, 0 ratlines)** | **`drcPassed=true` (0 violations, 0 ratlines)** | **PASS** |
| **6. ESP32-C3 Antenna Keepout** | N/A | **0 lines, 0 vias, 0 pours, 0 comps** | **0 lines, 0 vias, 0 pours, 0 comps** | **PASS** |
| **7. USB D+/D- 90Ω Diff Pair (`ΔL ≤ 2.0 mm`)** | N/A | `W=0.35, S=0.18 mm`, 0 vias, **`|ΔL_total|=0.016 mm`** | `W=0.30, S=0.18 mm`, 0 vias, **`|ΔL_total|=0.004 mm`** | **PASS** |
| **8. Outline & Mechanical Dimensions** | `25.000 × 38.000 mm` | `72.000 × 32.000 mm` | `25.000 × 38.000 mm` | **PASS** |
| **9. Optical LED Grid (`< 0.05 mm`)** | 12/12 Top-only, **`0.0000 mm` max err** | N/A | 12/12 Top-only, **`0.0000 mm` max err** | **PASS** |
| **10. 4× Ø2.2 mm M2 NPTH Holes** | `(±10.300, ±16.800) mm` (`0.0000 mm` err) | `(±32.499, ±12.499) mm` (`0.0014 mm` err) | `(±10.300, ±16.800) mm` (`0.0000 mm` err) | **PASS** |
| **11. Manufacturing Exports (BOM/CPL/Gerber/PNG)** | 19 CPL rows, 16 Gerber files | 26 CPL rows, 15 Gerber files | 35 CPL rows, 16 Gerber files | **PASS** |

---

## 1. LCSC BOM & Library Integrity Audit

Every component on both live schematics (`SCH_PrimitiveComponent.getAll()`), live PCBs (`PCB_PrimitiveComponent.getAll()`), and exported BOM/CPL CSVs was cross-checked against [lceda_bom_verified.json](file:///Users/rico/Desktop/iee-1819/hardware/lceda_bom_verified.json):

- **Zero missing supplier IDs**, **zero unverified or obsolete legacy C-numbers** (all 8 legacy BOM defects from `#13` are resolved: `C36365`, `C7176094`, `C7128020`, `C20980`, `C495353`, `C72517`, `C23201`/`C23264`, `C22375376`).
- **USB Port Compliance:** Both `Master_ESP32C3_TypeC` and `AIO_ESP32C3_TypeC` strictly use `TYPE-C-31-M-12` (`C165948`, 16-pin SMD USB Type-C receptacle) paired with inline `USBLC6-2SC6` (`C7519`) ESD protection and `2× 22 Ω` (`C23345`) series termination resistors.
- **CPL Synchronization:** Exported Pick-and-Place CSV row counts match live PCB component counts 1-to-1 (`Backplane_Cascade`: 19/19, `Master_ESP32C3_TypeC`: 26/26, `AIO_ESP32C3_TypeC`: 35/35).

---

## 2. Schematic DRC & Protel2 Netlist Audit

Live `eda.sch_Drc.check(true, false, true)` executed across all 3 schematics reported **0 errors** (0 unconnected pins, 0 floating pins, 0 shorts, 0 duplicate designators). Each schematic reports 1 benign `type="warn"`, `rule="ATTRMATCHCODE"` formatting warning on standard LCSC library symbol attributes (non-electrical).

Independent parsing of all 3 exported Protel2 netlists confirmed every critical electrical connection:

### 2.1 `Backplane_Cascade` (`SCH_Backplane_Cascade`, 19 parts, 20 nets)
- **`U1` (`TM5020A`, `C2980109`):** `VDD(24)=+5V`, `GND(1)=GND`, `SDI(2)=DATA_IN`, `CLK(3)=SPI_CLK`, `LE(4)=SPI_LATCH`, `OE(21)=OE_N`, `SDO(22)=DATA_OUT`, `R-EXT(23)=REXT`.
- **LED Matrix (`D1`–`D12`, `C21639175`):** All 12 anodes (`Pin 1`) tied to `+5V`; all 12 cathodes (`Pin 2`) wired 1-to-1 to `U1` Pins `5..16` (`OUT0..OUT11`, including Pin 5 `OUTO`) via nets `LED_K0`–`LED_K11`.
- **Current Set & Blank Pull-Up:** `R1` (`536 Ω`, `C23201`, `33.0 mA @ 5V`) wired `REXT`–`GND`; `R2` (`10 kΩ`, `C25804`) wired `+5V`–`OE_N`.
- **Cascade Bus:** `J1` (`C7176094` left female socket) pins `1..6` = `['+5V', 'GND', 'SPI_CLK', 'DATA_IN', 'SPI_LATCH', 'OE_N']`; `J2` (`C7128020` right male header) pins `1..6` = `['+5V', 'GND', 'SPI_CLK', 'DATA_OUT', 'SPI_LATCH', 'OE_N']`.

### 2.2 `Master_ESP32C3_TypeC` (`SCH_Master_ESP32C3_TypeC`, 26 parts, 23 nets)
- **USB-C CC Pull-Downs:** `J1-A5` (`USB_CC1`) → `R4 (5.1 kΩ, C23186)` → `GND`; `J1-B5` (`USB_CC2`) → `R5 (5.1 kΩ, C23186)` → `GND`. Confirmed **strictly separate** (`USB_CC1 != USB_CC2`).
- **USB-C Power & Shield:** `A4B9`/`B4A9` = `VBUS` → `F1` (`1.5 A PTC, C495353`) → `VBUS_FUSED` → `D1` (`SS34, C8678`, Pin 2 Anode → Pin 1 Cathode) → `+5V`; `A1B12`/`B1A12` + shell tabs `1..4` = `GND`.
- **USB D+/D- Signal Chain:** `J1-A6/B6` (`USB_DP`) → `U4` (`USBLC6-2SC6`) Pin 1/6 → `R9 (22 Ω)` → `ESP_USB_DP` → `U1` Pin 27 (`GPIO19`); `J1-A7/B7` (`USB_DN`) → `U4` Pin 3/4 → `R10 (22 Ω)` → `ESP_USB_DN` → `U1` Pin 26 (`GPIO18`); `U4-2=GND`, `U4-5=VBUS`.
- **ESP32-C3 Strapping & Reset:** `GPIO2 (Pin 5)` → `R8 (10 kΩ)` → `+3V3`; `GPIO8 (Pin 22)` → `R6 (10 kΩ)` → `+3V3`; `GPIO9 (Pin 23)` → `R7 (10 kΩ)` → `+3V3` + `SW2 (BOOT)` → `GND`; `EN (Pin 8)` → `R3 (10 kΩ)` → `+3V3` + `C5 (1 µF)` → `GND` + `SW1 (RESET)` → `GND`.
- **LDO (`U2`, `AMS1117-3.3`, `C6186`):** `Pin 1=GND`, `Pin 2=+3V3`, `Pin 3=+5V`, **`Pin 4 (Tab)=+3V3`** (verified NOT tied to GND).
- **Level Shifter (`U3`, `SN74AHCT125PWR`, `C36365`):** All four `/OE` pins (`1, 4, 10, 13`) tied to `GND`; `Pin 7=GND`, `Pin 14=+5V`; Ch1–4 map `MCU_CLK/DATA/LATCH/OE_N` → `BUS_CLK/DATA/LATCH/OE_N` → `J2` (`C7128020`) pins `1..6` = `['+5V', 'GND', 'BUS_CLK', 'BUS_DATA', 'BUS_LATCH', 'BUS_OE_N']`; `R11 (10 kΩ)` pulls `BUS_OE_N` to `+5V`.

### 2.3 `AIO_ESP32C3_TypeC` (`SCH_AIO_ESP32C3_TypeC`, 35 parts, 31 nets)
- **USB-C, ESD, & CC1/CC2:** Separate `5.1 kΩ` pull-downs (`R4` on `USB_CC1`, `R5` on `USB_CC2`); `VBUS` → `F1 (1 A PTC, C20980)` → `+5V`; `USB_DP`/`USB_DN` → `U4 (USBLC6-2SC6)` → `R9`/`R10 (22 Ω)` → `U1` Pins `27 (GPIO19)` / `26 (GPIO18)`.
- **ESP32-C3 Strapping & Reset:** `GPIO2`, `GPIO8`, `GPIO9` each have external `10 kΩ` pull-ups (`R8`, `R6`, `R7`) to `+3V3` + `SW2 (BOOT)` on `GPIO9`; `EN` has `R3 (10 kΩ)` + `C5 (1 µF)` + `SW1 (RESET)`.
- **LDO (`U3`, `AP2112K-3.3TRG1`, `C51118`):** `VIN(1)=+5V`, `GND(2)=GND`, `EN(3)=+5V`, `NC(4)=unconnected`, `VOUT(5)=+3V3`.
- **Direct 3.3V TM5020A (`U2`, `C2980109`):** `VDD(24)=+3V3` (directly compatible with ESP32-C3 3.3V GPIOs: `IO4=SPI_CLK`, `IO5=SPI_LATCH`, `IO6=SPI_DATA`, `IO7=OE_N`), `R2 (10 kΩ)` pull-up on `OE_N` to `+3V3`, `R1 (910 Ω, C23264)` on `REXT`–`GND` (`I_OUT = 19.45 mA <= 20 mA` official datasheet limit at `VDD=3.3V`), and `OUT0..OUT11` → `D1..D12` cathodes (`+5V` anodes).

---

## 3. PCB DRC, Datasheet Layout, Differential Pair & Mechanical Alignment Audit

### 3.1 Live PCB DRC & Routing Completion
Live `eda.pcb_Drc.check(true, false, false)` and `eda.pcb_Drc.checkDetailed({ includeGroups: true })` returned **0 violations and 0 unrouted ratlines** on all 3 PCBs:

| Board | `drcPassed` | Total Violations | Non-Zero DRC Groups | Traces (`lines`) | Vias | Copper Pours | Keepout Regions |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Backplane_Cascade` | `true` | **0** | `[]` | 217 | 30 | 2 (`GND_TOP`, `GND_BOT`) | 4 (M2 holes) |
| `Master_ESP32C3_TypeC` | `true` | **0** | `[]` | 527 | 44 | 2 (`GND_TOP`, `GND_BOT`) | 9 (M2 + Ant + USB) |
| `AIO_ESP32C3_TypeC` | `true` | **0** | `[]` | 783 | 51 | 2 (`GND_TOP`, `GND_BOT`) | 10 (M2 + Ant + USB) |

Visual inspection of [Backplane_Cascade_PCB.png](file:///Users/rico/Desktop/iee-1819/hardware/lceda_pro/backplane_cascade/Backplane_Cascade_PCB.png), [Master_ESP32C3_TypeC_PCB.png](file:///Users/rico/Desktop/iee-1819/hardware/lceda_pro/master_esp32c3_typec/Master_ESP32C3_TypeC_PCB.png), and [AIO_ESP32C3_TypeC_PCB.png](file:///Users/rico/Desktop/iee-1819/hardware/lceda_pro/aio_esp32c3_typec/AIO_ESP32C3_TypeC_PCB.png) confirmed zero yellow DRC X-markers, clean copper pour clearances, and clean silkscreen/pad geometry.

### 3.2 ESP32-C3-MINI-1-N4 Antenna Keepout Verification
- **`Master_ESP32C3_TypeC`:** `U1` on Top (`layerId=1`) at `(-8.00, +4.90) mm, rot=0°`. Antenna zone `X ∈ [-14.6, -1.4] mm, Y ∈ [+10.1, +16.1] mm` is guarded by an all-layer keepout region (`X ∈ [-15.60, -0.40], Y ∈ [+10.20, +16.00] mm`). Live primitive audit: **0 lines, 0 vias, 0 copper pours, 0 components** inside antenna keepout.
- **`AIO_ESP32C3_TypeC`:** `U1` on Bottom (`layerId=2`) at `(0.00, +7.90) mm, rot=180°` (antenna flush with top board edge `Y = +19.00 mm`, matching `#13` offset calculation). Both `GND_TOP` and `GND_BOT` pours terminate cleanly at `Y = +12.80 mm`, reinforced by an all-layer keepout region (`X ∈ [-7.80, +7.80], Y ∈ [+13.10, +19.00] mm`). Live primitive audit: **0 lines, 0 vias, 0 copper pours, 0 components** inside antenna keepout (`[-6.6, +6.6] × [+13.1, +19.1] mm`).

### 3.3 USB 2.0 Full-Speed 90Ω Differential Pair Verification
| Board | Layer / Vias | Pair Width / Edge Spacing | `USB_DP` vs `USB_DN` | `ESP_USB_DP` vs `ESP_USB_DN` | Total `|ΔL|` (Gate `≤ 2.0 mm`) | Result |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Master_ESP32C3_TypeC`** | Top (`1`) / **0 vias** | `W = 0.35 mm`, `S = 0.180 mm` | `43.459` vs `43.501 mm` (`ΔL = 0.042 mm`) | `2.863` vs `2.837 mm` (`ΔL = 0.026 mm`) | **`0.016 mm`** (`46.322` vs `46.338 mm`) | **PASS** |
| **`AIO_ESP32C3_TypeC`** | Bottom (`2`) / **0 vias** | `W = 0.30 mm`, `S = 0.180 mm` | `31.909` vs `31.938 mm` (`ΔL = 0.029 mm`) | `3.061` vs `3.036 mm` (`ΔL = 0.025 mm`) | **`0.004 mm`** (`34.970` vs `34.974 mm`) | **PASS** |

Both boards route `USB_DP`/`USB_DN` cleanly side-by-side over an uninterrupted opposite-layer GND reference plane with zero layer-change vias, compact pad-to-ESD fanout (`J1` → `U4` `USBLC6-2SC6`), and precision length matching (`< 0.05 mm` per segment, `< 0.02 mm` end-to-end).

### 3.4 Exact Optical & Mechanical Alignment Verification
- **Board Outlines:**
  - `Backplane_Cascade`: Exact **`25.000 × 38.000 mm`**
  - `AIO_ESP32C3_TypeC`: Exact **`25.000 × 38.000 mm`**
  - `Master_ESP32C3_TypeC`: Exact **`72.000 × 32.000 mm`**
- **Top-Layer Optical Plane (`Backplane_Cascade` & `AIO_ESP32C3_TypeC`):**
  - **ONLY** the 12× Bridgelux 2835 LEDs (`D1`–`D12`, `C21639175`) occupy Top layer (`layerId = 1`); **0 other components** on Top (`0` non-LED parts).
  - All 12 LEDs match [optical_interface.json](file:///Users/rico/Desktop/iee-1819/optics/approach_a/optical_interface.json) (`X ∈ {-6.50, 0.00, +6.50} mm`, `Y ∈ {+9.75, +3.25, -3.25, -9.75} mm`) with **`0.0000 mm` maximum error** (gate `< 0.05 mm`).
- **4× M2 Mounting Holes (`Ø2.200 mm`, NPTH `metallization=false`):**
  - `Backplane_Cascade`: `H1–H4` at `(±10.300, ±16.800) mm`, `0.0000 mm` error, 4× all-layer keepout regions clear of copper & components.
  - `AIO_ESP32C3_TypeC`: `H1–H4` at `(±10.300, ±16.800) mm`, `0.0000 mm` error, 4× all-layer keepout regions clear of copper & components.
  - `Master_ESP32C3_TypeC`: `H1–H4` at `(±32.499, ±12.499) mm`, `0.0014 mm` error vs `(±32.50, ±12.50) mm`, 4× all-layer keepout regions clear of copper & components.

### 3.5 Decoupling & `R_EXT` Placement Audit (plus Non-Blocking Rev 1.1 Notes)
- **`Backplane_Cascade`:** `R1` (`R_EXT`) sits directly below `U1` (`4.99 mm` pad-to-pad to `U1.23`, `6.33 mm` single-layer Bottom trace, 0 vias, grounded directly into Bottom GND pour next to `U1.1`). `C2 (100 nF)` & `C1 (10 µF)` sit adjacent below `R1` on `+5V`/`GND`.
- **`Master_ESP32C3_TypeC`:** `C6 (100 nF)` (`5.20 mm`) & `C7 (10 µF)` (`6.04 mm`) sit adjacent to `U1.3 (+3V3)`; `C3 (22 µF)` sits `4.35 mm` from `U2.2 (+3V3)`; `C2 (22 µF)` & `C4 (100 nF)` decouple `+5V` near `U2` and `U3`; `U4 (USBLC6)` sits directly behind `J1`.
- **`AIO_ESP32C3_TypeC`:** `R1` (`R_EXT`) sits right next to `U2.23` (**`2.55 mm`** pad-to-pad, `4.57 mm` single-layer trace, 0 vias); `C4 (100 nF)` (`3.70 mm`) & `C1 (22 µF)` (`3.83 mm`) sit directly adjacent to `U1.3 (+3V3)` to absorb Wi-Fi TX bursts; `C2 (22 µF)` sits directly on `U3.1 (+5V)` (`0.00 mm` pad alignment); `U4 (USBLC6)` sits directly behind `J1`.
- **Non-Blocking Observation for Future Rev 1.1:** On `AIO_ESP32C3_TypeC`, `C1 (22 µF)` is placed right at the ESP32-C3 `3V3` pin (optimal for Wi-Fi burst transients) while `U3` (`AP2112K-3.3`) `VOUT` pin is on the opposite board edge (`22.5 mm` away, connected via `+3V3` trace to `C1/C3/C4`). While total ceramic output capacitance (`22.2 µF`) exceeds the AP2112K `1 µF` stability minimum and passes all DRC/electrical checks, a future Rev 1.1 could optionally add a local `1 µF` 0402/0603 cap within `2 mm` of `U3.5` for extra LDO transient margin.

---

## 4. Reproducible Verification Script

The standalone READ-ONLY LCEDA Pro verification script used for this audit is archived at:
- [verification/verify_lceda_boards.js](file:///Users/rico/Desktop/iee-1819/verification/verify_lceda_boards.js)

Run command:
```bash
"/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro" invoke \
  --session <SESSION_ID> --timeout 120000 \
  --code-file /Users/rico/Desktop/iee-1819/verification/verify_lceda_boards.js
```
