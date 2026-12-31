# IEE 1819-B 现代复刻工程（IEE 10000 系列单平面背投显示管）

基于经典 **IEE 10000 / 1819-B** 单平面背投数字投影管原理的现代化可级联复刻项目。包含 **嘉立创EDA(专业版) 原生 4 板工程（全立创商城现货 BOM、0 DRC、USB Type-C 90Ω 等长差分对、手焊友好型 Seeed XIAO 邮票孔直贴版、一键 Gerber/BOM/CPL 贴片包）**、**OpenPE（KiCad 10 + ngspice-47）电路设计与仿真**、**双光学方案 3D 斯涅尔光线追迹验证与激光照排菲林（支持现货玻璃微透镜或嘉立创 3D 打印 8001 透明光敏树脂单片 3×4 复眼透镜阵列板直接平替）**、**4 层三明治免支撑 3D 打印结构 CAD（STL / STEP）** 以及 **全链路自动化零干涉/光路净空/热电/PCB 独立审计核验（27/27 E2E PASS）**。

![4 层三明治模块化暗盒爆炸图](mechanical/renders/exploded_4layer_sandwich.png)

---

## 核心架构与验证亮点

| 子系统 | 锁定方案与关键指标 | 验证结果 |
| :--- | :--- | :---: |
| **光学系统（锁定方案 A2，玻璃/SLA 双可选）** | `12×` Ø4.0 mm `f = 10.0 mm` 平凸 N-BK7 内缩共面微透镜（`α = 0.7918`，节距 `5.15 mm`）**或低成本直替单片 JLC3DP 8001 透明 SLA 树脂 3×4 微透镜阵列板**（`25.10 × 38.10 × 2.12 mm`，`1.75 mm` 防翘曲平底基板 + 12× 球面穹顶 `Ø3.80 mm`、`R2 = -5.026 mm`，完全满足嘉立创 8001 最小尺寸 `≥ 2.0 mm` 规范）+ `1×` Ø20.0 mm `f = 50.0 mm` 平凸 N-BK7 公共主物镜 | 玻璃版中心误差 **`≤ 0.004 mm`** / 多色 RMS **`0.159 mm`**；**8001 透明树脂单片版** 无需修改菲林/外筒/压盖，中心误差 **`0.014 mm ≤ 0.05 mm`**、多色 RMS **`0.151 mm`**、字高 **`10.69–10.80 mm`**、邻道重影 **`0.00%`** |
| **硬件电路（嘉立创EDA 专业版 4 板 + OpenPE 三款式）** | **原生立创EDA 专业版工程 `IEE-1819B-Replica`（含全 4 板，全立创商城实测现货器件，所有主控均为 USB Type-C）**：<br>• **Board 1 `Backplane_Cascade`**（款式 1）：25×38 mm 驱动背板（12× 2835 LED Top 面精确 `6.50 mm` 间距，`TM5020A` + `536 Ω` 恒流 `33 mA` + 左右 1×6 2.54mm 卧贴级联排针）<br>• **Board 2 `Master_ESP32C3_TypeC`**（款式 1 配套）：72×32 mm `ESP32-C3-MINI-1` + `USB Type-C` + `AMS1117-3.3` + `SN74AHCT125` 电平转换底板<br>• **Board 3 `AIO_ESP32C3_TypeC`**（款式 2）：25×38 mm 一体板集成 `ESP32-C3-MINI-1` + `TM5020A`（3.3V 供电配规格书严苛 `910 Ω` 恒流 `19.45 mA ≤ 20 mA`）+ `AP2112K-3.3` + 底部 `USB Type-C`<br>• **Board 4 `AIO_XIAO_TypeC`**（款式 3，**DIY 手焊极简版，仅 19 颗器件**）：25×38 mm 单模块背板，背面横向邮票孔直贴 **Seeed Studio XIAO（ESP32C3 / C6 / S3 跨型号兼容）**，免焊 LGA/USB-C/LDO/ESD，内置 **USB Type-C 从右侧（`+X`）优雅水平出线**，可平放桌面 | 4 板独立审计 **100% PASS**（[lceda_verification_report.md](verification/lceda_verification_report.md)）：**0 SCH DRC 错误**、**0 PCB DRC 违规**、**0 飞线**；Master/AIO USB 90Ω 差分对实测 `|ΔL_total| = 0.016 mm` / `0.004 mm`；XIAO 底部内区与左侧 RF 区 **0 铜皮/0 走线/0 过孔**；12 颗 LED 坐标误差 `0.0000 mm`；`ngspice-47` 瞬态热电核验通过 |
| **3D 打印结构（CadQuery）** | 4 层三明治模块化暗盒（单模块外廓 `29.5 × 42.5 × 64.2 mm`，含 **2.10 mm 防翘曲 12 孔微透镜前压盖**实现 **全免胶机械夹紧**，可直接嘉立创 SLA 打印）+ 3 款可互换 Layer 1 背盖（级联版 / 一体 ESP32 版 / **XIAO 右出线 USB-C 极简版**）+ **单片透明 SLA 微透镜板（`2.12 mm` 厚，STEP 含 12 个解析球面）及配套防漏光前光栅** + 燕尾互锁键 + 4 位桌面并联主控底座；全套 **16 个零件 100% 免支撑打印** | `16/16` STL 水密流形、最小壁厚 `0.90 mm ≥ 0.80 mm`；`manifold3d` 覆盖单模块（171 对）、4 位整机（406 对）、XIAO 整机（190 对）、单片透明树脂整机（171 对 + `0/144` 光线遮挡）**0 处干涉碰撞**；跨子系统 E2E **27/27 PASS** |

---

## 视觉预览

### 1. Blender 5.3 Cycles 3D 产品渲染与真实物理折射光路仿真
所有以下 4 张渲染均由无头 Blender Cycles 脚本 [mechanical/blender_sim.py](mechanical/blender_sim.py) 直接读取仓库真实 3D 打印 STL 与解析球面光学模型生成（光路成像采用 CPU + OpenPGL Path Guiding 512 spp 真实双镜片折射光线追迹，未做贴图合成）：

- **4 层三明治暗盒全零件爆炸图（Variant 3 Seeed XIAO 右出线背盖 + 8001 单片透明微透镜板）**：
  ![Blender Cycles 4 层三明治全零件爆炸图](mechanical/renders/blender_exploded_view.png)
- **装配纵剖面透视图（清晰展示 LED → 菲林 → 单片 3×4 微透镜板 → Ø20 主物镜 → 磨砂屏光路与铜螺母）**：
  ![Blender Cycles 纵剖面结构与光路透视图](mechanical/renders/blender_cutaway_section.png)
- **Cycles 真实双折射透镜物理光学投影仿真（中心通道 `'4'` / 极限边角 `'0'` / 经典钨丝交叉过渡 `'4'+'0'`）**：
  ![Blender Cycles 真实双镜片物理折射光学投影仿真](mechanical/renders/blender_optical_projection_sim.png)
- **Variant 3 Seeed XIAO 整机桌面实物渲染（右侧 `+X` Type-C 水平出线平放桌面 + 2700K 暖钨丝背投效果）**：
  ![Blender Cycles 整机桌面渲染图](mechanical/renders/blender_assembled_hero.png)

### 2. 方案 A2 3D 斯涅尔光追磨砂屏成像模拟（全 12 通道，2700K 暖钨丝）
![方案 A2 全 12 通道磨砂屏仿真成像](optics/approach_a/fig_a_screen_simulation.png)

### 3. 光学 + 机械一体化纵横剖面图
![方案 A2 垂直与水平工程剖面图](mechanical/renders/cross_section_approach_a.png)

### 4. 嘉立创EDA(专业版) 原生 4 板工程（`IEE-1819B-Replica`，全 0 DRC / 0 飞线）
- **Board 1 `Backplane_Cascade`（25×38 mm，款式 1 级联背板）**：
  ![Backplane_Cascade PCB](hardware/lceda_pro/backplane_cascade/Backplane_Cascade_PCB.png)
- **Board 2 `Master_ESP32C3_TypeC`（72×32 mm，款式 1 ESP32-C3 + USB Type-C 主控底板，`|ΔL|=0.016 mm`）**：
  ![Master_ESP32C3_TypeC PCB](hardware/lceda_pro/master_esp32c3_typec/Master_ESP32C3_TypeC_PCB.png)
- **Board 3 `AIO_ESP32C3_TypeC`（25×38 mm，款式 2 一体化 ESP32-C3 + USB Type-C 单模块，`|ΔL|=0.004 mm`）**：
  ![AIO_ESP32C3_TypeC PCB](hardware/lceda_pro/aio_esp32c3_typec/AIO_ESP32C3_TypeC_PCB.png)
- **Board 4 `AIO_XIAO_TypeC`（25×38 mm，款式 3 手焊友好型 Seeed XIAO 邮票孔横向贴焊 + 右侧 USB Type-C 出线，仅 19 颗器件）**：
  ![AIO_XIAO_TypeC PCB](hardware/lceda_pro/aio_xiao_typec/AIO_XIAO_TypeC_PCB.png)

### 5. OpenPE / ngspice-47 钨丝余晖瞬态仿真与参考布局
- **款式 1（多位级联版：驱动背板 + 独立 ESP32 主控底板）**：
![款式 1 PCB 正反面与主控底板布局](hardware/fig_pcb_layout.png)
- **款式 2（低成本单模块独立版：25×38 mm 一体内置 ESP32-C3 + USB-C）**：
![款式 2 内置 ESP32-C3 一体化单模块背板布局](hardware/fig_pcb_aio_esp32.png)
![OpenPE ngspice-47 钨丝灯 150ms/100ms 交叉过渡仿真](hardware/fig_ngspice_pwm_thermal.png)

### 6. 四位并联桌面时钟整机与 ESP32 主控底座
![4 位并联桌面时钟与主控底座](mechanical/renders/ganged_4digit_clock.png)

---

## 仓库目录结构

```text
.
├── docs/                              # 原版 IEE 1819-B 与 OpenPE 调研、共享基准规格及官方手册 PCB 设计规范
│   ├── research.md
│   ├── master_spec.json
│   └── pcb_design_guidelines.md       # ESP32-C3 / TM5020A / USB-C / AP2112K / SN74AHCT125 权威数据手册设计规范
├── hardware/                          # 嘉立创EDA(专业版) 完整生产包 + OpenPE KiCad 10 电路与 ngspice-47 仿真
│   ├── lceda_bom_verified.json        # 全立创商城实测核验器件库（LCSC 编号 + 原厂型号 + 封装）
│   ├── lceda_pro/                     # 【推荐打样】嘉立创EDA(专业版) 原生 4 板工程导出包（Gerber/BOM/CPL/Netlist/PNG/脚本）
│   │   ├── project_meta.json          # 工程与 4 板 UUID 元数据（IEE-1819B-Replica）
│   │   ├── backplane_cascade/         # Board 1: 25×38mm 可级联驱动背板（Gerber ZIP + BOM + CPL + Netlist + SCH/PCB PNG）
│   │   ├── master_esp32c3_typec/      # Board 2: 72×32mm ESP32-C3 + USB-C 主控底板（含 90Ω 等长差分对）
│   │   ├── aio_esp32c3_typec/         # Board 3: 25×38mm 内置 ESP32-C3 + USB-C 一体化单模块背板
│   │   ├── aio_xiao_typec/            # Board 4: 25×38mm Seeed XIAO 邮票孔横向贴焊 + 右侧 USB-C 手焊极简版
│   │   └── scripts/                   # LCEDA Pro CLI 可复现全自动构建脚本
│   ├── generate_openpe_circuits.py    # OpenPE 款式 1（多位级联版）生成与仿真脚本
│   ├── generate_openpe_aio_esp32.py   # OpenPE 款式 2（单模块内置 ESP32 独立版）生成与仿真脚本
│   ├── circuit_design_report.md
│   ├── pcb_mechanical_interface.json
│   ├── pcb_aio_mechanical_interface.json
│   ├── pcb_xiao_mechanical_interface.json # 款式 3 XIAO 机械/USB-C 右出线开孔/RF 天线净空接口规格
│   ├── openpe_backplane/              # KiCad 10 参考工程：25×38mm 可级联驱动背板
│   ├── openpe_master/                 # KiCad 10 参考工程：72×32mm ESP32-C3 主控底板
│   ├── openpe_aio_esp32/              # KiCad 10 参考工程：25×38mm 一体化单模块背板
│   └── sim/                           # ngspice-47 仿真网表与实测数据
├── optics/                            # 双光学方案 3D 斯涅尔光追建模与对比
│   ├── optical_comparison_report.md   # 方案 A2 vs 方案 B2 综合对比报告
│   ├── approach_a/                    # 【锁定主方案 A2】仿真脚本、接口 JSON、菲林出片 SVG/PNG 与仿真图
│   └── approach_b/                    # 【对照方案 B2】单主透镜+光楔+3D 逆预畸变验证与菲林
├── mechanical/                        # 参数化 CadQuery 3D 结构 CAD、免支撑 STL/STEP 与碰撞验证
│   ├── build_housing.py               # 参数化生成全部 16 个 3D 打印零件（含 3 款 Layer 1 背盖与单片透明 SLA 微透镜板）
│   ├── verify_assembly.py             # manifold3d 碰撞检测 + 壁厚/悬垂 + 3D 光路净空 + USB-C 护套/单片透明板验证
│   ├── render_views.py                # 无头 Z-buffer 3D 渲染与 2D 工程剖面生成器
│   ├── blender_sim.py                 # 无头 Blender Cycles 3D 产品渲染与双折射透镜物理光学投影仿真脚本
│   ├── compose_blender_renders.py     # Blender 爆炸图标注与三联真实物理光路投影对比图合成脚本
│   ├── stl/                           # 可直接切片打印的 16 个 watertight STL
│   ├── step/                          # 工业级 B-Rep STEP 源文件（含 12 解析球面单片微透镜板 STEP）
│   └── renders/                       # Cycles 3D 渲染/光路仿真、装配图、爆炸图、剖面图、4 位时钟图
└── verification/                      # 跨子系统端到端自动核验（27/27 PASS）& 嘉立创EDA 专业版 4 板独立审计
    ├── run_e2e_verification.py
    ├── final_verification_report.md
    ├── verify_lceda_boards.js
    └── lceda_verification_report.md
```

---

## 复刻物料与 3D 打印制造指南

### 1. 电子物料（嘉立创打样 / 立创商城 SMT，推荐直接使用 `hardware/lceda_pro/` 生产包）
所有 4 块 PCB 均已在 **嘉立创EDA(专业版)** 中采用立创商城实测核验器件完成原理图绘制、PCB 布局布线、90Ω USB 差分对等长及 0 DRC 违规验证，直接上传对应目录的 `*_Gerber.zip`、`*_PCB_BOM.csv` 与 `*_CPL.csv` 即可打样贴片（**务必选哑光黑阻焊**）：
- **款式 1（适合做 4 位/6 位桌面时钟）**：
  - 单模块驱动背板（`Backplane_Cascade`）：[Gerber](hardware/lceda_pro/backplane_cascade/Backplane_Cascade_Gerber.zip) / [BOM](hardware/lceda_pro/backplane_cascade/Backplane_Cascade_PCB_BOM.csv) / [CPL](hardware/lceda_pro/backplane_cascade/Backplane_Cascade_CPL.csv)
  - ESP32-C3 + USB Type-C 主控底板（`Master_ESP32C3_TypeC`）：[Gerber](hardware/lceda_pro/master_esp32c3_typec/Master_ESP32C3_TypeC_Gerber.zip) / [BOM](hardware/lceda_pro/master_esp32c3_typec/Master_ESP32C3_TypeC_PCB_BOM.csv) / [CPL](hardware/lceda_pro/master_esp32c3_typec/Master_ESP32C3_TypeC_CPL.csv)
- **款式 2（单模块全贴片一体版，SMT 成本最低）**：
  - 内置 ESP32-C3 + USB Type-C 一体化背板（`AIO_ESP32C3_TypeC`，免主板、免级联排针）：[Gerber](hardware/lceda_pro/aio_esp32c3_typec/AIO_ESP32C3_TypeC_Gerber.zip) / [BOM](hardware/lceda_pro/aio_esp32c3_typec/AIO_ESP32C3_TypeC_PCB_BOM.csv) / [CPL](hardware/lceda_pro/aio_esp32c3_typec/AIO_ESP32C3_TypeC_CPL.csv)
  - 3D 打印时只需把 Layer 1 背盖换成 [mechanical/stl/layer1_pcb_carrier_aio_esp32.stl](mechanical/stl/layer1_pcb_carrier_aio_esp32.stl)（底部带 USB-C 穿线口及 RST/BOOT 针孔），**Layer 2、3、4 全部零件 100% 通用！**
- **款式 3（DIY 手焊极简版，零密脚贴片难点 + 右侧 USB-C 平放桌面）**：
  - Seeed Studio XIAO 邮票孔横向贴焊背板（`AIO_XIAO_TypeC`，全板仅 19 颗器件，跨型号兼容 **XIAO ESP32C3 / ESP32C6 / ESP32S3**）：[Gerber](hardware/lceda_pro/aio_xiao_typec/AIO_XIAO_TypeC_Gerber.zip) / [BOM](hardware/lceda_pro/aio_xiao_typec/AIO_XIAO_TypeC_PCB_BOM.csv) / [CPL](hardware/lceda_pro/aio_xiao_typec/AIO_XIAO_TypeC_CPL.csv)
  - 3D 打印时只需把 Layer 1 背盖换成 [mechanical/stl/layer1_pcb_carrier_xiao.stl](mechanical/stl/layer1_pcb_carrier_xiao.stl)（右侧 `+X` 带阶梯倒角 USB-C 线缆护套开孔，完整避让 `12.0 × 6.5 mm` 线缆插头与燕尾槽，免支撑打印），**Layer 2、3、4 全部零件 100% 通用！**

### 2. 光学物料（单模块，方案 A2，全免胶装配 — 支持「玻璃微透镜」或「超低成本 JLC3DP 8001 透明树脂单片阵列」二选一）
- **微透镜方案 A（传统玻璃版）**：12× `Ø4.0 mm`、`f = 10.0 mm` 平凸（或双凸）N-BK7/K9 球面镜（若为平凸，装配时**平面朝向菲林、凸面朝向主物镜**），配合 `layer3_approach_a_lenslet_plate.stl` 使用。
- **微透镜方案 B（【强烈推荐低成本 DIY】嘉立创 3D 打印 8001 透明树脂单片 3×4 微透镜阵列板）**：
  - 用 **1 片透明光敏树脂整体件**（外廓 **`25.10 × 38.10 × 2.12 mm`**，完全符合嘉立创 SLA 8001 最小打印尺寸 `≥ 2.0 mm` 规范！）直接替代 12 颗高价微型玻璃镜片：`1.75 mm` 防翘曲高刚度平底基板 + 12 颗精确解析球面穹顶（`Ø3.80 mm`、`R2 = -5.0259 mm`、矢高 `0.3730 mm`、`n_d = 1.512`、`V_d = 52`），3D 斯涅尔光追验证中心重合误差 **`0.014 mm`**、多色 RMS **`0.151 mm`**、字高 **`10.69–10.80 mm`**（详见 [fig_monolithic_resin_verification.png](optics/approach_a/fig_monolithic_resin_verification.png)）。
  - **100% 原位直替（Drop-In）**：**无需改动** `mask_artwork_a.svg`、Layer 1（全部 3 款 PCB 背盖）、Layer 2、Layer 3 外筒、Layer 3 微透镜前压盖（`layer3_approach_a_lenslet_cover.stl`）、主物镜或 Layer 4！
  - **嘉立创 3D 打印下单关键避坑**：
    1. **务必上传 `.step` 源文件** [mechanical/step/layer3_approach_a_monolithic_lenslet_array.step](mechanical/step/layer3_approach_a_monolithic_lenslet_array.step)（内含 12 个精确 NURBS 解析球面 `SPHERICAL_SURFACE`，**切勿上传 `.stl` 以防多边形网格棱面**）；
    2. 材料与后处理选择：**`8001 全透明树脂` + `精抛光 + 喷亮光油（高透清漆）`**（穹顶周围无凹槽死角，背面平整，便于工厂两面充分抛光）；
    3. **防光导串光必配黑件**：将原 `layer3_approach_a_lenslet_plate.stl` 替换为**哑光黑打印**的 [mechanical/stl/layer3_approach_a_front_baffle_monolithic.stl](mechanical/stl/layer3_approach_a_front_baffle_monolithic.stl)（后端紧贴透明板平面并带 12 个 `Ø3.40 mm` 圆形出光孔），并照常在正面压紧哑光黑 [mechanical/stl/layer3_approach_a_lenslet_cover.stl](mechanical/stl/layer3_approach_a_lenslet_cover.stl)，即可彻底阻断基板横向导光与邻道重影（**`0.00%`**）！
- **主物镜**：1× `Ø20.0 mm`、`f = 50.0 mm` 平凸（PCX）N-BK7/K9 球面镜（安装时**凸面朝向微透镜、平面朝向磨砂屏**）
- **字模菲林**：交付 [optics/approach_a/mask_artwork_a.svg](optics/approach_a/mask_artwork_a.svg) 至淘宝激光照排/PCB 菲林出片服务（4000 DPI 高反差负片，黑度 OD ≥ 3.8），裁切为 `22.4 × 29.2 mm`
- **背投磨砂屏**：`22.4 × 29.4 × 1.8 mm` 单面磨砂亚克力或喷砂 K9 玻璃（**磨砂面朝内对着透镜**，光面朝外）

### 3. 3D 打印参数与免支撑清单
- **推荐耗材**：哑光黑 PETG 或 ABS（0.4 mm 喷嘴，0.20 mm 层高，3 圈外壁，100% 填充防漏光，**全套 16 件免支撑**；若选用单片透明微透镜板，该件单独发嘉立创 3D 打印 `8001 全透明树脂 + 精抛光喷亮光油`）。
- **单模块打印件**（`mechanical/stl/`，Layer 1 背盖按需 3 选 1，微透镜核心组件玻璃/树脂 2 选 1）：
  1. `layer1_pcb_carrier.stl`（款式 1 级联版）/ `layer1_pcb_carrier_aio_esp32.stl`（款式 2 一体 ESP32 版）/ `layer1_pcb_carrier_xiao.stl`（款式 3 XIAO 右出线版，均背面朝下）
  2. `layer2_approach_a_honeycomb_baffle.stl`（背面朝下）
  3. `layer2_approach_a_film_clamp.stl`（平放）
  4. **微透镜核心（二选一）**：
     - 玻璃版：`layer3_approach_a_lenslet_plate.stl`（集成 3×4 锥形前防重影光栅与 12 沉孔微透镜座，菲林面朝下）
     - **8001 透明树脂单片版**：`layer3_approach_a_front_baffle_monolithic.stl`（哑光黑，0% 悬垂）+ **`mechanical/step/layer3_approach_a_monolithic_lenslet_array.step`**（透明 SLA 精抛喷油）
  5. `layer3_approach_a_lenslet_cover.stl`（**`2.10 mm` 厚防翘曲 12 孔微透镜前压盖**，`25.10 × 38.10 × 2.10 mm`，符合嘉立创 SLA `≥ 2.0 mm` 最小尺寸与防变形标准，带 `Ø3.40→Ø4.20 mm` 出光喇叭口，0% 悬垂免支撑，两方案通用）
  6. `layer3_approach_a_barrel.stl`（后端朝下）
  7. `layer3_approach_a_main_retainer.stl`（平放，开口弹性卡环）
  8. `layer4_approach_a_front_bezel.stl`（正面遮光罩朝下压在纹理 PEI 板上）
  9. `layer4_approach_a_screen_retainer.stl`（平放）
- **标准紧固件（每位）**：4× M2×3.2×4.0 mm 黄铜热熔螺母（压入 Layer 4 四角）+ 4× M2 圆柱头内六角螺丝（从 Layer 1 背面锁紧）。
- **4 位时钟拼装件**：`ganging_dovetail_key_rear.stl` × 6、`ganging_dovetail_key_front.stl` × 6、`master_baseboard_cradle_4digit.stl` × 1。

---

## 本地复现仿真与验证

```bash
# 1. 重新运行方案 A2 与方案 B2 的 3D 光线追迹仿真
python3 optics/approach_a/run_full_simulation.py
python3 optics/approach_b/run_full_simulation.py

# 2. 克隆 OpenPE 并重新生成 KiCad 10 电路 + 运行 ngspice-47 瞬态仿真
git clone --depth 1 https://github.com/Open-Power-Electronics/OpenPE.git tools/OpenPE
python3 hardware/generate_openpe_circuits.py

# 3. 参数化重建全部 STL/STEP 并运行零干涉与光路净空核验
python3 mechanical/build_housing.py
python3 mechanical/verify_assembly.py
python3 mechanical/render_views.py

# 4. 运行 Blender Cycles 3D 渲染与真实物理折射光路投影仿真（需安装 Blender）
/Applications/Blender.app/Contents/MacOS/Blender -b -P mechanical/blender_sim.py -- --render all
python3 mechanical/compose_blender_renders.py

# 5. 运行跨子系统端到端验证矩阵
python3 verification/run_e2e_verification.py
```
