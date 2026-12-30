# IEE 1819-B Replica — Official Datasheet, Layout, Routing & Verification Guidelines

> **Scope:** Authoritative hardware design & verification standard for all three PCBs in the IEE 1819-B modern replica (`Backplane V1`, `Master Baseboard V1`, and `All-in-One Standalone ESP32-C3 V2`), compiled from official manufacturer datasheets, Espressif hardware design guidelines, mechanical/optical interfaces, and **live LCEDA-Pro LCSC system library verification** ([lceda_bom_verified.json](file:///Users/rico/Desktop/iee-1819/hardware/lceda_bom_verified.json)).

---

## 1. Critical Findings & Corrections from Live LCSC / Datasheet Audit

Before building or reviewing schematics/PCBs, apply these **mandatory corrections** discovered by live-querying the LCEDA-Pro system library (`systemLibraryUuid = 0819f05c4eef4c71ace90d822a990e87`) and cross-checking official datasheets:

### 1.1 Legacy BOM C-Number Bugs Fixed (8 Parts)

| Role | Legacy LCSC | Live LCSC Defect Found | Verified Replacement | Notes |
| :--- | :---: | :--- | :---: | :--- |
| Level Shifter (`SN74AHCT125PWR`) | `C51423` | **Not found** in live LCEDA library | **`C36365`** | TI `SN74AHCT125PWR`, TSSOP-14 |
| Cascade Left Socket (`1×6P 2.54mm SMD RA F`) | `C492403` | Actually `PZ254V-11-04P` (4-pin **THT vertical male**!) | **`C7176094`** | Mill-Max `310-43-106-40-023000`, SMD RA Female, H=2.54 mm |
| Cascade Right Header (`1×6P 2.54mm SMD RA M`) | `C2897449` | Actually `BC025M561LO8*12L` (560 µF **THT capacitor**!) | **`C7128020`** | Samtec `TSM-106-02-G-SH`, SMD RA Male, mirror-matched |
| AIO 5V PTC Fuse (`1.0 A 0805`) | `C369156` | Actually `JK-nSMD016-30` (**160 mA** 1206 PTC — trips on Wi-Fi!) | **`C20980`** | RUILON `SMD0805P100TF`, 0805, Ihold=1.0 A / Itrip=1.95 A |
| Master 5V PTC Fuse (`1.5 A 1206`) | `C369159` | Actually `JK-nSMD050-13.2` (**500 mA** PTC — trips on 6-digit!) | **`C495353`** | PTTC `SMD1206P150TFT`, 1206, Ihold=1.5 A / Itrip=3.0 A |
| Master Bus Bulk Cap (`470 µF 16V 8×10 SMD`) | `C134749` | Actually `VEJ101M1ATR-0605` (100 µF 10V) | **`C72517`** | ROQANG `RVT1C471M0810`, 470 µF 16V, Ø8×10.2 mm |
| `R_EXT` Current-Set Resistor (`0603 1%`) | `C23199` | Actually `523 Ω` (`0603WAF5230T5E`), not `536 Ω` | **`C23193`** (`510 Ω` Basic) / **`C23201`** (`536 Ω`) / **`C23264`** (`910 Ω`) | See §5.2 for exact `1.18 V` formula & `VDD=3.3V` derating |
| AIO Compact Reset/Boot Switch (`3×4 mm`) | `C318884` | Actually **`5.1 × 5.1 mm`** (fine for Master, oversized for AIO!) | **`C22375376`** (AIO) / **`C318884`** (Master) | `TS1185A26020` (`3.95×2.90×2.00 mm`) fits AIO cleanly |

### 1.2 Four Critical Symbol/Footprint Traps Verified in Live LCEDA Pro
1. **`ESP32-C3-MINI-1-N4` (`C2838502`) Footprint Origin Offset:** Footprint origin `(0, 0)` is centered on the shielded LGA pad array (`Y_pads ∈ [-4.95, +4.95] mm`), **NOT** the geometric center of the `13.2 × 16.6 mm` body. The body spans `Y_local ∈ [-5.50, +11.10] mm` and the PCB antenna spans `Y_local ∈ [+5.50, +11.10] mm`. To align the antenna flush with the top edge `Y = +19.0 mm` of the `25 × 38 mm` AIO board, place the footprint origin at **`Y = +7.90 mm`** (NOT `+8.50 mm`!).
2. **`TM5020A` (`C2980109`) Pin 5 Typo in LCSC Symbol:** Pin `5` (`OUT0`) has literal symbol `pinName = "OUTO"` (uppercase letter **O**, not digit **0**). Always wire by `pinNumber` (`"5"`), not `pinName`.
3. **`TYPE-C-31-M-12` (`C165948`) Exact LCEDA Pin Numbers:** Merged outer power/ground pins use compound pin numbers **`A1B12`**, **`B1A12`**, **`A4B9`**, **`B4A9`**, and the four shell anchor tabs are numbered **`1`**, **`2`**, **`3`**, **`4`** (`EH`).
4. **`TM5020A` Official Datasheet Derating at `VDD = 3.3 V`:** Titan Micro's official TM5020A datasheet specifies `I_OUT = 3–36 mA @ VDD = 5.0 V`, but **`3–20 mA @ VDD = 3.3 V`** (with `V_OUT` withstand `11 V` max and `V_REXT = 1.18 V` typ). See §5.2 for exact resistor choices for Variant 1 vs Variant 2.

---

## 2. Mechanical & Optical Hard Constraints

Source files: [optical_interface.json](file:///Users/rico/Desktop/iee-1819/optics/approach_a/optical_interface.json), [pcb_mechanical_interface.json](file:///Users/rico/Desktop/iee-1819/hardware/pcb_mechanical_interface.json), [pcb_aio_mechanical_interface.json](file:///Users/rico/Desktop/iee-1819/hardware/pcb_aio_mechanical_interface.json).

### 2.1 Board Outlines, Stackup & Height Budgets

| Parameter | Variant 1 Backplane | Variant 2 AIO Standalone | Variant 1 Master Baseboard |
| :--- | :---: | :---: | :---: |
| **Outline (`W × H`)** | **`25.00 × 38.00 mm`** | **`25.00 × 38.00 mm`** | **`72.00 × 32.00 mm`** |
| **Board Thickness & Layers** | 2-layer FR-4, `1.6 mm`, `1 oz` Cu | 2-layer FR-4, `1.6 mm`, `1 oz` Cu | 2-layer FR-4, `1.6 mm`, `1 oz` Cu |
| **Solder Mask Color** | **Matte Black** (mandatory optical anti-reflection) | **Matte Black** (mandatory optical anti-reflection) | Matte Black (or standard) |
| **Top (`F.Cu`) Max Component Height** | **`<= 0.70 mm`** (ONLY 12× LEDs!) | **`<= 0.70 mm`** (ONLY 12× LEDs!) | `<= 10.50 mm` |
| **Bottom (`B.Cu`) Max Component Height** | **`<= 2.60 mm`** | **`<= 3.30 mm`** (USB-C = `3.26 mm`) | `0 mm` (single-sided top assembly preferred) |
| **4× M2 Mounting Holes (`Ø2.20 mm` NPTH)** | `(±10.30, ±16.80) mm` | `(±10.30, ±16.80) mm` | `(±32.50, ±12.50) mm` |
| **M2 Screw Head Keepout Diameter** | `Ø4.50 mm` (`R = 2.25 mm`) both sides | `Ø4.50 mm` (`R = 2.25 mm`) both sides | `Ø4.50 mm` (`R = 2.25 mm`) both sides |

### 2.2 Exact 12-Channel LED Grid (Top Layer `F.Cu` ONLY — `0.0000 mm` Optical Tolerance)
Origin `(0, 0)` = geometric center of the `25.0 × 38.0 mm` PCB. **Zero other components, zero protruding through-hole leads, and zero silkscreen inside the optical baffle zone (`21.5 × 28.0 mm` centered at `(0,0)`)** on `F.Cu`.

- **Component:** 12× Bridgelux Thrive 2835 2700K CRI 97 (`BXEN-27S-11M-3C-00-0-3`, LCSC **`C21639175`**).
- **Package:** `3.50 × 2.80 × 0.70 mm`; Pin `1` = Anode (`+`, smaller pad, connect to `+5V`), Pin `2` = Cathode (`-`, larger thermal pad, connect to `TM5020A OUTn`).
- **Grid Pitch:** Exact **`6.50 × 6.50 mm`** (`X ∈ {-6.50, 0.00, +6.50}`, `Y ∈ {+9.75, +3.25, -3.25, -9.75}`).

| Ref | Ch | TM5020A Pin | Glyph | `X (mm)` | `Y (mm)` | Ref | Ch | TM5020A Pin | Glyph | `X (mm)` | `Y (mm)` |
| :---: | :-: | :---: | :---: | :---: | :---: | :---: | :-: | :---: | :---: | :---: | :---: |
| `D1` | 0 | Pin 5 (`OUT0`) | `0` | `-6.50` | `+9.75` | `D7` | 6 | Pin 11 (`OUT6`) | `6` | `-6.50` | `-3.25` |
| `D2` | 1 | Pin 6 (`OUT1`) | `1` | `0.00` | `+9.75` | `D8` | 7 | Pin 12 (`OUT7`) | `7` | `0.00` | `-3.25` |
| `D3` | 2 | Pin 7 (`OUT2`) | `2` | `+6.50` | `+9.75` | `D9` | 8 | Pin 13 (`OUT8`) | `8` | `+6.50` | `-3.25` |
| `D4` | 3 | Pin 8 (`OUT3`) | `3` | `-6.50` | `+3.25` | `D10` | 9 | Pin 14 (`OUT9`) | `9` | `-6.50` | `-9.75` |
| `D5` | 4 | Pin 9 (`OUT4`) | `4` | `0.00` | `+3.25` | `D11` | 10 | Pin 15 (`OUT10`) | `.` | `0.00` | `-9.75` |
| `D6` | 5 | Pin 10 (`OUT5`) | `5` | `+6.50` | `+3.25` | `D12` | 11 | Pin 16 (`OUT11`) | `-` | `+6.50` | `-9.75` |

### 2.3 Connector & Mechanical Placement Hard Rules
- **Variant 1 Backplane Cascade Bus (`B.Cu` ONLY — strict SMD, no through-hole leads piercing `F.Cu`):**
  - Left edge `J1_IN` (`C7176094`, female socket, opening facing `-X`) and Right edge `J2_OUT` (`C7128020`, male header, pins pointing `+X`), vertically centered at `Y = 0.00 mm`, pads near `X = ±10.50 .. ±11.00 mm`.
  - Pinout top-to-bottom (`Y = +6.35 mm` down to `-6.35 mm`): `1: VCC(+5V)`, `2: GND`, `3: CLK`, `4: DATA (IN/OUT)`, `5: LATCH`, `6: OE_N`.
- **Variant 2 AIO Standalone (`B.Cu`):**
  - `J1` USB Type-C (`C165948`) at **bottom-center** (`X = 0.00 mm`, front lip flush or `+0.3 mm` overhang at `Y = -19.00 mm` -> footprint origin at `Y ≈ -13.80 mm`; leaves `>= 3.4 mm` clearance to bottom M2 holes at `(±10.30, -16.80) mm`). Note: verify USB-C shell anchor tabs (`1..4`) are trimmed flush or keepout-cleared on `F.Cu` well outside the `21.5 × 28.0 mm` honeycomb baffle (`Y < -14.0 mm` is outside baffle `Y ∈ [-14.0, +14.0] mm`!).
  - `U1` ESP32-C3-MINI-1-N4 (`C2838502`) at **top-center** (`X = 0.00 mm`, footprint origin `Y = +7.90 mm` -> antenna flush at `Y = +19.00 mm`).
  - `SW1` (RESET) and `SW2` (BOOT) using compact `C22375376` (`3.95 × 2.90 × 2.00 mm`) on right side (`X ≈ +9.4 mm`, `Y ≈ -4.8 mm` & `-9.8 mm`) aligned with rear enclosure pinholes.
- **Variant 1 Master Baseboard (`72.0 × 32.0 mm`, `F.Cu`):**
  - `J1` USB Type-C (`C165948`) centered on **left edge** (`X = -36.0 mm` edge, `Y = 0.0 mm`, rotated so opening faces `-X`).
  - `J2` Cascade Bus Out (`C7128020`) centered on **right edge** (`X = +36.0 mm` edge, `Y = 0.0 mm`, pins pointing `+X`).
  - `U1` ESP32-C3-MINI-1-N4 placed at **top or bottom PCB edge** with antenna flush/overhanging the board edge and full copper keepout underneath.

---

## 3. ESP32-C3-MINI-1-N4 (`C2838502`) Official Design & Layout Rules

Reference: *Espressif ESP32-C3-MINI-1 & MINI-1U Datasheet* and *ESP32-C3 Hardware Design Guidelines*.

### 3.1 Antenna Keepout Zone (MANDATORY)
- **Module size:** `13.20 × 16.60 × 2.40 mm` (shielded pad section `13.20 × 12.50 mm`; PCB meander antenna occupies the top `4.1–5.6 mm` extending to `Y_local = +11.10 mm` from footprint origin).
- **Zero-Copper Keepout Rule:** On **ALL copper layers** (`Top` AND `Bottom`), there must be **ZERO copper pours, ZERO ground planes, ZERO signal traces, ZERO vias, and ZERO components** directly under and adjacent to the PCB antenna area:
  - Local keepout rectangle relative to `U1` footprint origin: **`X_local ∈ [-7.60, +7.60] mm`**, **`Y_local ∈ [+5.00, +11.50+] mm`** (extending completely to the board edge).
  - On **Variant 2 AIO (`25 × 38 mm`)**, with `U1` origin at `(0.0, +7.90) mm`, keep the entire top band **`Y ∈ [+13.00, +19.00] mm`** (between the top M2 hole keepouts, width `>= 15.2 mm` centered at `X = 0`) **100% copper-free on both Top and Bottom layers**. (Top-row LEDs are at `Y = +9.75 mm`, upper pad edge `~+11.15 mm` -> `1.85 mm` clear of antenna keepout!)
  - On **Variant 1 Master (`72 × 32 mm`)**, place `U1` at the top or bottom board edge so the antenna sits flush with (or overhangs by `1–2 mm` past) the PCB outline, with **`>= 15 mm` lateral copper-free clearance** where board space permits (minimum `>= 5 mm` each side of antenna).
- **Enclosure Clearance:** Maintain **`>= 15 mm`** clearance from metal objects, screws, and batteries around the antenna inside the non-metallic PETG housing.

### 3.2 Strapping Pins & Boot Mode Reliability (MANDATORY)
ESP32-C3 latches `GPIO2`, `GPIO8`, and `GPIO9` on rising edge of `CHIP_PU` (reset release):

| Boot Mode | `GPIO2` (Pin 5) | `GPIO8` (Pin 22) | `GPIO9` (Pin 23) | Function |
| :--- | :---: | :---: | :---: | :--- |
| **SPI Boot (Normal Run)** | **`1`** | Any | **`1`** | Boots application from internal 4 MB flash |
| **Joint Download Boot** | **`1`** | **`1`** | **`0`** | Enters UART0 / USB-Serial-JTAG flashing mode |

- **`GPIO2` (Pin 5):** Internal state is **floating** at reset. **MUST connect an external `10 kΩ` pull-up (`C25804`) to `3V3`** to prevent boot glitches. Do not attach heavy pull-down loads.
- **`GPIO8` (Pin 22):** Internal state is **floating** at reset. **MUST connect an external `10 kΩ` pull-up (`C25804`) to `3V3`** so Joint Download Boot works reliably every time.
- **`GPIO9` (Pin 23):** Has internal weak pull-up (`~45 kΩ`). Add an **external `10 kΩ` pull-up (`C25804`) to `3V3`** + tactile **`BOOT` switch (`SW2`) to `GND`**. **NEVER place a debounce capacitor `> 100 nF`** on `GPIO9` (excess RC delay holds `GPIO9` low past reset release and traps the chip in Download Mode).
- **Non-Strapping GPIO Assignment for TM5020A:** Drive the LED driver exclusively from non-strapping GPIOs — recommended: `GPIO4` (Pin 18) = `CLK`, `GPIO5` (Pin 19) = `LATCH/LE`, `GPIO6` (Pin 20) = `SDI/MOSI`, `GPIO7` (Pin 21) = `OE_N` (20 kHz LEDC PWM) — leaving `GPIO2`, `GPIO8`, `GPIO9` completely unburdened.

### 3.3 `CHIP_PU` / `EN` Reset Circuit & Power Rail Decoupling
- **`CHIP_PU` / `EN` (Pin 8):** Connect **`10 kΩ` (`C25804`) pull-up to `3V3`** + **`1 µF` (`C15849`) capacitor to `GND`** + tactile **`RESET` switch (`SW1`) to `GND`**. RC time constant `τ = 10 ms` guarantees `CHIP_PU` stays low until `3V3` rail settles cleanly (`> 50 µs` datasheet requirement).
- **`3V3` (`VDD3P3`, Pin 3) Decoupling:** Place **`100 nF` (`C14663`) + `10 µF` (`C15850`)** (or `22 µF` `C45783` bulk) within **`<= 2–3 mm`** of Pin 3 with short wide traces (`>= 0.50 mm`) and immediate ground vias to the GND plane. ESP32-C3 Wi-Fi TX bursts draw up to **`350 mA` peak** (`290–350 mA` typical) — bulk capacitance close to Pin 3 prevents brownout resets.
- **Grounding:** Connect **ALL** GND pins (`1, 2, 11, 14, 36–53`) plus the central `3×3` thermal GND pad array to a solid ground plane via multiple stitching vias (`Ø0.30 mm` drill / `Ø0.60 mm` pad).

---

## 4. USB Type-C (`C165948`), ESD Protection (`C7519`) & `90 Ω` Differential Pair Routing

### 4.1 USB Type-C 16-Pin (`TYPE-C-31-M-12`, `C165948`) Exact Wiring
| LCEDA Pin Number | Signal | Mandatory Connection |
| :---: | :---: | :--- |
| `A1B12`, `B1A12` | `GND` | Connect **both** directly to GND plane via wide traces / multiple vias |
| `1`, `2`, `3`, `4` (`EH`) | Shell / Shield | Connect all 4 anchor tabs to GND plane |
| `A4B9`, `B4A9` | `VBUS` | Connect **both** together with `>= 0.80 mm` trace (`>= 0.50 mm` min on AIO) -> PTC Fuse `F1` |
| `A5` | `CC1` | **Dedicated `5.1 kΩ 1%` (`C23186`) to `GND`** |
| `B5` | `CC2` | **Dedicated `5.1 kΩ 1%` (`C23186`) to `GND`** |
| `A6`, `B6` | `DP1`, `DP2` | Bridge tightly right behind pads (`stub <= 1.0 mm`) -> `USBLC6-2SC6` Pin 1 |
| `A7`, `B7` | `DN1`, `DN2` | Bridge tightly right behind pads (`stub <= 1.0 mm`) -> `USBLC6-2SC6` Pin 3 |
| `A8`, `B8` | `SBU1`, `SBU2` | Leave unconnected (`NC`) |

> [!CAUTION]
> **NEVER share a single `5.1 kΩ` resistor across `CC1` (`A5`) and `CC2` (`B5`)!** USB-C active/e-marked cables pull the non-active CC line (`VCONN`) — sharing one resistor violates the USB-C specification and causes USB-C PD chargers to refuse to supply `5 V`. Always use **two independent `5.1 kΩ 1%` resistors (`R4`, `R5`)**.

### 4.2 Native USB-Serial/JTAG Signal Chain & ESD Protection
```
USB-C (A6+B6 = D+, A7+B7 = D-)
   ──► [Symmetric <1mm pad bridge]
   ──► USBLC6-2SC6 (C7519, immediately next to USB-C, pass-through: Pin1→6 D+, Pin3→4 D-, Pin2→GND via, Pin5→VBUS)
   ──► 90 Ω Differential Pair (W=0.35mm, S=0.18mm, GCPW G=0.22mm)
   ──► 2× 22 Ω 1% Series Resistors (C23345, placed within 3mm of ESP32-C3)
   ──► ESP32-C3-MINI-1-N4: Pin 27 (GPIO19 = USB_D+), Pin 26 (GPIO18 = USB_D-)
```
- **Why `USBLC6-2SC6` (`C7519`) is preferred over `SRV05-4` (`C85364`):** True straight-through pinout (`Pin 1 → Pin 6`, `Pin 3 → Pin 4`) eliminates trace stubs completely, has ultra-low line capacitance (`~1.8 pF`), and simultaneously clamps `VBUS` on Pin 5 (`5.25 V` `V_RWM`). Keep Pin 2 (`GND`) via inductance minimal (`<= 1.0 mm` from pad).
- **Series Resistance:** Espressif's ESP32-C3 Hardware Design Guidelines recommend `0–22 Ω` (typically **`22 Ω 1%`, `C23345`**) placed **close to `GPIO18`/`GPIO19`** to dampen ringing and match source impedance.

### 4.3 USB 2.0 Full-Speed (`12 Mbps`) `90 Ω ± 10%` Differential Pair Rules on JLCPCB 2-Layer `1.6 mm` FR-4
Standard JLCPCB 2-layer stackup: **`1.6 mm` FR-4 core (`εr ≈ 4.5`), `1 oz` (`35 µm`) outer copper**. Because the dielectric thickness to the opposite-layer GND plane is large (`1.6 mm`), pure edge-coupled microstrip would require impractically wide traces (`> 0.8 mm`). Therefore, **use a Grounded Coplanar Waveguide (GCPW) differential pair**:

| Parameter | Target / Rule | Rationale |
| :--- | :---: | :--- |
| **Target Differential Impedance** | **`90 Ω ± 10%`** (`81–99 Ω`) | USB 2.0 Full-Speed / Espressif spec |
| **Trace Width (`W`)** | **`0.30–0.40 mm` (`12–16 mil`)** (recommend **`0.35 mm`**) | Matches `0.30 mm` USB-C pads & SOT-23-6 fanout with smooth taper |
| **Intra-Pair Edge-to-Edge Spacing (`S`)** | **`0.15–0.20 mm` (`6–8 mil`)** (recommend **`0.18 mm`**) | Tight differential coupling; comfortably above JLCPCB `0.127 mm` min |
| **Coplanar Clearance to Same-Layer GND (`G`)** | **`0.20–0.25 mm` (`8–10 mil`)** | Pulls `Z_diff` down into `~90 Ω` range on `1.6 mm` 2-layer FR-4 |
| **Length Matching (`|L(D+) - L(D-)|`)** | **`<= 0.50 mm`** target (`<= 2.5 mm` hard max for 12 Mbps FS) | Zero skew & optimal common-mode noise rejection |
| **Total Pair Length** | **`<= 35 mm`** (AIO `~18 mm`, Master `~22 mm`) | Keeps pair well within electrically short regime (`t_r ≈ 4–20 ns`) |
| **Reference Plane Continuity** | **100% uninterrupted GND pour** on opposite layer directly under `D+/D-` | Zero slots, splits, or crossing power traces underneath the pair |
| **Stubs & Vias** | **Zero stubs `> 1.0 mm`**; **0 vias** (max 1 symmetric via pair if unavoidable) | Bridge `A6↔B6` and `A7↔B7` directly behind pads before entering `USBLC6-2SC6` |
| **Shielding Vias** | Flanking GND stitching vias every `3–5 mm` along coplanar pour | Prevents coplanar ground resonance & minimizes loop area |

---

## 5. TM5020A (`C2980109`, SSOP-24-150mil) Constant-Current LED Driver

Reference: *Shenzhen Titan Micro Electronics TM5020A Official Datasheet*.

### 5.1 Verified SSOP-24 Pinout & Unused Pin Handling
| Pin | Symbol Name | Function | Connection Rule |
| :-: | :---: | :--- | :--- |
| `1` | `GND` | Ground | Connect to GND plane + **dedicated Kelvin return** from `R_EXT` |
| `2` | `SDI` | Serial Data Input | `J1_IN` Pin 4 (V1 Backplane) or ESP32 `GPIO6` (V2 AIO) |
| `3` | `CLK` | Serial Clock (`<= 25 MHz`) | `J1_IN` Pin 3 (V1) or ESP32 `GPIO4` (V2) |
| `4` | `LE` | Latch Enable (High=transparent) | `J1_IN` Pin 5 (V1) or ESP32 `GPIO5` (V2) |
| `5–16` | `OUTO`*, `OUT1`–`OUT11` | Constant-Current Sink Ch 0–11 | Cathodes (`-`, Pin 2) of `D1`–`D12` (*LCEDA symbol Pin 5 is spelled `OUTO`!) |
| `17–20` | `OUT12`–`OUT15` | Unused Output Channels | Leave open (`NC`) — constant-current open-drain sinks do not float CMOS gates |
| `21` | `OE` | Output Enable (Active-Low) | **`10 kΩ` (`C25804`) pull-up to `VDD`** (prevents boot flash) + 20 kHz PWM input |
| `22` | `SDO` | Serial Data Output (Cascade) | `J2_OUT` Pin 4 (V1 Backplane); leave `NC` on V2 AIO |
| `23` | `R-EXT` | Constant-Current Set Terminal | External `1%` resistor to Pin 1 (`GND`) via **Kelvin trace** (`<= 3 mm`) |
| `24` | `VDD` | Logic Supply (`3.3–5.0 V`) | `+5.0 V` (V1 Backplane) or `+3.3 V` (V2 AIO); **`100 nF` within `<= 2 mm`** |

### 5.2 `VDD = 5.0 V` vs `VDD = 3.3 V` Operation & Exact `R_EXT` Formula
- **Official Current Formula:**
  $$I_{\text{OUT}} = \left(\frac{V_{\text{REXT}}}{R_{\text{EXT}}}\right) \times 15, \quad V_{\text{REXT}} = 1.18\text{ V (typ.)}$$
- **Output Pin Withstand Voltage:** `V_OUT(max) = 11 V`. Driving LED anodes from `+5.0 V` while `VDD = 3.3 V` is **100% safe** (`5.0 V < 11 V`, `V_OUT(on) = 5.0 V - V_F(2.71 V) ≈ 2.29 V`, well above saturation knee `~0.4–0.6 V`).
- **Logic Input Threshold (`V_IH`):** `V_IH(min) = 0.7 × VDD`:
  - At **`VDD = 5.0 V` (Variant 1 Backplane):** `V_IH = 3.50 V > 3.30 V` -> **MUST use `SN74AHCT125PWR` (`C36365`)** level shifter on Variant 1 Master!
  - At **`VDD = 3.3 V` (Variant 2 AIO):** `V_IH = 2.31 V < 3.30 V` -> **Directly driven by ESP32-C3 3.3V GPIOs (`0.99 V` noise margin), zero level shifter needed!**
- **Official Current Rating & `R_EXT` Selection Table:**

| Board / Mode | `VDD` | Datasheet Rated `I_OUT` | Recommended `R_EXT` (0603 1%) | LCSC | `I_OUT` (`@ 1.18V`) | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Variant 1 Backplane** (Primary) | `5.0 V` | `3–36 mA` | **`510 Ω`** (Basic) | **`C23193`** | **`34.71 mA`** | Optimal JLCPCB Basic Part; matches ~35 mA target within 5V spec |
| Variant 1 Backplane (Exact legacy) | `5.0 V` | `3–36 mA` | `536 Ω` (Extended) | `C23201` | `33.02 mA` | Exact `536 Ω` replacement for mismatched legacy `C23199` (`523 Ω`) |
| **Variant 2 AIO** (Datasheet-Strict) | `3.3 V` | **`3–20 mA`** | **`910 Ω`** / **`1.0 kΩ`** (Basic) | **`C23264`** / **`C21190`** | **`19.45 mA`** / **`17.70 mA`** | **100% inside TM5020A `<= 20 mA @ 3.3V` datasheet spec**; run nominal PWM at `35–40%` for identical ~7 mA average brightness & heat! |
| Variant 2 AIO (Legacy 35mA note) | `3.3 V` | `3–20 mA` *(exceeded!)* | *(510 Ω / 536 Ω)* | *(not recommended)* | *(derated/roll-off)* | Exceeds official `20 mA @ 3.3V` spec; same `0603` footprint allows tuning if desired, but **default BOM should use `910 Ω` (`C23264`) or `1.0 kΩ` (`C21190`)** |

### 5.3 Kelvin Ground Routing Rule for `R_EXT` (MANDATORY)
- Place `R_EXT` (`R1`) within **`<= 3.0 mm`** of Pin 23 (`R-EXT`).
- Connect the ground end of `R_EXT` directly to **TM5020A Pin 1 (`GND`)** with a dedicated, isolated point-to-point trace **before** Pin 1 ties to the main GND plane/via. Never route LED return current through the `R_EXT` ground trace — even `20 mV` of ground bounce shifts `I_OUT` by `~1.7%` and causes cross-channel flicker during PWM dimming.

---

## 6. LDO Regulators & Level Shifter Layout Rules

### 6.1 `AP2112K-3.3TRG1` (`C51118`, SOT-23-5 — Variant 2 AIO)
- **Pinout:** `1: VIN (+5V)`, `2: GND`, `3: EN (tie to VIN)`, `4: NC`, `5: VOUT (+3.3V, 600 mA max)`.
- **Capacitors:** Minimum `1.0 µF` ceramic X5R/X7R on both `VIN` and `VOUT`; design uses **`22 µF` 0805 (`C45783`)** on both `VIN` and `VOUT` placed within **`<= 2–3 mm`** of Pins 1, 2, and 5 to supply ESP32-C3 Wi-Fi TX bursts cleanly.
- **Thermal:** No exposed pad; dissipate `P_diss ≈ (5.0 - 3.3) × 0.20 A ≈ 0.34 W` via wide copper pours on **Pin 2 (`GND`)** and **Pin 5 (`VOUT`)** plus stitching vias to the opposite-layer GND plane.

### 6.2 `AMS1117-3.3` (`C6186`, SOT-223 — Variant 1 Master)
- **Pinout:** `1: GND`, `2: VOUT (+3.3V, 1 A max)`, `3: VIN (+5V, >= 4.6 V min)`, **`4: VOUT` (Large Thermal Tab)**.
- > [!WARNING]
  > **AMS1117-3.3 Tab (Pin 4) is electrically connected to `VOUT` (`+3.3V`), NOT `GND`!** Pour a generous **`+3.3V` copper island** (`>= 50–100 mm²`) connected to Pin 4 + Pin 2 for heatsinking, and never tie it to `GND`.
- **Capacitors:** Place **`22 µF` (`C45783`)** on `VIN` and **`22 µF` (`C45783`) + `100 nF` (`C14663`)** on `VOUT` within **`<= 2–3 mm`** of the pins (ceramic X5R/X7R `22 µF` in `0805` with short PCB trace ESR ensures loop stability; avoid ultra-low-capacitance `< 10 µF` output caps).

### 6.3 `SN74AHCT125PWR` (`C36365`, TSSOP-14 — Variant 1 Master)
- **Supply:** `Pin 14 (VCC) = +5.0 V` (`4.5–5.5 V` AHCT range; TTL-compatible `V_IH >= 2.0 V` cleanly accepts `3.3 V` ESP32-C3 outputs and drives full `5.0 V` CMOS outputs for 6+ cascaded digits).
- **Pinout & Channel Assignment:**
  - Ch1: `1OE# (Pin 1) -> GND`, `1A (Pin 2) <- ESP32 CLK`, `1Y (Pin 3) -> Bus CLK`
  - Ch2: `2OE# (Pin 4) -> GND`, `2A (Pin 5) <- ESP32 DATA`, `2Y (Pin 6) -> Bus DATA_OUT`
  - Ch3: `3OE# (Pin 10) -> GND`, `3A (Pin 9) <- ESP32 LATCH`, `3Y (Pin 8) -> Bus LATCH`
  - Ch4: `4OE# (Pin 13) -> GND`, `4A (Pin 12) <- ESP32 OE_N`, `4Y (Pin 11) -> Bus OE_N`
  - Power: `Pin 7 = GND`, `Pin 14 = +5V`
- **Unused Inputs Rule:** All 4 channels are utilized here; if any channel is ever left unused on a revision, **tie both its `nA` input and `nOE#` directly to `GND`** (never leave CMOS inputs floating!).
- **Decoupling:** Place **`100 nF` (`C14663`)** within **`<= 2–3 mm`** between `Pin 14 (VCC)` and `Pin 7 (GND)`.

---

## 7. JLCPCB 2-Layer DFM Rules & Quantitative Verification Checklist

### 7.1 Trace Width, Clearance & Via Rules (JLCPCB Standard 2-Layer `1.6 mm`, `1 oz`)
| Net Class | Min Width | Recommended Width | Min Clearance | Notes |
| :--- | :---: | :---: | :---: | :--- |
| `+5V` Cascade Bus (Master -> 6 digits, `810 mA` peak) | `0.60 mm` | **`0.80–1.20 mm`** | `0.20 mm` | Keep voltage drop `< 20 mV` across chain |
| `+5V` / `VBUS` Local & `+3.3V` Power Rails | `0.40 mm` | **`0.50–0.60 mm`** | `0.20 mm` | Star/short paths from LDO & bulk caps |
| `LED_OUT0..11` Cathode Sink Traces (`35 mA` max) | `0.20 mm` | **`0.25–0.30 mm`** | `0.15 mm` | Fan out cleanly via `0.30/0.60 mm` vias to Top LEDs |
| `USB_DP` / `USB_DN` (`90 Ω` GCPW Diff Pair) | `0.30 mm` | **`0.35 mm` (`S=0.18 mm`, `G=0.22 mm`)** | `0.20 mm` to GND | Continuous opposite-layer GND reference |
| Digital Logic (`CLK`, `SDI`, `SDO`, `LE`, `OE_N`, `EN`) | `0.15 mm` | **`0.20 mm`** | `0.15 mm` | Keep `CLK` away from `R_EXT` and USB pair |
| Vias (Signal / Thermal / GND Stitching) | `0.30 mm` drill / `0.55 mm` pad | **`0.30 mm` drill / `0.60 mm` pad** | `0.20 mm` | **Tent all vias on Top (`F.Cu`)** under black mask to prevent light leaks / solder bridges! |

### 7.2 Mandatory Pre-Signoff Signoff Checklist (for `@lceda-builder` & `@pcb-verifier`)
- [ ] **BOM Audit:** Every component uses verified LCSC C-numbers from [lceda_bom_verified.json](file:///Users/rico/Desktop/iee-1819/hardware/lceda_bom_verified.json) (zero legacy broken C-numbers).
- [ ] **Mechanical & Optical Sync:** Backplane V1 & AIO V2 are exactly `25.00 × 38.00 mm`; 12 LEDs on `F.Cu` ONLY at exact `6.50 × 6.50 mm` grid (`0.00 mm` error); 4× M2 holes (`Ø2.20 mm`, `Ø4.50 mm` keepout) at `(±10.30, ±16.80) mm`; matte-black solder mask specified.
- [ ] **ESP32-C3 Antenna Keepout:** ALL layers copper-free under `U1` antenna (`Y_local ∈ [+5.0, +11.5+] mm`), `U1` placed at PCB edge with correct `-2.8 mm` origin offset (`Y = +7.90 mm` on AIO).
- [ ] **ESP32-C3 Boot & Reset:** `GPIO2` (`10 kΩ` pull-up), `GPIO8` (`10 kΩ` pull-up), `GPIO9` (`10 kΩ` pull-up + `BOOT` switch, no cap `> 100 nF`), `CHIP_PU/EN` (`10 kΩ` + `1 µF` + `RESET` switch), `3V3` decoupled (`100 nF` + `10/22 µF` within `3 mm`).
- [ ] **USB-C & Diff Pair:** Two **independent** `5.1 kΩ` pulldowns on `A5` (`CC1`) and `B5` (`CC2`); `A6↔B6` and `A7↔B7` tightly bridged (`<= 1.0 mm`); `USBLC6-2SC6` (`C7519`) inline at connector; `2× 22 Ω` (`C23345`) near ESP32; `D+/D-` routed as `90 Ω` GCPW (`W=0.35`, `S=0.18`, `G=0.22 mm`), `|ΔL| <= 0.50 mm`, uninterrupted GND reference plane.
- [ ] **TM5020A & Power:** `R_EXT` Kelvin-routed directly to Pin 1 (`GND`); `/OE` pulled up `10 kΩ` to `VDD`; `R_EXT = 510 Ω` (`C23193`) for V1 `5V` (`34.7 mA`) and `910 Ω` (`C23264`) or `1 kΩ` (`C21190`) for V2 AIO `3.3V` (`<= 20 mA` datasheet-strict); `AMS1117-3.3` Tab Pin 4 poured to `+3.3V` (NOT `GND`); `SN74AHCT125PWR` (`C36365`) all `OE#` tied to `GND`.
- [ ] **Zero DRC / ERC Errors:** Zero unrouted ratsnest airwires, zero courtyard overlaps (`>= 0.25 mm` body gap), zero silkscreen-on-pad, zero copper-to-edge `< 0.30 mm` (except edge-aligned connectors/antenna cutout).

---

## 8. Variant 3 (`AIO_XIAO_TypeC`) — Hand-Solder-Friendly Seeed Studio XIAO Backplane Specification

> **Design Goal:** Ultra-simple, beginner-friendly single-module `25.0 × 38.0 mm` standalone backplane (**only 19 total components / 6 unique BOM lines**, zero fine-pitch LGA, zero USB-C / LDO / ESD soldering) using a **Seeed Studio XIAO** module (**ESP32C3 / ESP32C6 / ESP32S3 pin-compatible**) mounted horizontally on `B.Cu` via **14-pin castellated SMD pads**, with its built-in **USB Type-C port exiting cleanly from the right (`+X`) side edge** so the module sits flat on a desk. Synchronized mechanical spec: [pcb_xiao_mechanical_interface.json](file:///Users/rico/Desktop/iee-1819/hardware/pcb_xiao_mechanical_interface.json).

### 8.1 Official Seeed Studio XIAO Mechanical & Castellated SMD Footprint Spec
Verified from Seeed Studio official XIAO ESP32C3 (`113991054`, LCSC **`C18212168`**), XIAO ESP32S3 (`113991114`, LCSC **`C20467913`**), XIAO ESP32C6 (`113991254`), and live LCEDA Pro footprint geometry:

| Parameter | Official Verified Specification | Design / Layout Rule |
| :--- | :---: | :--- |
| **XIAO PCB Outline (`L × W`)** | **`21.00 × 17.80 mm`** *(nominal `21.0 × 17.5–17.8 mm`)* | Oriented **horizontally**: `21.0 mm` along `X`, `17.8 mm` along `Y` |
| **XIAO PCB Thickness** | **`1.20–1.60 mm`** (budget `1.60 mm` worst-case) | Total height from `B.Cu` to top of XIAO USB-C shell = **`5.00 mm`** (`5.20 mm` with solder fillet) |
| **Castellated Pin Grid** | **2 × 7 pins**, **`2.54 mm` pitch**, **`15.24 mm` hole-row spacing** | Universal carrier SMD pads: **`3.00 × 1.70 mm`** at `±8.64 mm` (`17.28 mm` center-to-center -> extends **`1.24 mm` proud** past the `±8.90 mm` XIAO edge for effortless hand-iron fillets, `0.84 mm` pad-to-pad gap) |
| **USB Type-C Protrusion** | **`+1.38 mm`** past XIAO PCB edge (`8.94 mm` wide × `3.26 mm` tall) | Pure single-sided SMD receptacle on XIAO — **NO underside protruding shield legs**, so **zero PCB cutout slot required** |
| **Underside Test/BAT/JTAG Pads** | **Model-dependent!** C3 (`BAT±/JTAG/PAD`), S3 (`D±/EPAD`), C6 (`BAT±/BOOT/3V3/JTAG`) sit at **different coordinates** | **MANDATORY UNIVERSAL RULE:** Use a **14-pad-only** SMD footprint (e.g. LCEDA ref `C9900180491` `COMM-SMD_14P-L21.2-W17.8-P2.54-TL` or clone `C18212168` omitting pads `15–23`) and enforce a **100% solder-mask-covered `B.Cu` copper & untented-via keepout** over the entire inner `19.0 × 14.0 mm` window (`X ∈ [-7.50, +11.50] mm`, `Y ∈ [-9.50, +4.50] mm`)! |
| **Antenna / IPEX End (`-X`)** | XIAO C6 ceramic antenna & C3/S3 u.FL connector sit at `-X` short edge (`X = -8.50 mm`) | Reserve `4.00 mm` wide RF/coax zone **`X ∈ [-12.50, -8.00] mm`**, **`Y ∈ [-11.40, +6.40] mm`** copper-free on `B.Cu` (gives unobstructed ceramic radiation on C6 and `R >= 3 mm` coax bend radius for C3/S3 u.FL pigtail routed to inner rear PETG wall) |

### 8.2 Cross-Model Safe GPIO Mapping (XIAO ESP32C3 + ESP32C6 + ESP32S3)
Every strapping, USB, UART0 boot-log, and RF-switch hazard across all three Espressif SoCs was audited (`D0`: C3 `GPIO2` strap / C6 `GPIO0` strap; `D2`: S3 `GPIO3` JTAG strap; `D6/D7`: UART0 TX/RX boot log; `D8`: C3 `GPIO8` strap; `D9`: C3 `GPIO9` BOOT strap). All 3 SoCs feature a full GPIO Matrix supporting hardware SPI + 20 kHz LEDC PWM on any general-purpose pin:

| Function | XIAO Pin (Pad #) | XIAO ESP32C3 | XIAO ESP32C6 | XIAO ESP32S3 | TM5020A Pin | Pull-Up / Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`OE_N` (20 kHz PWM)** | **`D1` (Pad 2)** | `GPIO3` | `GPIO1` | `GPIO2` | Pin `21` (`OE`) | **Mandatory `10 kΩ` (`R2`, `C25804`) pull-up to `+3V3`** so LEDs stay cleanly OFF during boot/reset |
| **`SPI_LATCH`** | **`D3` (Pad 4)** | `GPIO5` | `GPIO21` | `GPIO4` | Pin `4` (`LE`) | Strapping-free across C3, C6, S3 |
| **`SPI_DATA`** | **`D4` (Pad 5)** | `GPIO6` | `GPIO22` | `GPIO5` | Pin `2` (`SDI`) | Strapping-free across C3, C6, S3 |
| **`SPI_CLK`** | **`D5` (Pad 6)** | `GPIO7` | `GPIO23` | `GPIO6` | Pin `3` (`CLK`) | Strapping-free across C3, C6, S3 |
| **`+3V3` Logic** | **`3V3` (Pad 12)** | `3V3` out (`500–700 mA`) | `3V3` out (`600–700 mA`) | `3V3` out (`600–700 mA`) | Pin `24` (`VDD`) | Decouple with `C3 = 100 nF` (`C14663`) within `<= 2 mm` of Pin 24 |
| **`+5V` LED Rail** | **`5V` (Pad 14)** | `VBUS` via `500 mA` F1 | `VBUS` (`~4.6–4.9 V`) | `VBUS` (`~4.85–5.0 V`) | `D1–D12` Anodes (`+`) | Decouple with `C1 = 10 µF` (`C15850`) + `C2 = 100 nF` (`C14663`) |
| **`GND`** | **`GND` (Pad 13)** | `GND` | `GND` | `GND` | Pin `1` (`GND`) | Solid GND plane + isolated Kelvin trace from `R1` (`R_EXT`) to Pin 1 |

> [!NOTE]
> **Power & TM5020A Headroom Check:** On XIAO C3/S3/C6, the `5V` pin sources USB `VBUS` (`~4.6–5.0 V` accounting for C3 `500 mA` fuse or C6 `LMBR4010` 1A Schottky drop). With `TM5020A` at `VDD = 3.3 V` (`V_IH = 2.31 V`, direct 3.3V XIAO GPIO drive, `V_OUT` withstand `11 V` official datasheet limit > `5 V` LED rail) and **`R_EXT = 910 Ω 1%` (`C23264`) -> `I_LED = 19.45 mA <= 20 mA` datasheet limit** (or Basic `1.0 kΩ` `C21190` -> `17.70 mA`):
> - Worst-case 2-digit cross-fade LED draw = **`38.9 mA`** (`<< 500 mA` fuse / `1 A` Schottky limit; nominal 1-digit @ `36%` PWM = **`7.0 mA` avg**, identical luminance to Variant 1/2!).
> - Minimum LED headroom = `4.60 V - 2.90 V = 1.70 V >> 0.50 V` TM5020A saturation knee -> rock-solid constant-current regulation across all 3 XIAO models.
> - **Back-feed note:** Variant 3 is powered exclusively via XIAO's built-in USB Type-C port (no external 5V supply connected to the `5V` pin), so no external back-feed Schottky diode is required on the carrier PCB.

### 8.3 Exact `25.0 × 38.0 mm` PCB Floorplan & `layer1_pcb_carrier_xiao.stl` Housing Cutout
Board coordinate system: Origin `(0, 0)` = PCB center, `X ∈ [-12.50, +12.50] mm`, `Y ∈ [-19.00, +19.00] mm`, `Z = 0.00 mm` at PCB front (`F.Cu`), `Z = -1.60 mm` at PCB rear (`B.Cu`).

- **Top Layer (`F.Cu` ONLY):** Identical to Variant 1 & 2 — 12× Bridgelux 2835 LEDs (`C21639175`) at exact `6.50 × 6.50 mm` pitch (`0.0000 mm` error vs `optical_interface.json`), matte-black solder mask, zero other components, all vias tented.
- **4× M2 Mounting Holes (`Ø2.20 mm` NPTH, `Ø4.50 mm` screw keepout, `Ø5.40 mm` housing standoff boss):** `(±10.30, ±16.80) mm`.
- **Bottom Layer (`B.Cu`) Exact Component Placement:**
  - **`U1` (Seeed Studio XIAO, horizontal, USB-C pointing `+X`):**
    - Geometric PCB center = **`(+2.00, -2.50) mm`** -> XIAO PCB spans **`X ∈ [-8.50, +12.50] mm`**, **`Y ∈ [-11.40, +6.40] mm`**; outer 14 castellated pads span **`X ∈ [-6.47, +10.47] mm`**, **`Y ∈ [-12.64, +7.64] mm`** (stays **`>= 1.63 mm` clear** of bottom M2 `Ø5.40 mm` housing bosses!).
    - **Pad Row Polarity on `B.Cu` (USB-C facing `+X`):**
      - **Top row (`Y = +6.14 mm`, pads `+4.64..+7.64 mm`, directly facing `TM5020A`!):** Left-to-Right = `D7(8), D8(9), D9(10), D10(11), 3V3(12), GND(13), 5V(14)`.
      - **Bottom row (`Y = -11.14 mm`, pads `-12.64..-9.64 mm`):** Left-to-Right = `D6(7), D5(6), D4(5), D3(4), D2(3), D1(2), D0(1)`.
    - **Note for `C18212168` footprint origin:** Because `C18212168` origin is shifted `+0.64 mm` toward USB-C (`Y_body_center = -0.64 mm` in footprint local coords), if placing `C18212168` directly on `B.Cu` rotated so USB-C faces `+X`, place its footprint origin at **`(+2.64, -2.50) mm`** so its physical PCB right edge lands at exact `X = +12.50 mm`! (If using centered `COMM-SMD_14P-L21.2-W17.8-P2.54-TL` / custom centered 14P footprint, place origin at exact `(+2.00, -2.50) mm`.)
  - **`U2` (`TM5020A` SSOP-24, `C2980109`, horizontal `rot = 0°`):** Centered at **`(0.00, +13.00) mm`** (`X ∈ [-4.35, +4.35] mm`, `Y ∈ [+10.00, +16.00] mm` -> `2.36 mm` clear of XIAO top pads, `3.00 mm` from top edge, `3.30 mm` clear of top M2 `Ø5.40 mm` bosses!).
  - **Passives (`B.Cu`, flanking `U2` below `Y = +13.6 mm` to clear top M2 bosses):**
    - Left of `U2` (`X ∈ [-11.50, -5.00] mm`, `Y ∈ [+8.80, +13.60] mm`): `C1` (`10 µF 0805`), `C2` (`100 nF 0603`), `C3` (`100 nF 0603` adjacent to Pin 24 `VDD`).
    - Right of `U2` (`X ∈ [+5.00, +11.50] mm`, `Y ∈ [+8.80, +13.60] mm`): `R1` (`910 Ω 0603`, adjacent to Pin 23 `R-EXT` with Kelvin trace directly to Pin 1 `GND`), `R2` (`10 kΩ 0603`, adjacent to Pin 21 `/OE`).
- **3D-Printed Rear Cap (`layer1_pcb_carrier_xiao.stl`) Cutout & Envelope Spec:**
  - Outer envelope matches identical `29.5 × 42.5 mm` Layers 2–4 drop-in interface (`wall_side_x = 2.00 mm`, `+X` wall spans `X ∈ [+12.75, +14.75] mm`).
  - Rear cavity floor `Z_cavity_floor = -8.40 mm` (`6.80 mm` clear behind `B.Cu`, clearing `5.20 mm` XIAO height + internal FPC antenna clearance), rear exterior wall `Z_rear = -10.40 mm` (`2.00 mm` solid backplate).
  - **Right-Edge (`+X`) USB Type-C Cable-Boot Cutout:**
    - `Y_center = -2.50 mm`, **`width_y = 13.00 mm`** (`Y ∈ [-9.00, +4.00] mm` — clears `12.0 mm` cable overmolds and stays `0.70 mm` clear of lower dovetail boss `Y = -9.70 mm` and `5.70 mm` clear of upper dovetail boss `Y = +9.70 mm`!).
    - `Z_center = -5.00 mm`, **`height_z = 6.80 mm`** (`Z ∈ [-8.40, -1.60] mm`, corner radius `1.2 mm` — clears `6.5 mm` cable overmold while leaving `1.60 mm` solid top lip `[ -1.60, 0.00 ]` for the Layer 1–2 light-trap tongue and `2.00 mm` solid rear backplate!).

### 8.4 Variant 3 (`AIO_XIAO_TypeC`) Verified LCSC BOM (19 Components / 6 Unique Lines)
| Designators | Qty | Component | Verified LCSC | Layer | Key Requirement |
| :--- | :-: | :--- | :---: | :---: | :--- |
| `D1–D12` | 12 | Bridgelux Thrive 2835 2700K CRI 97 LED | **`C21639175`** | Top (`F.Cu`) | Exact `6.50 × 6.50 mm` grid |
| `U1` | 1 | Seeed Studio XIAO ESP32C3 (`113991054`) *(or C6 / S3 `C20467913`)* | **`C18212168`** | Bottom (`B.Cu`) | 14-pad castellated SMD (`3.0×1.7 mm`), central keepout |
| `U2` | 1 | Titan Micro `TM5020A` 16-ch CC Driver (SSOP-24) | **`C2980109`** | Bottom (`B.Cu`) | `VDD = +3V3`, Pin 5 symbol name `"OUTO"` |
| `R1` | 1 | `910 Ω ±1% 0603` (`R_EXT`, `19.45 mA <= 20 mA`) *(alt Basic `1 kΩ` `C21190`)* | **`C23264`** | Bottom (`B.Cu`) | Kelvin GND trace directly to `U2` Pin 1 |
| `R2` | 1 | `10 kΩ ±1% 0603` Basic (`/OE` pull-up to `+3V3`) | **`C25804`** | Bottom (`B.Cu`) | Prevents LED flash during MCU boot |
| `C1` | 1 | `10 µF 25V X5R 0805` Basic (`+5V` LED rail bulk) | **`C15850`** | Bottom (`B.Cu`) | Close to XIAO `5V`/`GND` pads |
| `C2`, `C3` | 2 | `100 nF 50V X7R 0603` Basic (`C2`: `+5V`, `C3`: `U2 VDD`) | **`C14663`** | Bottom (`B.Cu`) | `C3` within `<= 2 mm` of `U2` Pin 24 |
