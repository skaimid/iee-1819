# Independent Verification & QA Plan — Modern IEE 1819-B Replica

**Role:** Independent Verification & QA Engineer (`@verifier`)  
**Project Root:** `/Users/rico/.gemini/antigravity/scratch/iee1819-b-replica`  
**Scope:** Independent audit, code review, independent re-execution, and cross-subsystem consistency verification across Circuit/OpenPE (`hardware/`), Optics Approach A (`optics/approach_a/`), Optics Approach B (`optics/approach_b/`), and Mechanical CAD & 3D Printability (`mechanical/`).

---

## 1. Circuit & OpenPE Verification Gates (`hardware/`)

| Gate ID | Verification Item | Acceptance Criteria | Method |
| :--- | :--- | :--- | :--- |
| **C-01** | **Genuine OpenPE Usage** | OpenPE (`https://github.com/Open-Power-Electronics/OpenPE`) is installed/cloned and genuinely invoked to author, validate, or simulate the circuit (not bypassed with dummy comments). | Inspect `tools/OpenPE` and `hardware/` scripts; re-run OpenPE pipeline independently. |
| **C-02** | **LED Backplane Outline & 3×4 Grid Fit** | PCB outline is `25.0 mm × 38.0 mm` (thickness `1.6 mm` nominal). All 12 warm-white (2700K–3000K, CRI > 90) 2835/3535 LEDs lie strictly inside the board with adequate edge clearance, baffle wall clearance (`>= 0.8 mm` printable walls between cells), and zero keepout overlap with mounting holes or headers. | Parse `hardware/pcb_mechanical_interface.json`; verify geometry analytically & plot keepout check. |
| **C-03** | **Top/Bottom Layer Partitioning** | Top (LED) side is strictly flat/clean for baffle seating (only 12 LEDs, zero tall THT/SMD components obstructing Layer 2 baffle). Driver IC, passives, and cascade headers sit on the rear side within specified max component height. | Audit schematic/layout/interface JSON and rear height budget. |
| **C-04** | **LED Driver Current & Resistor/R_EXT Sizing** | Constant-current driver (e.g., MBI5026 / TLC5916) or shift-register + resistor settings produce the documented per-LED current (e.g. from datasheet $I_{OUT} = f(R_{EXT})$) within ±5%, within LED & IC abs-max ratings, and with adequate headroom for $V_F$ at $V_{CC}$. | Independently recalculate $I_{LED}$, $V_{drop}$, IC dissipation, and re-run circuit/SPICE scripts. |
| **C-05** | **Power & Thermal Rise in Enclosed PETG Box** | Worst-case power (nominal 1–2 channels lit at 10%–20% PWM duty, plus continuous single/all-on stress test) yields steady-state PCB/box temperature `< 65 °C` (safe margin below PETG Tg ~75–80 °C) at 25 °C ambient. | Independently verify thermal resistance model ($R_{\theta JA}$, enclosure surface area, convection/radiation balance) and script outputs. |
| **C-06** | **OE PWM Thermal-Inertia Dimming** | Hardware PWM on `/OE` cleanly implements nominal 10%–20% duty cycle and 150 ms exponential fade-out / 100 ms fade-in filament curve without visible flicker (PWM freq $\ge 1\text{ kHz}$) or logic timing violation. | Re-run simulation scripts and verify waveform rise/decay time constants and frequency. |
| **C-07** | **Cascade Bus & Master ESP32 Consistency** | 2.54 mm 6-pin cascade header pinout (`VCC`, `GND`, `CLK`, `DATA`, `LATCH`, `OE`) matches 1:1 between backplane input/output headers and ESP32 master baseboard; `DATA_OUT -> DATA_IN` daisy-chain verified; power rail (5 V / 3.3 V) sized for 4–6 cascaded digits; SPI/decoupling integrity verified. | Audit netlists/schematics across both PCBs and cross-check pin numbers and power rail current budget. |
| **C-08** | **JLCEDA / LCSC BOM Completeness** | BOM CSV contains valid LCSC part numbers (`C...`), packages, quantities, and descriptions for every schematic component on both PCBs; importable/usable design files present. | Audit BOM CSV against schematic/netlist component counts and part specs. |
| **C-09** | **`pcb_mechanical_interface.json` Schema & Precision** | Origin = PCB center; exact `(x, y)` for all 12 LEDs, LED package W/L/H, PCB outline & thickness, mounting holes, cascade header XY/keepouts, and max rear component height are complete, self-consistent, and numerically valid. | Schema + geometric validation script in `verification/`. |

---

## 2. Optical Modeling Verification Gates (`optics/approach_a/` & `optics/approach_b/`)

### Common Physics & Audit Gates (Applied to Both Approach A & Approach B)

| Gate ID | Verification Item | Acceptance Criteria | Method |
| :--- | :--- | :--- | :--- |
| **O-01** | **True 3D Snell's-Law Ray-Tracing Physics** | Line-by-line code audit confirms genuine 3D ray-surface intersection (exact spherical/planar intersections), true 3D surface normals, true vector Snell's law ($\mathbf{n}_1 \sin\theta_1 = \mathbf{n}_2 \sin\theta_2$ with TIR handling), real refractive indices (e.g., PMMA $n \approx 1.49$ or N-BK7 $n \approx 1.5168$), real center/edge thickness, and aperture/baffle clipping. **Zero** thin-lens hand-waving, forced alignment hacks, or faked screen superposition. | Line-by-line audit of all Python optical scripts + independent spot-check ray trace in `verification/`. |
| **O-02** | **Reproducible Independent Execution** | Re-running both simulation scripts from scratch succeeds cleanly and reproduces the reported metrics (registration error, magnification/character height, RMS spot radius, distortion, throughput/crosstalk, tolerance sensitivity). | Execute scripts independently and compare stdout/JSON/report numbers. |
| **O-03** | **Exact LED Coordinate Sync with PCB** | All 12 channel `(x, y)` centers in `optics/approach_a/optical_interface.json` and `optics/approach_b/optical_interface.json` match `hardware/pcb_mechanical_interface.json` to `<= 0.01 mm`. | Automated JSON cross-check script. |
| **O-04** | **Honest Baseline Physics (A1 & B1)** | Baseline centered-micro-lens + common objective (A1) and naive single-lens flat coplanar mask (B1) are honestly simulated and quantitatively demonstrate whether channels converge or separate on the viewing screen. | Review & re-verify A1/B1 simulation code and numeric outputs. |
| **O-05** | **Full-Stack Physical Realism & Envelope** | Lens edge thicknesses $> 0$ (physically manufacturable, no self-intersecting spheres), no overlapping lens elements along Z, realistic COTS dimensions, and honest Z-length accounting (PCB + baffle + film + optics + screen). | Analytical sagitta calculation ($s = R - \sqrt{R^2 - (D/2)^2}$) and Z-stack interval overlap check. |

### Approach A Specific Gates (`optics/approach_a/`)

| Gate ID | Verification Item | Acceptance Criteria | Method |
| :--- | :--- | :--- | :--- |
| **OA-01** | **Working Superposition Design (A2)** | All 12 channels (center, horizontal edge, vertical edge, corner) genuinely converge to screen center `(0, 0)` through the real 3D optical train; registration error quantified and acceptable (target `< 0.5 mm`, or clearly justified physical bound). | Independent ray trace of chief rays + glyph corners across all 12 channels. |
| **OA-02** | **Image Quality, Crosstalk & Tolerances** | Magnified character height, RMS spot radius, distortion %, vignetting/throughput, inter-channel crosstalk %, and `±0.2 mm` Z / `±0.15 mm` XY tolerance sensitivity are computed from real ray traces and match `report_a.md`. | Re-run and audit metrics + inspect simulated overlay plots. |
| **OA-03** | **Printable Film Mask Artwork** | `mask_artwork_a.svg` and `.png` (2400 DPI) exist, match exact PCB LED coordinates, have correct orientation/parity for optical inversion, and respect cell boundaries without overlap. | Inspect artwork dimensions, DPI, and channel centers programmatically. |

### Approach B Specific Gates (`optics/approach_b/`)

| Gate ID | Verification Item | Acceptance Criteria | Method |
| :--- | :--- | :--- | :--- |
| **OB-01** | **Working Minimal-Optics Convergence (B2)** | Selected B2 geometry (e.g., wedge/prism/Fresnel plate or tilted/faceted channels + single main lens) genuinely converges all 12 channels onto screen center under exact 3D ray tracing; honest comparison of alternatives included. | Audit and independently re-trace B2 chief/marginal rays for all 12 channels. |
| **OB-02** | **Round-Trip Inverse Pre-Distortion Proof** | Nonlinear inverse mapping is derived from exact 3D ray tracing; pre-distorted film mask glyphs (`"0"`–`"9"`, `"."`, `"-"`) are ray-traced **forward** back through the 3D optical engine to verify the projected image on the screen is upright, straight, centered, and quantitatively lower distortion than uncompensated projection. | Independently run forward ray-trace verification of `mask_artwork_b_predistorted` / pre-distortion coordinates. |
| **OB-03** | **Tolerances & Artwork** | `±0.2 mm` Z / `±0.15 mm` XY tolerance sensitivity evaluated; `mask_artwork_b_predistorted.svg` & `.png` exist and align with exact PCB/interface coordinates. | Re-run scripts and verify artwork metadata/alignment. |

---

## 3. Mechanical CAD & 3D-Printing Verification Gates (`mechanical/`)

| Gate ID | Verification Item | Acceptance Criteria | Method |
| :--- | :--- | :--- | :--- |
| **M-01** | **Complete 4-Layer + Dual-Cartridge Deliverables** | Watertight `.stl` (and `.step` if available) exist for Layer 1 (Rear PCB Carrier), Layer 2 (3×4 Honeycomb Baffle + Film Retainer), Layer 3A (Approach A Lens Cartridge), Layer 3B (Approach B Lens Cartridge), Layer 4 (Front Screen Frame/Bezel with ganging interlock), plus Master Baseboard mount/cradle if included. | Directory inventory & parametric script inspection. |
| **M-02** | **STL Mesh Integrity & FDM Printability** | Every STL is watertight (`is_watertight == True`), manifold, positive volume, consistent outward normals, fits standard FDM build volume, has minimum wall thickness `>= 0.8 mm` (0.4 mm nozzle, 2 perimeters), and has printable overhang geometry in its print orientation. | Independent mesh inspection using `trimesh`/Python in `verification/`. |
| **M-03** | **Zero Unintended 3D Collisions / Interferences** | Independent pairwise 3D solid intersection check across ALL assembled parts (Layers 1–4 + PCB + 12 LEDs + rear components/headers + lenses + film + frosted screen + fasteners) for **both** Approach A and Approach B assemblies shows **zero** unintended solid interference (excluding intentional thread engagement / exact face contact within numerical tolerance). | Re-run `mechanical/verify_assembly.py` AND run independent collision/bounding-volume & boolean intersection checks in `verification/`. |
| **M-04** | **Optical Path / Ray-Cone Clearance** | No housing wall, baffle rib, retaining ring, or bezel intrudes into the active optical ray cones of any of the 12 channels (Approach A and Approach B). | Independently test ray-mesh intersection against assembled STL housing geometry. |
| **M-05** | **Clearances, Fasteners & Ganging Interlock** | Nominal 0.2–0.3 mm FDM mating clearances verified on PCB pocket, film slot, lens seats, cascade header cutouts, and layer-to-layer alignment; side-by-side 4-digit ganging has zero collision and clean cascade header pitch alignment. | Measure clearances directly from STL geometry and CAD scripts. |
| **M-06** | **Visual Render Verification** | Required multi-angle renders (assembled, exploded 4-layer, vertical/horizontal cross-sections, 4-digit ganged view) exist and visually match the verified CAD geometry. | Inspect generated render PNGs with `read_file`. |

---

## 4. End-to-End Cross-Subsystem Consistency Gates

| Gate ID | Cross-Check | Requirement |
| :--- | :--- | :--- |
| **X-01** | **PCB ↔ Optics A ↔ Optics B ↔ Mech CAD (XY Grid)** | All 12 LED centers `(x, y)` match within `<= 0.01 mm` across `pcb_mechanical_interface.json`, `optics/approach_a/optical_interface.json`, `optics/approach_b/optical_interface.json`, and Layer 2 honeycomb baffle tunnel centers in the exported STL. |
| **X-02** | **Optics A/B ↔ Mech CAD (Z-Stack)** | PCB front face Z, baffle height, film plane Z, every lens vertex/seat Z, and frosted screen Z match between `optical_interface.json` and the actual Layer 1–4 CAD/STL coordinates within `<= 0.05 mm` (nominal design, before print clearance). |
| **X-03** | **PCB ↔ Mech CAD (Outline, Holes, Headers, Rear Height)** | Layer 1 PCB pocket fits `25.0 × 38.0 × 1.6 mm` PCB with clearance; mounting holes align; cascade header cutouts clear 2.54 mm 6-pin headers for side-by-side ganging; rear cavity clears max bottom-side component height. |
| **X-04** | **Optics A/B ↔ Mech CAD (Lens Apertures & Outer Diameters)** | Lens cartridges physically seat the exact lens diameters/thicknesses/decenters/tilts prescribed in `optical_interface.json` with proper ±0.2 mm tolerance clearance. |

---

## 5. Defect Reporting & Sign-Off Protocol

1. On receiving any `@verifier` handoff, execute all applicable gates immediately using independent scripts stored in `verification/`.
2. For any failed gate or cross-subsystem mismatch, post concise, actionable defect items (with Gate ID, file/line, measured vs. expected value) directly to the owning worker (`@circuit-designer`, `@optics-a`, `@optics-b`, or `@mech-cad`). Do not modify files outside `verification/`.
3. Re-verify every defect fix before marking a gate **PASS**.
4. Once **100% of gates (C-01..C-09, O-01..O-05, OA-01..OA-03, OB-01..OB-03, M-01..M-06, X-01..X-04)** pass, write `verification/final_verification_report.md` and report `@coordinator [done]` with the full pass/fail matrix and verified numerical summary.
