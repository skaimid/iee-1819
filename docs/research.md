# IEE 1819-B Rear-Projection Display Replica — Technical Research Report

**Project Root:** `/Users/rico/.gemini/antigravity/scratch/iee1819-b-replica`  
**Owner:** `@researcher`  
**Audience:** `@circuit-designer`, `@optics-a`, `@optics-b`, `@mech-cad`, `@verifier`  
**Companion Spec:** [`master_spec.json`](./master_spec.json)

---

## 1. Historical Baseline: Original IEE 10000-1819-B / Series 10 (0010)

### 1.1 Identification & Physical Envelope
The vintage **IEE (Industrial Electronic Engineers, Inc., Van Nuys, CA) Model `10000-1819-B`** belongs to the flagship **Series 10 / 0010 / 10000 "One-Plane" Rear-Projection Readout** family (core patent **U.S. Patent 3,041,600**, *"Character Projection Apparatus"*, D. G. Gumpertz & J. E. Hendricks, June 26, 1962; later aspherical lenslet refinements in **U.S. Patent 4,448,504**).

| Parameter | Vintage IEE Series 10 (`10000-1819-B`) | Modern Replica Target |
|---|---|---|
| Overall Envelope (W × H × D) | 39.7 mm × 57.2 mm × 136.5 mm (1-9/16" × 2.25" × 5-3/8") | **25.0 mm × 38.0 mm × ~55.0 mm** |
| Weight | ~340 g (12 oz) | ~35–55 g (3D-printed housing + PCB + lenses) |
| Channels | 12 independent lamp channels (3×4 grid) | **12 independent LED channels (3×4 grid)** |
| Viewing Screen / Character Height | 25.4 mm (1.00") digit on matte non-glare front screen | **14–18 mm** digit on ~19 × 27 mm active screen |
| Viewing Angle | 160° included angle (H & V) | ≥140–160° (matte diffuser / fine ground glass) |
| Typography | Mid-century geometric Gothic sans-serif (Futura Medium / MIL-STD-1472 instrument style, open counters, uniform stroke) | Same retro Gothic sans-serif, high-contrast negative film |

### 1.2 Original GE / MS 1819 Incandescent Lamp Characteristics
The `-1819-B` suffix designates the factory **1819 miniature incandescent lamp** and standard message/numeral reticle set (`B`):
- **Electrical:** 28 V DC/AC, **40 mA (0.04 A)**, **1.12 W** per active lamp.
- **Photometric:** ~0.34 MSCP (**~4.27 lumens** total spherical flux), warm ~2400–2700 K tungsten spectrum, CRI ~100.
- **Mechanical:** T-3¼ glass envelope (Ø11.0 mm × 30.2 mm MOL), BA9s miniature bayonet base, C-2F filament, 15.9 mm light center length (LCL), 2,500 h rated life.
- **Replica Implication:** A modern 2835 warm-white LED (2700 K, CRI > 95) driven at just **30–40 mA (~0.10–0.12 W)** emits **12–20 lumens** into a forward 120° Lambertian hemisphere—delivering **>3× higher usable forward flux** at **<11% of the heat** and >50,000 h life.

### 1.3 How the Optical Train Projects 12 Off-Axis Reticles onto One Shared Center
> **Critical Optical Law:** A naive single centered projection lens CANNOT merge 12 off-axis reticles onto a single screen center. By Gauss's thin-lens imaging law, a single objective centered at $(0,0)$ maps a reticle at $(x_i, y_i)$ to screen position $(-M x_i, -M y_i)$ regardless of condenser illumination angle. Converging all 12 channels onto $(0,0)$ requires **per-channel optical deflection** after or at the reticle plane.

There are **two physically valid architectures** for our optics teams (`@optics-a` and `@optics-b`) to model, raytrace, and compare:

#### Architecture A — Original IEE Style: Condenser Lenslet Array + Reticle + Decentered Projection Lenslet Array
- **Stack (rear to front):** 12 LEDs (pitch $P_s$) → honeycomb light baffle → 12 condenser lenslets (pitch $P_c \approx P_s$) → 12-cell negative reticle film (pitch $P_r$) → **12 decentered projection lenslets** (pitch $P_p < P_r$) → viewing screen.
- **Centering Condition:** For reticle-to-projection-lens distance $u$, lens-to-screen distance $v$, and magnification $M = v/u$, the optical center $(x_{L,i}, y_{L,i})$ of projection lenslet $i$ must be shifted **inward** toward the module axis relative to reticle center $(x_i, y_i)$:
  $$(x_{L,i}, y_{L,i}) = \frac{v}{u + v}(x_i, y_i) = \frac{M}{M + 1}(x_i, y_i) \implies P_p = P_r \frac{M}{M+1}$$
- **COTS Constraint:** Because $P_p < P_r$, at $P_r = 6.5\text{ mm}$ and $M = 2.5$, $P_p = 4.64\text{ mm}$ (or at $P_r = 7.0\text{ mm}, M = 3.0$, $P_p = 5.25\text{ mm}$). Thus **Ø6 mm circular COTS lenses cannot sit in the decentered projection plane without overlapping** unless either (a) smaller **Ø4–5 mm** COTS micro-lenses are used for the projection layer while Ø6 mm is used for condensers, or (b) lenslets are edge-trimmed / custom resin-molded.
- **Pros:** Authentic IEE 0010/10000 principle; no large Ø25 mm front lens needed; short Z-depth (~48–55 mm) possible; low cross-talk if each lenslet has an exit stop.
- **Cons:** Tight mechanical alignment on 12 decentered axes; outer corners experience oblique incidence and slight keystone/field curvature.

#### Architecture B — Infinity-Corrected Compound Array: 12× Ø6 mm Collimator Lenslets + 1× Ø25 mm Shared Objective Lens
- **Stack (rear to front):** 12 LEDs + diffuser/baffle (pitch $P_r = 6.5\text{–}7.0\text{ mm}$) → 12-cell negative reticle film (pitch $P_r$) → **12× COTS Ø6 mm collimator lenslets** ($f_1 = 10\text{–}12\text{ mm}$, placed at distance $u_1 = f_1$ in front of the reticle, **centered on each reticle with ZERO decentering**, $P_1 = P_r$) → **1× COTS Ø22–25 mm shared objective lens** ($f_2 = 25\text{–}30\text{ mm}$, centered on module axis) → viewing screen at back focal plane ($v_2 = f_2$).
- **Centering Proof:** Every point $(\Delta x, \Delta y)$ relative to reticle center $(x_i, y_i)$ leaves collimator lenslet $i$ as a parallel collimated bundle at angle $(\alpha_x, \alpha_y) = (-\Delta x/f_1, -\Delta y/f_1)$, **independent of $(x_i, y_i)$**. The shared main lens focuses every parallel bundle of angle $(\alpha_x, \alpha_y)$ to the exact same screen coordinate $(-\frac{f_2}{f_1}\Delta x, -\frac{f_2}{f_1}\Delta y)$, automatically superimposing all 12 channels at $(0, 0)$ with magnification:
  $$M = \frac{f_2}{f_1}$$
- **COTS Fit & Z-Budget Check:**
  - $P_1 = P_r = 6.5\text{ mm}$ cleanly accommodates **Ø6.0 mm** COTS lenses with 0.5 mm inter-cell walls (or 1.0 mm walls at $P_r = 7.0\text{ mm}$).
  - With $f_1 = 10\text{ mm}$ and $f_2 = 25\text{ mm}$: $M = 2.5\times$ (5.5 mm reticle glyph → 13.75 mm screen glyph; or $f_2 = 28\text{–}30\text{ mm} \implies 15.4\text{–}16.5\text{ mm}$).
  - Total Z-length: LED/diffuser (`6 mm`) + $f_1$ (`10–12 mm`) + gap/lens (`7–9 mm`) + $f_2$ (`25–28 mm`) + screen (`2 mm`) = **`~50–57 mm`**.
- **Watch-out for `@optics-b`:** At $P_r = 6.5\text{ mm}$, the 4 corner lenslets sit at radial distance $r_{\max} = \sqrt{6.5^2 + 9.75^2} = 11.72\text{ mm}$ (outer edge 14.7 mm). A Ø25 mm lens ($R = 12.5\text{ mm}$, clear aperture ~23–24 mm) will **partially vignette the 4 corner channels** and introduce off-axis spherical aberration / coma unless analyzed carefully (e.g., tightening Y-pitch slightly to `6.0–6.2 mm` so $r_{\max} \le 11.1\text{ mm}$, adding small inward chief-ray tilt, or choosing a biconvex/aspheric Ø25 mm element).

### 1.4 Notable Modern DIY Replicas & Lessons Learned
- **Industrial Alchemy & Hackaday Teardowns** (*"Retro Rear-Projection Numeric Display Gets A Teardown"*): Highlight that matte-black opaque channel baffles between LEDs and reticles are mandatory—even 1% stray light causes ghost digits on the frosted screen.
- **DIY Projector Clocks (`shufps/diy-projector-clock`, Thomas Pototschnig Hackaday build):** Confirm that desktop inkjet/laser transparency film lacks sufficient black opacity (OD ~1.2–1.8), causing severe grey background glow; professional high-DPI **silver-halide phototypesetting film (OD ≥ 4.0)** solves contrast completely.
- **Screen Ghosting Lesson:** Using thick double-sided frosted acrylic blurs edges across the 1.5–2.0 mm substrate thickness. Placing the diffusing surface **on the exact rear focal plane** (either single-sided fine-etched glass facing inward, or thin 0.1 mm matte drafting film laminated behind clear 1.5 mm acrylic) maximizes perceived sharpness.

---

## 2. OpenPE (`Open-Power-Electronics/OpenPE`) Technical Assessment

Inspected directly from `https://github.com/Open-Power-Electronics/OpenPE` (v0.3.0, Apache-2.0, authored by contributors from UC Berkeley, UCLA, MIT, Glasgow, TU/e, Westlake).

### 2.1 Architecture & Native File Format
- **Stack:** Electron + Next.js desktop studio with a compiled Rust-to-WASM PCB geometry engine, bundled **Open CASCADE** (3D CAD/STEP), **ngspice 47** (SPICE), **Pulsim**, and **Gmsh + Elmer** (FEM thermal).
- **Native Format (NOT JLCEDA):** Operates directly on **native KiCad 10 project files** (`.kicad_pro`, `.kicad_sch`, `.kicad_pcb` with KiCad 10 board stamp `20260206`) plus optional FreeCAD `.FCStd` files for 3D enclosure/assembly modeling. Preserves untouched native bytes on Save and works without installing KiCad.
- **JLCEDA Compatibility:** OpenPE does **not** read or write JLCEDA/EasyEDA `.epro`/`.json` files natively, **but** it has first-class **JLCPCB manufacturing export** directly from KiCad 10 projects (and KiCad 10 files can be imported into JLCEDA Pro if desired).

### 2.2 Supported Capabilities & Manufacturing Exports
| Feature / Plugin | Capabilities | Key Limits / Caveats for `@circuit-designer` |
|---|---|---|
| **Manufacturing Export** (`lib/manufacturing-export.ts`) | Exports **Gerber X2** (metric 6.6), **Excellon Drill ZIP** (PTH/NPTH + G85 slots), **Stencil Gerber ZIP**, **BOM CSV**, **Placement/CPL CSV**, **Board-outline DXF**, and an all-in-one **JLCPCB ZIP**. | • Requires a **closed unambiguous `Edge.Cuts` outline** and **saved zone fills**.<br>• **BOM requires explicit non-blank LCSC C-numbers** on every non-DNP footprint (never auto-guesses).<br>• **CPL does NOT apply JLCPCB package rotation/centroid corrections**—must inspect JLCPCB SMT preview.<br>• Rejects non-ASCII/out-of-range silkscreen glyphs (pinned to KiCad Newstroke U+0020–U+03FF), dashed silkscreen, nonzero minimum mask web, and via plugging/capping flags. |
| **SPICE Plugin** | Bundled **ngspice 47** (XSPICE/KLU/OpenMP); runs transients on `#SPICE`-tagged parts (`method=gear`, `reltol=0.005`, auto-retry `itl4=1000`). | Requires project-local `.lib` sidecars for non-generic ICs; not a replacement for bench validation. |
| **Power Integrity Plugin** | Solves DC IR voltage drop, load voltages, copper loss, and per-layer current density maps. | Supports 1 ideal source and **up to 16 constant-current loads**—ideal for our 12-channel LED backplane! |
| **Layout Thermal Plugin** | Steady-state PCB temperature via Gmsh + Elmer. | Estimates **PCB board temperature** only (no IC junction temperature or forced-airflow model). |
| **ERC / DRC / ARC & EMC** | Read-only ERC, DRC, Assembly Rule Check, copper parasitics extraction, heuristic EMC review. | Not full KiCad DRC parity; cross-check final Gerbers with KiCad CLI / JLCPCB DFM. |
| **Agent Integration** | Detects local CLIs (Antigravity, Claude Code, Codex, DeepSeek) via Settings → Agents for scoped project edits. | Desktop GUI app (no headless CLI generator). |

### 2.3 Installation & Workflow Recommendation
- **Install:** Prebuilt installers for **macOS arm64**, Windows x64, and Linux x64 via [GitHub Releases](https://github.com/Open-Power-Electronics/OpenPE/releases) (macOS beta is unsigned → approve via *System Settings → Privacy & Security → Open Anyway*). Source build requires Node.js 24 + Rust ≥1.92 (`wasm32-unknown-unknown`).
- **Actionable Guidance for `@circuit-designer`:** Author native **KiCad 10** schematics/PCBs (`.kicad_pro`, `.kicad_sch`, `.kicad_pcb` with `20260206` format stamp and explicit `LCSC` property on every component), validate electrical behavior in **ngspice**, and keep `Edge.Cuts`, zone fills, and silkscreen strictly compliant with OpenPE's manufacturing exporter so the project opens cleanly in OpenPE for Power Integrity / Thermal analysis and one-click JLCPCB ZIP export.

---

## 3. Verified COTS Components (LCSC / JLCEDA / Taobao)

### 3.1 Warm-White High-CRI LEDs (2700 K–3000 K, CRI > 90)
| Role | Part Number | Package & Dimensions | Key Specs | LCSC Code | Notes |
|---|---|---|---|---|---|
| **Primary (Recommended)** | **Bridgelux Thrive 2835** `BXEN-27S-11M-3C-00-0-3` | SMD 2835 (`2.8 × 3.5 × 0.7 mm`) | 2700 K, **CRI ≥ 95 (typ. 97)**, $V_F \approx 2.85\text{–}3.1\text{ V}$, up to 150 mA | **`C21639175`** | Full-spectrum incandescent warmth; low 0.7 mm profile; 12–20 lm @ 35 mA. |
| **Second Source (2835)** | **ams-OSRAM DURIS E 2835** `GW JTLPS1.CM-JLKL-XX58-1-150-R33` | SMD 2835 (`2.8 × 3.5 × 0.7 mm`) | 2700 K, 3 V class, 150 mA max (`.KM`/`.CM` series, verify Ra90 bin) | **`C17614758`** | Widely stocked; alternatives `C17297932` / `C2899373`. |
| **Second Source (2835)** | **Cree J Series 2835** `JE2835AWT-00-0000-000A0ZF627E` | SMD 2835 (`2.8 × 3.5 × 0.7 mm`) | 2700 K, 3 V class, CRI 90/95 Fidelity series | Search MPN on LCSC | Tight color binning across 12 channels. |
| **Alt 3535 (Higher Power)** | **Lumileds LUXEON 3535L** `L130-2790003000W21` | SMD 3535 (`3.5 × 3.5 × 0.8 mm`) | 2700 K, **CRI ≥ 90**, 3 V class, up to 200 mA | Search MPN on LCSC | Larger pad footprint; use only if >150 mA needed. |

> **Why 2835 over 3535:** Inside a 6.5 mm × 6.5 mm optical cell, a `2.8 × 3.5 mm` 2835 LED leaves ≥1.5 mm baffle wall clearance around the emitter, keeps height to 0.7 mm, and runs cool at 30–40 mA (~0.11 W per lit digit).

### 3.2 Constant-Current SPI LED Drivers (Backplane PCB: 25 mm × 38 mm)
All 12 LEDs mount on the **Front (`F.Cu`)** of the `25.0 × 38.0 mm` PCB; the driver IC, `R_EXT`, decoupling cap, and two **2.54 mm 6-pin cascade headers** mount on the **Back (`B.Cu`)**.

| Option | Part Number | Channels & Package | Max Current / Ch | LCSC Code | Fit & Trade-offs on 25 × 38 mm PCB |
|---|---|---|---|---|---|
| **Primary (Best Fit & Cost)** | **Titan Micro TM5020A** | **16-ch CC**, SSOP-24-150mil (`8.65 × 3.9 mm` body, `6.0 mm` span) | 3–45 mA (1× `R_EXT`) | **`C2980109`** | **Single chip drives all 12 channels** (4 unused); 25 MHz SPI + Latch + OE PWM; ultra-cheap on JLCPCB; leaves abundant room for 6-pin IN/OUT cascade headers. |
| **Primary (TI Precision Alt)** | **TI TLC59282DBQR** / **TLC59281DBQR** | **16-ch CC**, SSOP-24/QSOP-24 (`8.65 × 3.9 mm`) | 45 mA (`59282`) / 35 mA (`59281`) | **`C129352`** (`59282`) / **`C575554`** (`59281`) | ±1% channel accuracy, 35 MHz SPI, up to 17 V LED rail, pin-compatible footprint class with TM5020A. |
| **Drop-in Macroblock Alt** | **MBI5034** (upgrade for MBI5026) | **16-ch CC**, SSOP-24 / SOP-24 | 3–45 mA | **`C110098`** | Direct modern replacement for legacy MBI5026 with better availability on LCSC. |
| **High-Current Fallback (2× IC)** | **2× TI TLC5916IDR** (or `IPWR`) | 8-ch CC each (16 total), SOIC-16 (`9.9 × 3.9 mm`) / TSSOP-16 (`5.0 × 4.4 mm`) | **3–120 mA** | **`C90107`** (SOIC-16) / `C133955` (PDIP-16) | Use ONLY if optics require >45 mA per LED (e.g., 60–100 mA); requires 2 ICs + 2 `R_EXT` on tight backplane. |
| **Budget Shift Reg (Not Rec.)** | **2× TI SN74HC595PWR** + 12× R | 8-bit logic shift reg, TSSOP-16 (`5.0 × 4.4 mm`) | ~15–20 mA (70 mA chip max) | **`C273642`** (TSSOP-16) / **`C10092`** (SOIC-16) | Brightness drifts with $V_{CC}$/$V_F$; requires 12 resistors (or 12 transistors); inferior to single-chip TM5020A/TLC59282. |

> **CRITICAL Electrical Warning for `@circuit-designer` (`V_CC` vs `3.3 V` ESP32 Logic):**
> - A 2835 warm-white LED has $V_F \approx 2.85\text{–}3.05\text{ V}$ at 35 mA, and CC sink drivers need $V_{DS} \ge 0.5\text{–}0.7\text{ V}$ headroom → **LED rail must be `5.0 V`** (total headroom ~2.0 V, ~0.07 W dissipated in the driver IC for 1 active channel).
> - However, if the driver IC's logic `VDD` is tied to `5.0 V`, its CMOS input high threshold is $V_{IH} = 0.7 \times 5.0\text{ V} = 3.5\text{ V}$, which **violates 3.3 V ESP32 GPIO margin**!
> - **Clean Solution (compatible with a 6-pin cascade bus):** Run the 6-pin bus `VCC` at **5.0 V** and put a single 4-channel 3.3 V→5 V level shifter (e.g., `SN74AHCT125` / `74HCT245`, `V_IH = 2.0 V` at `VCC = 5 V`) on the **ESP32 master baseboard** driving `CLK`, `DATA`, `LATCH`, `OE`. Then every cascaded display module runs clean 5 V logic + 5 V LED rail with strong noise immunity across 4–6 daisy-chained modules! (Alternatively, use a tiny SOT-23 3.3 V LDO on each display module for driver `VDD` while feeding LED anodes from 5 V, though baseboard level-shifting is cheaper and keeps all signals 5 V-robust.)

### 3.3 Wi-Fi NTP Master Baseboard MCU
| Role | Part Number | Dimensions | Key Specs | LCSC Code |
|---|---|---|---|---|
| **Primary (Compact)** | **ESP32-C3-MINI-1-N4** | 13.2 × 16.6 × 2.4 mm | RISC-V 160 MHz, 4 MB Flash, Wi-Fi 2.4 GHz + BLE 5, native USB-Serial/JTAG | **`C2838502`** |
| **Alt (Hand-Solderable)** | **ESP32-C3-WROOM-02-N4** | 18.0 × 20.0 × 3.2 mm | Same C3 core, 1.27 mm castellated pads (`-H4` 105°C: `C2944070`, `-U` U.FL: `C2926676`) | **`C2934560`** |
| **Alt (High-End / PSRAM)** | **ESP32-S3-WROOM-1-N16R8** | 18.0 × 25.5 × 3.1 mm | Dual-core LX7, 16 MB Flash, 8 MB PSRAM, USB-OTG | **`C2913202`** |

### 3.4 COTS Optical Elements, Diffuser Screen & Reticle Film (Taobao / Domestic Supply)
| Element | Recommended COTS Spec | Material & Typical Price | Taobao / Supplier Search Keywords |
|---|---|---|---|
| **Micro-Lenses (12× per module)** | **Ø6.0 mm** plano-convex or biconvex, **$f = 10\text{–}15\text{ mm}$** (also Ø4.0–5.0 mm available if Architecture A needs tighter decentered pitch) | PMMA acrylic ($n \approx 1.49$, ¥0.5–2/pc) or K9/BK7 glass ($n \approx 1.5168$, ¥3–8/pc) | `K9 平凸透镜 6mm 焦距10mm` / `PMMA 平凸透镜 6mm` / `K9 透镜 5mm 焦距10mm` |
| **Main Shared Lens (1× per module, Arch B)** | **Ø22 mm or Ø25 mm** plano-convex or biconvex, **$f = 18\text{–}30\text{ mm}$** (baseline: Ø25 mm, $f = 25\text{ mm}$) | K9 glass ($n \approx 1.5168$, ¥8–20/pc) or PMMA ($n \approx 1.49$, ¥2–5/pc) | `K9 平凸透镜 25mm 焦距25mm` / `K9 双凸透镜 25mm` / `PMMA 凸透镜 22mm` |
| **Viewing Screen (1× per module)** | **1.5–2.0 mm** single-sided fine-frosted acrylic / opal diffuser OR 240–600-grit acid-etched/sandblasted ground glass (or 0.1 mm matte drafting film behind 1.5 mm clear acrylic); transmittance ~75–85% | Frosted PMMA / K9 ground glass (¥1–5/pc laser-cut) | `单面磨砂亚克力 1.5mm 扩散板` / `光学毛玻璃 2mm 400目 定制` |
| **Reticle Film Mask (1× per module)** | **Laser Phototypesetting Silver-Halide Film** (激光照排银盐菲林 / PCB 菲林), **≥2400–5080 DPI**, **OD ≥ 4.0**, 0.175 mm PET base, **negative polarity + 180° inverted artwork** | Silver-halide PET film (~¥15–30 per A4 sheet = 50+ reticles) | `激光照排 菲林出片 4000dpi` / `PCB银盐菲林 高黑度` |

---

## 4. Shared Baseline Architecture Summary (See `master_spec.json`)

- **Module Envelope:** `25.0 mm (W) × 38.0 mm (H) × 55.0 mm (D)` (modular stackable width = 25.0 mm pitch; 4-digit clock = 100 mm wide, 6-digit = 150 mm wide).
- **3×4 Grid Pitch:** **`6.5 mm` nominal** (`6.5–7.0 mm` allowable range; `6.5 mm` gives ≥2.0 mm outer housing wall thickness and minimizes corner radial offset to `11.72 mm`).
- **Z-Axis Layer Budget (~55.0 mm target; optics teams own exact physical Z-length):**
  1. Layer 1 — Rear PCB (`25.0 × 38.0 × 1.6 mm` exact outline, flat LED-only front) + back-side driver/header clearance: `6.0 mm` (`1.6 mm` PCB + `4.4 mm` rear pocket)
  2. Layer 2 — LED + matte-black 3×4 honeycomb baffle (`~12.0 mm` baseline, adjustable `7–12 mm`, ≥0.8 mm walls) + reticle film holder (`1.0 mm`): `13.0 mm`
  3. Layer 3 — Projection optics + throw cavity: `~33.0 mm` (adjustable `30–45 mm` per ray-traced physics from `@optics-a` / `@optics-b`)
  4. Layer 4 — Front diffuser screen (`1.5–2.0 mm`, frosted side inward at focal plane) + bezel lip: `3.0 mm`
- **Cascade Header (2.54 mm, 6-pin):** `1: VCC (5V)` · `2: GND` · `3: CLK` · `4: DATA` · `5: LATCH` · `6: OE` (active-low hardware PWM: 10–20% nominal duty, 100 ms rise / 150 ms exponential decay incandescent thermal-inertia simulation).
- **Electrical & Thermal Budget:** Nominal 35 mA @ 5 V peak per active channel (`0.175 W` peak / `0.02–0.04 W` average at 10–20% PWM duty, `0.35 W` max if 2 channels at 100% DC; 6-digit clock + ESP32-C3 easily powered by 5 V / 1.5–2 A USB-C, `<10 °C` rise, safely below PETG `<65 °C` limit).
