# LoRa Modbus End Node — Schematic Review

## 1. Header & Run Metadata

| Field | Value |
|---|---|
| **Project / Revision** | `LoRa Modbus End Node (non-isolated, CBT6)` (`rev B-test4`) |
| **Schematic** | [LoRa_Modbus_Node.kicad_sch](file:///C:/rms/LoRa_Modbus_Node/LoRa_Modbus_Node.kicad_sch) (KiCad `9.0.4`, `1` sheet, `A2`, re-annotated `2026-12-10 19:22`) |
| **Detected Mode** | `Pipeline` (`lora-modbus-node-architecture.json` + `.kisch` + single-sheet `hw-schematic` layout) |
| **Upstream Intent Inputs** | [lora-modbus-node-architecture.json](file:///C:/rms/LoRa_Modbus_Node/lora-modbus-node-architecture.json), [lora-modbus-node-block-diagram.drawio](file:///C:/rms/LoRa_Modbus_Node/lora-modbus-node-block-diagram.drawio) (`System` + `Power tree`), [SX1262_LoRa_Module.kicad_sch](file:///C:/rms/LoRa---IOT/SX1262_LoRa_Module/SX1262_LoRa_Module.kicad_sch) |
| **Automated Tools Run** | `kicad-cli 9.0.4` (`out/erc.json`, `out/LoRa_Modbus_Node.net`, `out/bom.csv`, `out/LoRa_Modbus_Node.pdf` — fresh exports), `kicad-happy` (`analyze_schematic.py` v1.4.0 → `out/kicad-happy.json`), `schematic_review_check.py` (`out/schematic-review-check.json`), `stock_check.py` (live JLCPCB check for 200 boards, incl. updated `J3` `C5155080` & `R7` `C3013202`) |
| **Project Overrides** | None (`house-rules.md` not present in project folder; skill defaults applied) |
| **Review Date** | `2026-12-10` (Re-run #2 — post-fix & diagram sync) |

---

## 2. Verdict

> **VERDICT: `PASS WITH WARNINGS`** *(0 `BLOCKER`s, 0 `UNVERIFIED` active ICs — all 4 prior blockers and `U5.VIN` cap warning are CLOSED)*

| Severity | Count |
|---|---:|
| `BLOCKER` | 0 |
| `WARNING` | 4 |
| `INFO` | 4 |
| `UNVERIFIED` | 0 |
| `False Positives / Waivers` | 5 |
| `Skipped Checks` | 1 |

**Executive summary:**
- **All prior blockers, `STYLE-002`, and `F1` LCSC are resolved:** (1) `J3` (`C5155080`, `26.2×` `OK`), (2) `R7` (`C3013202`, `1,586×` `OK`), (3) `C20` (`U5.VIN`) upgraded to **`10 uF 25V`** (`C96446`, Basic), (4) `F1` updated to **`XFCN PTF-77` (`C717030`, `479×` `OK`, `FUSE-TH_PTF-77_5x20mm`)** with kitting note for a Tier-1 5×20 mm T1A 250 VAC slow-blow fuse + BS232 cover, (5) all 20 hidden `Decouples` fields synced to compact sequential RefDes (`U1`–`U7`, `PS1`, `L1`), and (6) `lora-modbus-node-architecture.json` + `lora-modbus-node-block-diagram.drawio` (`rev B-test4`) match with **`0` `ARCH-*` findings**.
- **Electrical & DFT sign-off:** `0` KiCad 9 ERC errors, `0` `kicad-happy` errors, `0` `SP-001` shorts, `0` derating/over-stress defects, all 8 active ICs/modules verified pin-for-pin against datasheets and `SX1262_LoRa_Module.kicad_sch`, and **100% bed-of-nails coverage** (`39` `D1.5mm`, `in_bom=no` pads).
- **Remaining sourcing items before ordering 200 boards:** Reserve `THIN` stock on `RV1` (`MOV-14D471KTR`, `3.5×`) and combined `J1`+`J4` (`1715747`, `3.15×`), confirm `L1` (`C279948`) stock directly on JLCPCB, kit 5×20 mm T1A fuses + BS232 covers for `F1`, and add an internal MPN for `U7`.

---

## 3. Blockers & Actionable Findings

| # | Rule ID | Pass | Severity | RefDes / Net / Block | Finding | Checked Against | Recommended Fix |
|---|---|---|---|---|---|---|---|
| 1 | `HR-004` | Pass 3 | `WARNING` | `RV1` (`C2655516`) & `J1`+`J4` (`C5443561`) | Live JLCPCB stock is **`THIN`**: `RV1` (`MOV-14D471KTR`) has `760` stock vs. 215 req (**3.5×**); `J1`+`J4` (`1715747`, 2×/board = 425 req) have `1,340` stock (**3.15×** combined). | Live `stock_check.py` (`2026-12-10`) | Reserve 215× `MOV-14D471KTR` and 425× `1715747` now (or approve second sources). |
| 2 | `HR-004` | Pass 3 | `WARNING` | `L1` (`SWPA4030S2R2NT`, `C279948`) & `Y2` (`C648985`) | Live `stock_check.py` returned `?` (`stock: null`) for `L1` (`C279948`), and `Y2` (`7B008000I01`, `C648985`) is near the 5× line (`1,380` stock = `6.4×`). | Live `stock_check.py` (`2026-12-10`) | Verify `C279948` availability directly on JLCPCB SMT Parts Library before ordering. |
| 3 | `HR-002` | Pass 3 | `WARNING` | `U7` (`SX1262 module (Innov)`) | `U7` has blank `MPN`, `Manufacturer`, and `LCSC` fields (in-house reused module), leaving BOM MPN/LCSC coverage at `74/75`. | `out/bom.csv`, `house-rules.md` | Populate an internal assembly MPN (e.g., `INNOV-SX1262-AS923`) and `Manufacturer="Innov"` with `Note="in-house module; no LCSC"`. |
| 4 | `HR-005` | Pass 3 | `WARNING` | `R4` (`1 kΩ`) / `D1` (`RED +5V`) | House default for a `5 V` indicator LED is `2.2 kΩ` (~1.4 mA); schematic uses `1 kΩ` (~3.0 mA at $V_f \approx 2.0\text{ V}$, 9 mW — electrically safe, consolidates BOM with `R14..R17`). | `house-rules.md` (`HR-005`) | Acceptable as-is for BOM consolidation (waive) or change `R4` to `2.2 kΩ` for uniform LED brightness. |
| 5 | `HR-002` | Pass 3 | `INFO` | `R7` (`FRC0603F4533TS`, `C3013202`) & `F1` (`PTF-77`, `C717030`) | `R7` lists `Manufacturer="FH"` while LCSC `C3013202` is `FOJAN`; `F1` (`XFCN PTF-77`) is a 5×20 mm fuseholder requiring separate kitting of a Tier-1 T1A 250 VAC slow-blow fuse + BS232 cover. | `out/bom.csv` vs. LCSC API | Update `R7` `Manufacturer` to `FOJAN`; include 5×20 mm T1A cartridge + BS232 cover in assembly kitting BOM. |
| 6 | `ELEC-004` | Pass 2 | `INFO` | `U7.8` / `LORA_NSS` (`PA4`) | Unlike `FLASH_CS` (`R2` 10 kΩ pull-up), `LORA_NSS` relies on SX1262's internal pull-up (no external pull-up on carrier or `SX1262_LoRa_Module.kicad_sch`). | `SX1262_LoRa_Module.kicad_sch` + `LoRa_Modbus_Node.net` | Optional hardening: add a 10 kΩ pull-up (`C25804`) on `LORA_NSS` to `+3V3_SW`. |
| 7 | `ELEC-001` | Pass 2 | `INFO` | Local `datasheets/` directory (`DS-002`) | No `datasheets/` directory exists in `C:\rms\LoRa_Modbus_Node`. All active ICs were verified via web datasheets + local `SX1262_LoRa_Module.kicad_sch`. | `kicad-happy:DS-002` | Save PDFs in `C:\rms\LoRa_Modbus_Node\datasheets\` for offline repeatability. |
| 8 | `ARCH-004` | Pass 1 | `INFO` | `U7` passive 32 MHz crystal & `PS1` FTDI back-feed | Reused `SX1262` module uses a passive 32 MHz crystal (watch SF11/SF12 drift at −10/+60 °C); also confirm `PS1` (`IRM-05-5`) back-feed current on first bench unit when powered via `J2`/`D2` FTDI 5 V with AC unplugged. | `lora-modbus-node-architecture.json` Risks | Verify both during first-article bench & thermal testing. |

---

## 4. Pass 1 — Architecture & Intent Traceability

### 4.1 Block Coverage (`17/17` blocks matched — `0` `ARCH-001` / `ARCH-003` diffs)
| Upstream Block (`lora-modbus-node-architecture.json`) | Expected Part / Alt | Schematic RefDes (re-annotated) | Status | Notes |
|---|---|---|---|---|
| `AC input terminal` (`j_ac`) | Phoenix `1715747` (4P 5.08) | `J1` (`1715747`, `C5443561`) | **MATCH** | Pin 3 NC creepage gap between `AC_N` & `PE`. |
| `Mains protection` (`ac_prot`) | XFCN `PTF-77` (5×20 holder) + Bourns `MOV-14D471KTR` | `F1` (`PTF-77`, `C717030`), `RV1` (`MOV-14D471KTR`) | **MATCH** | 5×20 mm holder (kit T1A 250 VAC slow-blow + BS232 cover) + 300 VAC 14 mm MOV L–N. |
| `Isolated AC-DC 5 V` (`acdc`) | Mean Well `IRM-05-5` (`C48603696`) | `PS1` (`IRM-05-5`, `C48603696`) | **MATCH** | `+5V` output + `C3`/`C4` + `D1`/`R4` LED. |
| `3.3 V buck (+3V3_AO)` (`buck`) | TI `TLV62569DBVR` (`C141836`) | `U3` (`TLV62569DBVR`), `L1` (`SWPA4030S2R2NT`), `R7`/`R5`, `C14`/`C15` | **MATCH** | `R7` updated to in-stock `C3013202` (`453k`); $V_{\text{out}} = 3.318\text{ V}$. |
| `3.3 V load switch (+3V3_SW)` (`lsw`) | TI `TPS22918DBVR` (`C131941`) | `U5` (`TPS22918DBVR`), `C20` (`10uF 25V`), `C22`, `C23` (`1nF`), `R10`, `JP2` | **MATCH** | `C20` upgraded to `10 uF 25V` (`C96446`) per TI datasheet. |
| `Hang timer` (`tpl`) | TI `TPL5010DDCR` (`C473912`) | `U1` (`TPL5010DDCR`), `R1` (`22k 1%`), `R3` (`100k`), `C1` | **MATCH** | 60 s window on `+3V3_AO`; `JP2` isolates `WDT_RSTN` for debug. |
| `RS-485 terminal` (`j_485`) | Phoenix `1715747` (4P 5.08) | `J4` (`1715747`, `C5443561`) | **MATCH** | `1=A`, `2=B`, `3=GND`, `4=PE` (shield). |
| `RS-485 protection` (`p_485`) | ProTek `PSM712-LF-T7` + 120 Ω + 680 Ω | `D7` (`PSM712-LF-T7`), `R18` (120 Ω) + `JP3`, `R12`/`R13` (680 Ω) | **MATCH** | Exact flow-through protection order ahead of `U6`. |
| `RS-485 transceiver` (`xcvr`) | TI `SN65HVD72DR` (`C48125`) | `U6` (`SN65HVD72DR`, `C48125`), `C24` | **MATCH** | 3.3 V half-duplex, internal `DE` PD & fail-safe. |
| `MCU` (`mcu`) | `STM32F103CBT6` (`C8304`) | `U4` (`STM32F103CBT6`, `C8304`) | **MATCH** | 128 KB Flash, all 5 VDD / 4 VSS connected & decoupled. |
| `LoRa radio module` (`lora`) | `SX1262 module (Innov)` | `U7` (`SX1262 module (Innov)`), `C25`/`C26` | **MATCH** | 10/10 pins verified against `SX1262_LoRa_Module.kicad_sch`. |
| `Antenna path` (`ant`) | u.FL → SMA bulkhead pigtail | Integrated on `U7` | **MATCH** | Carried by reused module. |
| `Clocks` (`clocks`) | HD `7B008000I01` (8 MHz) + Epson `32.768 kHz` | `Y2` (`C648985`) + `C5`/`C12` (`12pF`); `Y1` (`C94674`) + `C6`/`C7` (`6.8pF`) | **MATCH** | Load caps match crystal $C_L$ ratings (`10 pF` / `7 pF`). |
| `Data buffer flash` (`flash`) | Winbond `W25Q32JVSNIQ` (`C5355146`) | `U2` (`W25Q32JVSNIQ`), `R2` (`10k`), `C2` | **MATCH** | SPI2 + `R2` CS pull-up; `/WP` & `/HOLD` on `+3V3_SW`. |
| `Service, debug & FTDI` (`svc`) | `J3` (`FTSH-105-01-L-DV-K`) + `J2` (`4P FTDI`) | `J3` (`C5155080`), `J2` (`C492403`), `D2` (`B5819W`), `R8`/`R9` (`1k`), `JP1`, `R11`, `C18` | **MATCH** | `J3` upgraded to in-stock `C5155080` (`26.2×`). |
| `Indicators` (`leds`) | Lite-On `LTST-C191KRKT` ×5 | `D1` (`+5V`), `D3..D6` (`PWR`, `LORA TX`, `RS-485`, `FAULT`), `R4`/`R14..R17` | **MATCH** | All 5 LEDs `C125099` with `1 kΩ` resistors. |
| `Buttons` (`button`) | C&K `KSC221JLFS` ×2 | `SW1` (`USER`, `R19` 10 kΩ + `C27` 100 nF), `SW2` (`RESET` → `WDT_MRST`) | **MATCH** | `SW2` triggers full power cycle via `U1`. |

### 4.2 Interface & Voltage Domain Contract
| From → To | Protocol / Signals | Expected Voltage | Schematic Nets | Status | Notes |
|---|---|---|---|---|---|
| `J1` → `F1`/`RV1` → `PS1` | AC Mains (`L / N / PE`) | 230 VAC (Hazardous) | `AC_L_IN` → `AC_L`, `AC_N`, `PE` | **PASS** | Isolated across `PS1`; Pin 3 NC gap on `J1`. |
| `U4` ↔ `U6` | `USART2` (`TX/RX/DE`) | 3.3 V | `PA2=RS485_TX → DI`, `PA3=RS485_RX ← RO`, `PA1=RS485_DE → DE/~RE` | **PASS** | Direction & internal `DE` pull-down verified. |
| `U6` ↔ `J4` | `RS-485` (`A/B/COM/SHLD`) | SELV Differential | `RS485_A`, `RS485_B`, `GND`, `PE` | **PASS** | Shield (`J4.4`) ties to `PE` only. |
| `U4` ↔ `U7` | `SPI1` + Control | 3.3 V | `PA4..7` (`LORA_NSS/SCK/MISO/MOSI`), `PB0=BUSY`, `PB1=DIO1`, `PB10=NRST`, `PB11=ANT_SW` | **PASS** | 10/10 module pins match `SX1262_LoRa_Module.kicad_sch`. |
| `U4` ↔ `U2` | `SPI2` | 3.3 V | `PB12=FLASH_CS`, `PB13=FLASH_SCK`, `PB14=FLASH_MISO`, `PB15=FLASH_MOSI` | **PASS** | Standard SPI mode; `R2` 10 kΩ pull-up on `FLASH_CS`. |
| `U4` ↔ `J3` / `J2` | `SWD` + `USART1` + `BOOT0` | 3.3 V (5 V FTDI via `D2`) | `PA13=SWDIO`, `PA14=SWCLK`, `PA9=UART1_TX`, `PA10=UART1_RX`, `BOOT0`, `NRST` | **PASS** | `R8`/`R9` (1 kΩ) limit FTDI fault current; `PA9`/`PA10` are 5 V-tolerant (`FT`). |
| `U1` ↔ `U5` ↔ `U4` | Hang-timer power-cycle | 3.3 V (`+3V3_AO` / `+3V3_SW`) | `WDT_RSTN` → `JP2` → `WDT_ON`, `PA0=WDT_DONE` | **PASS** | `R3` (100 kΩ to GND) prevents `+3V3_AO` back-powering `U4` while `+3V3_SW` is off. |

### 4.3 Candidate Part Diff
- **0 diffs** — 100% of schematic parts match [lora-modbus-node-architecture.json](file:///C:/rms/LoRa_Modbus_Node/lora-modbus-node-architecture.json) (`rev B-test4`).

### 4.4 Field I/O Protection Chains
| Connector / Domain | Expected Chain (`field-io-protection.md`) | Observed Schematic Chain | Status | Notes |
|---|---|---|---|---|
| `J1` (`AC IN`, `mains` hazardous) | Terminal → Slow-blow fuse (L) → MOV (L–N, 275–300 VAC) → Isolated AC-DC | `J1` (1=L, 2=N, 3=NC, 4=PE) → `F1` (`PTF-77` `C717030` + T1A 5×20) → `RV1` (`MOV-14D471KTR`) → `PS1` (`IRM-05-5`) | **PASS** | Exact chain order; Pin 3 NC enforces N–PE creepage gap. |
| `J4` (`RS-485`, SELV field) | Terminal → TVS (`PSM712`) → Fail-safe bias + Switchable 120 Ω → Transceiver | `J4` (A/B/GND/PE) → `D7` (`PSM712-LF-T7`, 1=A, 2=B, 3=GND) → `R18` (120 Ω) + `JP3` + `R12`/`R13` (680 Ω) → `U6` (`SN65HVD72DR`) | **PASS** | Exact chain order; `J4.4` shield ties to `PE` only. |
| `J2`, `J3`, `SW1`, `SW2` | Internal-only (`field: false`, inside IP65 lid) | `J2` adds `R8`/`R9` (1 kΩ) + `D2` (`B5819W`) reverse-feed block | **PASS** | Protected inside IP65 enclosure. |

### 4.5 Power Tree & Capacity (`check_model.py` Power Review: **`PASS`** @ 70 °C)
| Rail | Source / Part | Rated / At 70 °C | Worst-Case Load (typ) | Margin | Status |
|---|---|---|---|---|---|
| `+5V` | `PS1` (`Mean Well IRM-05-5`) | 1000 mA / **500 mA @ 70 °C** (safe limit `350 mA`) | `212 mA` (`37 mA` typ; ≈ 1.49 W AC in) | **58%** (> 30%) | **PASS** |
| `+3V3_AO` | `U3` (`TI TLV62569DBVR`) | 2000 mA / 2000 mA (safe limit `1400 mA`) | `267 mA` (`43 mA` typ; $T_J \approx 99^\circ\text{C}$ max / $75^\circ\text{C}$ avg) | **87%** (> 30%) | **PASS** |
| `+3V3_SW` | `U5` (`TI TPS22918DBVR`) | 2000 mA / 2000 mA (safe limit `1400 mA`) | `267 mA` (`43 mA` typ; ~14 mV drop) | **87%** (> 30%) | **PASS** |

### 4.6 Firmware Pin-Map Cross-Check
- **N/A** — No firmware `pins.h` provided (listed in Section 8).

---

## 5. Pass 2 — Electrical, ERC & Per-IC Audit

### 5.1 KiCad 9 ERC Summary
- **Errors: `0`** | **Warnings: `1`** (fresh `out/erc.json`, KiCad `9.0.4`, `2026-12-10 19:33`).
- Sole warning: `lib_symbol_mismatch` on `L1` (`SWPA4030S2R2NT`) — documented false positive (Section 7). All 5 rails carry `PWR_FLAG`.

### 5.2 `kicad-happy` Triaged Findings (`out/kicad-happy.json` — 0 errors, 4 warnings, 38 info)
| Rule / Category | Severity | RefDes / Net | Summary | Disposition | Justification / Fix |
|---|---|---|---|---|---|
| `DS-002` | `warning` | Project | No `datasheets/` directory found (74/75 parts have MPNs) | **Info / Closed via Web** | All 8 active ICs/modules verified via official web datasheets + `SX1262_LoRa_Module.kicad_sch`. |
| `PU-001` | `warning` | `U4.7` (`NRST`) | `U4` pin `NRST` missing external pull-up resistor | **False Positive** | STM32F103CBT6 has a permanent internal ~40 kΩ pull-up on `NRST` (ST DS5319 / AN2586); `C18` (100 nF) is standard. |
| `PU-001` | `warning` | `U1.3` (`WDT_MRST`) | `U1` pin `DELAY/M_RST` missing pull-up resistor | **False Positive** | TI `TPL5010` requires a pull-**down** (`R1` = 22.0 kΩ 1% to GND) to program the 60 s window; pulling high triggers permanent reset. |
| `PU-001` | `warning` | `U1.6` (`WDT_RSTN`) | `U1` pin `RSTn` missing pull-up resistor | **False Positive** | Open-drain `RSTn` is pulled up to `+3V3_AO` by `R10` (10 kΩ) via `JP2` in production, and intentionally isolated when `JP2` is open for debug. |

### 5.3 Per-IC Datasheet Verification
| RefDes | Part / MPN | Datasheet Source | Pinout / Power | Decoupling | Straps / EN / Reset | Math / Buses | Status |
|---|---|---|---|---|---|---|---|
| `PS1` | Mean Well `IRM-05-5` | Mean Well `IRM-05` datasheet + `PWRM-TH_IRM-05-5.kicad_mod` | **PASS** (`1=AC/L`, `2=AC/N`, `3=+V`, `4=-V`; physical geometry matches Case 222A) | **PASS** (`C4` 10 µF 25 V + `C3` 100 nF) | N/A | **PASS** (500 mA @ 70 °C vs. 212 mA max → 58% margin) | **PASS** |
| `U3` | TI `TLV62569DBVR` | TI `TLV62569` SLVSDG1C (SOT-23-5) | **PASS** (`1=EN (+5V)`, `2=GND`, `3=SW`, `4=VIN (+5V)`, `5=FB`) | **PASS** (`C10` 10 µF + `C9` 100 nF in; `C14`+`C15` 2×22 µF 10 V out) | **PASS** (`EN` tied to `+5V`) | **PASS** ($V_{\text{out}} = 0.6 \times (1 + 453/100) = 3.318\text{ V}$; `L1` 2.2 µH / 2.95 A $I_{\text{sat}}$) | **PASS** |
| `U5` | TI `TPS22918DBVR` | TI `TPS22918` SLVSCY3 (SOT-23-6) | **PASS** (`1=VIN (+3V3_AO)`, `2=GND`, `3=ON`, `4=CT`, `5=QOD (+3V3_SW)`, `6=VOUT (+3V3_SW)`) | **PASS** (`C20` **10 µF 25 V** $\ge 1\,\mu\text{F}$ on `VIN`; `C22` 100 nF on `VOUT`) | **PASS** (`R10` 10 kΩ PU to `+3V3_AO`) | **PASS** (`QOD` → `VOUT` ~25 Ω discharge in 320 ms; `C23` 1 nF soft-start) | **PASS** |
| `U4` | ST `STM32F103CBT6` | ST `STM32F103x8/xB` DS5319 (LQFP48) | **PASS** (`1=VBAT`, `9=VDDA`, `24/36/48=VDD_1..3` on `+3V3_SW`; `8/23/35/47` on `GND`) | **PASS** (`C11/13/17/19/21` 100 nF + `C8/C16` 10 µF) | **PASS** (`BOOT0` `R11` 10 kΩ PD + `JP1`/`J3`; `BOOT1` `R6` 10 kΩ PD; `NRST` `C18` 100 nF) | **PASS** (`Y2` 8 MHz 10 pF w/ `C5`/`C12` 12 pF; `Y1` 32.768 kHz 7 pF w/ `C6`/`C7` 6.8 pF) | **PASS** |
| `U6` | TI `SN65HVD72DR` | TI `SN65HVD72` datasheet (SOIC-8) | **PASS** (`1=RO`, `2=~RE`, `3=DE`, `4=DI`, `5=GND`, `6=A`, `7=B`, `8=VCC`) | **PASS** (`C24` 100 nF) | **PASS** (internal `DE` pull-down + `DI` pull-up) | **PASS** (`R12`/`R13` 680 Ω bias, `R18` 120 Ω + `JP3`, `D7` `PSM712`) | **PASS** |
| `U7` | `SX1262 module (Innov)` | Local [SX1262_LoRa_Module.kicad_sch](file:///C:/rms/LoRa---IOT/SX1262_LoRa_Module/SX1262_LoRa_Module.kicad_sch) | **PASS** (10/10 pins match module `J1`) | **PASS** (`C25` 10 µF 25 V + `C26` 100 nF) | **INFO** (`NSS`/`NRST` use SX1262 internal pull-ups) | **PASS** (SPI1 `PA4..7`) | **PASS** |
| `U2` | Winbond `W25Q32JVSNIQ` | Winbond `W25Q32JV` datasheet (SOIC-8) | **PASS** (`1=~CS`, `2=DO`, `3=/WP`, `4=GND`, `5=DI`, `6=CLK`, `7=/HOLD`, `8=VCC`) | **PASS** (`C2` 100 nF) | **PASS** (`R2` 10 kΩ CS PU; `/WP` & `/HOLD` tied to `+3V3_SW` for Standard SPI) | **PASS** (SPI2 `PB12..15`) | **PASS** |
| `U1` | TI `TPL5010DDCR` | TI `TPL5010` datasheet (SOT-23-6) | **PASS** (`1=VDD (+3V3_AO)`, `2=GND`, `3=DELAY/M_RST`, `4=DONE`, `5=WAKE NC`, `6=RSTn`) | **PASS** (`C1` 100 nF) | **PASS** (`R3` 100 kΩ PD on `DONE`; `JP2` isolates `RSTn`) | **PASS** (`R1` = `22.0 kΩ 1%` → 60 s window; `RSTn` = 320 ms open-drain) | **PASS** |

### 5.4 Component Derating, Boot Straps & Protection Math
| RefDes / Net | Check | Calculation / Rating | Margin | Status | Notes |
|---|---|---|---|---|---|
| `C4`, `C10` (`+5V`), `C8`, `C16`, `C20`, `C25` (`+3V3_*`) | Ceramic cap derating (`DER-002`) | `10 uF 25 V` (`C96446`) on `3.3–5.0 V` rails | `5.0–7.5×` | **PASS** | Basic Samsung 0603 X5R. |
| `C14`, `C15` (`+3V3_AO`) | Ceramic cap derating (`DER-002`) | `22 uF 10 V` (`C86295`) on `3.32 V` rail | `3.01×` | **PASS** | ~22–28 µF effective under 3.3 V DC bias. |
| `C1..C3`, `C9`, `C11`, `C13`, `C17..C19`, `C21`, `C22`, `C24`, `C26`, `C27` | Ceramic cap derating (`DER-002`) | `100 nF 50 V` (`C14663`) on `3.3–5.0 V` rails | `10–15×` | **PASS** | Basic YAGEO X7R 50 V. |
| `R4` (`1 kΩ` on `+5V`) | LED resistor & power (`HR-005`, `DER-002`) | $I \approx 3.0\text{ mA}$; $P = 9\text{ mW}$ vs. 100 mW 0603 | `11×` power | **WARN (`HR-005`)** | Safe electrically; `1 kΩ` vs. `2.2 kΩ` house default for 5 V LEDs. |
| `R12`, `R13` (`680 Ω`) + `R18` (`120 Ω`) | RS-485 bias & termination | Idle $V_{AB} \approx 268\text{ mV} > 200\text{ mV}$; `R18` avg < 25 mW | Safe | **PASS** | Clean fail-safe margin with `JP3` fitted. |
| `D2` (`B5819W`) | FTDI 5 V Schottky OR-ing | 40 V / 1 A vs. 5 V / 212 mA max | `4.7×` current | **PASS** | Prevents back-feed into USB FTDI adapter. |
| `U4` `BOOT0` / `BOOT1` & digital nets | Boot straps & pull conflicts (`ELEC-005`) | `BOOT0` (`R11` 10 kΩ PD), `BOOT1` (`R6` 10 kΩ PD); 0 conflicting pull-up/pull-down dividers | Clean | **PASS** | Verified across all 56 nets. |
| `U1` (`TPL5010`) | External watchdog (`ELEC-007`) | Present (`U1` + `U5` + `JP2` disable jumper) | — | **PASS** | Full power-cycle hang recovery. |

---

## 6. Pass 3 — House Rules, DFT & Production Sourcing

### 6.1 House Rules Summary
- **Passive sizes (`HR-001`)**: **PASS** — 100% of chip passives are `0603` (0 violations).
- **BOM fields (`HR-002`)**: **WARN** — `74/75` populated parts have complete `LCSC` + `MPN` + `Manufacturer` (only in-house `U7` is blank; minor `Manufacturer` typo `FH` → `FOJAN` on `R7` `C3013202`).
- **Indicator LEDs (`HR-005`)**: **WARN (minor)** — Both main rails (`+5V` `D1`, `+3V3_SW` `D3`) covered; `R4` is `1 kΩ` vs. `2.2 kΩ` default.
- **Net naming & DNP (`HR-006`)**: **PASS** — Clean rail/signal names, 0 DNP parts.
- **Pipeline style (`STYLE-001`, `STYLE-002`)**: **PASS** — Single-page `A2`, empty title block, and all 20 bypass-capacitor `Decouples` fields synced to the compact sequential RefDes (`U1`–`U7`, `PS1`, `L1`).

### 6.2 Bed-of-Nails Testability (DFT) Coverage (`39` test points)
| Coverage Target | Covered | Missing | Notes |
|---|---|---|---|
| Power rails & GND (`DFT-001`) | `+5V` (`TP7`), `GND` (`TP8`), `PE` (`TP2`), `+3V3_AO` (`TP1`, `TP12`), `+3V3_SW` (`TP11`, `TP24`) | None (`100%`) | Full rail/GND coverage across sections. |
| Programming / debug (`DFT-001`) | `NRST` (`TP18`), `BOOT0` (`TP20`), `SWDIO` (`TP14`), `SWCLK` (`TP15`), `UART1_TX` (`TP16`), `UART1_RX` (`TP17`) | None (`100%`) | Full SWD + USART1 bootloader fixture access. |
| Inter-block / field / control (`DFT-002`, `DFT-003`) | `WDT_*` (`TP5`, `TP9`, `TP13`, `TP19`, `TP38`), `RS485_*` (`TP21..23`, `TP32..33`), `LORA_*` (`TP25..27`, `TP31`, `TP34..37`), `FLASH_*` (`TP3`, `TP4`, `TP6`, `TP10`), `LED_*` (`TP28..30`), `BTN_USER` (`TP39`) | `FTDI_5V/TX/RX` (on `J2` 2.54 mm header), `BOOT1` (tied via `R6` to GND) | All 39 `TP*` use `TestPoint:TestPoint_Pad_D1.5mm` and `in_bom = no`. |
| Section coverage (`DFT-002`) | All 8 sections covered | None | Mains HV nodes intentionally excluded from SELV bed-of-nails fixture. |

### 6.3 BOM & Sourcing Audit (`HR-003`, `HR-004` — Live JLCPCB Check `2026-12-10`, 200 boards)
- **Live Summary:** **`0 SHORT`** (down from 2!), `38 OK`, `2 THIN` (counting combined `J1`+`J4`), `3 unknown (?)`; estimated parts cost ≈ **\$13.73 / board** (~$2,746 for 200 boards, excluding `F1` & `U7`) + **\$57.00** for 19 Extended parts.
- **Replacements verified live `OK`:** `J3` (`FTSH-105-01-L-DV-K`, `C5155080`: `5,627` stock / `26.2×`) and `R7` (`FRC0603F4533TS`, `C3013202`: `340,900` stock / `1,586×`).

| Status | Count | Flagged Parts |
|---|---|---|
| `SHORT` / Obsolete (`HR-003` `BLOCKER`) | **`0`** | None — both prior `SHORT` items (`J3`, `R7`) are now resolved and verified `OK`. |
| `THIN` / Watchlist (`HR-004` `WARNING`) | `3` | **`RV1`** (`MOV-14D471KTR`, `C2655516`: `760` = **3.5×**); **`J1`+`J4`** (`1715747`, `C5443561`, 2×/board = 425 req vs. `1,340` = **3.15×**); **`Y2`** (`C648985`: `1,380` = `6.4×`, near 5× line). |
| Unknown Stock (`?`) / Missing Fields (`WARNING`) | `2` | **`L1`** (`SWPA4030S2R2NT`, `C279948` — `stock: null`, verify directly on JLCPCB); **`U7`** (in-house module, missing `LCSC`/`MPN`/`Manufacturer`). |

---

## 7. False Positives & Waivers

| Source / Rule ID | RefDes / Net | Reported Finding | Technical Justification / Waiver |
|---|---|---|---|
| KiCad 9 ERC (`lib_symbol_mismatch`) | `L1` (`SWPA4030S2R2NT`) | Symbol doesn't match copy in library `LoRa_Modbus_Node` | Known EasyEDA 0.01 mm arc redraw artifact when KiCad 9 loads 2021-format library symbols; netlist connectivity is unaffected (`Tools → Update Symbols from Library` resolves cosmetically). |
| `kicad-happy` (`PU-001`) | `U4.7` (`NRST`) | Missing pull-up resistor on `NRST` | STM32F103CBT6 has a permanent internal ~40 kΩ pull-up resistor on `NRST` (ST DS5319 / AN2586); `C18` (100 nF) alone is ST's standard circuit. |
| `kicad-happy` (`PU-001`) | `U1.3` (`WDT_MRST`) | Missing pull-up resistor on `DELAY/M_RST` | TI `TPL5010` requires a pull-down resistor (`R1` = 22.0 kΩ 1% to GND) to set the 60 s watchdog interval; pulling up would hold manual reset continuously active. |
| `kicad-happy` (`PU-001`) | `U1.6` (`WDT_RSTN`) | Missing pull-up resistor on `RSTn` | Open-drain `RSTn` is pulled up to `+3V3_AO` via `R10` (10 kΩ) through `JP2` in production; when `JP2` is removed for SWD/bootloader programming, `WDT_RSTN` is intentionally disconnected. |
| `kicad-happy` (`DS-002`) | Project | No local `datasheets/` directory | Closed in this review via web datasheet verification of all active ICs + local `SX1262_LoRa_Module.kicad_sch` verification. |

---

## 8. Unverified & Skipped Checks

| Check / IC | Category | Reason Skipped / Unverified | How to Close |
|---|---|---|---|
| Firmware pin-map cross-check (`ARCH-006`) | `ARCH-006` | No firmware `pins.h` header supplied for `LoRa_Modbus_Node`. | Pass `--pins <path/to/pins.h>` once firmware pin definitions exist. |
