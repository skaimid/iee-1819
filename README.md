# IEE 1819-B 现代复刻工程（IEE 10000 系列单平面背投显示管）

基于经典 **IEE 10000 / 1819-B** 单平面背投数字投影管原理的现代化可级联复刻项目。包含 **OpenPE（KiCad 10 + ngspice-47）电路设计与仿真**、**双光学方案 3D 斯涅尔光线追迹验证与激光照排菲林**、**4 层三明治免支撑 3D 打印结构 CAD（STL / STEP）** 以及 **全链路自动化零干涉/光路净空/热电核验（17/17 PASS）**。

![4 层三明治模块化暗盒爆炸图](mechanical/renders/exploded_4layer_sandwich.png)

---

## 核心架构与验证亮点

| 子系统 | 锁定方案与关键指标 | 验证结果 |
| :--- | :--- | :---: |
| **光学系统（锁定方案 A2）** | `12×` Ø4.0 mm `f = 10.0 mm` 平凸 N-BK7 内缩共面微透镜（`α = 0.7918`，节距 `5.15 mm`）+ `1×` Ø20.0 mm `f = 50.0 mm` 平凸 N-BK7 公共主物镜；全现货标准球面镜 | 12 通道中心重合误差 **`≤ 0.004 mm`**，投影字高统一 **`10.5 mm`**，多色 RMS **`0.09–0.16 mm`**，集成前防重影光栅后邻道重影 **`0.00%`** |
| **硬件电路（OpenPE）** | 25×38 mm 哑光黑 12 通道驱动背板（`12×` Bridgelux 2835 2700K CRI≥95 LED + `TM5020A` 恒流 SPI 驱动 + 左右 SMD 2.54mm 级联排针）+ 72×32 mm `ESP32-C3` Wi-Fi NTP 主控底板（含 `SN74AHCT125` 3.3V→5V 电平转换） | `ngspice-47` 实测 `I_LED = 35.29 mA`、纹波 `12.47 mV`；150ms 衰减 / 100ms 渐亮钨丝余晖平滑；黑 PETG 封闭盒最恶劣双通道常亮温升 `42.2 °C < 65 °C` |
| **3D 打印结构（CadQuery）** | 4 层三明治模块化暗盒（单模块外廓 `29.5 × 42.5 × 64.2 mm`，含 0.9mm 12 孔微透镜前压盖实现 **13 颗镜片全免胶机械夹紧**）+ 燕尾互锁键 + 4 位桌面并联主控底座；全套 12 个零件 **100% 免支撑 FDM 打印** | `12/12` STL 水密流形、最小壁厚 `0.90 mm ≥ 0.80 mm`；`manifold3d` 单模块 171 对 + 4 位整机 406 对 **0 处干涉碰撞**；有效光锥 0 遮挡、串光 100% 拦截 |

---

## 视觉预览

### 1. 方案 A2 3D 斯涅尔光追磨砂屏成像模拟（2700K 暖钨丝）
![方案 A2 全 12 通道磨砂屏仿真成像](optics/approach_a/fig_a_screen_simulation.png)

### 2. 光学 + 机械一体化纵横剖面图
![方案 A2 垂直与水平工程剖面图](mechanical/renders/cross_section_approach_a.png)

### 3. OpenPE 双板 PCB 布局与 ngspice-47 钨丝余晖瞬态仿真
![PCB 正反面与主控底板布局](hardware/fig_pcb_layout.png)
![OpenPE ngspice-47 钨丝灯 150ms/100ms 交叉过渡仿真](hardware/fig_ngspice_pwm_thermal.png)

### 4. 四位并联桌面时钟整机与 ESP32 主控底座
![4 位并联桌面时钟与主控底座](mechanical/renders/ganged_4digit_clock.png)

---

## 仓库目录结构

```text
.
├── docs/                              # 原版 IEE 1819-B 与 OpenPE 调研及共享基准规格
│   ├── research.md
│   └── master_spec.json
├── hardware/                          # OpenPE 原生 KiCad 10 电路、BOM/CPL 与 ngspice-47 仿真
│   ├── generate_openpe_circuits.py
│   ├── circuit_design_report.md
│   ├── pcb_mechanical_interface.json
│   ├── openpe_backplane/              # 25×38mm 单模块驱动背板 (.kicad_pro/.kicad_sch/.kicad_pcb + JLCPCB BOM/CPL)
│   ├── openpe_master/                 # 72×32mm ESP32-C3 Wi-Fi NTP 主控底板
│   └── sim/                           # ngspice-47 仿真网表与实测数据
├── optics/                            # 双光学方案 3D 斯涅尔光追建模与对比
│   ├── optical_comparison_report.md   # 方案 A2 vs 方案 B2 综合对比报告
│   ├── approach_a/                    # 【锁定主方案 A2】仿真脚本、接口 JSON、菲林出片 SVG/PNG 与仿真图
│   └── approach_b/                    # 【对照方案 B2】单主透镜+光楔+3D 逆预畸变验证与菲林
├── mechanical/                        # 参数化 CadQuery 3D 结构 CAD、免支撑 STL/STEP 与碰撞验证
│   ├── build_housing.py               # 参数化生成全部 11 个 3D 打印零件
│   ├── verify_assembly.py             # manifold3d 碰撞检测 + 壁厚/悬垂 + 3D 光路净空验证
│   ├── render_views.py                # 无头 Z-buffer 3D 渲染与 2D 工程剖面生成器
│   ├── stl/                           # 可直接切片打印的 11 个 watertight STL
│   ├── step/                          # 工业级 B-Rep STEP 源文件
│   └── renders/                       # 装配图、爆炸图、剖面图、4 位时钟图
└── verification/                      # 跨子系统端到端自动核验
    ├── run_e2e_verification.py
    └── final_verification_report.md
```

---

## 复刻物料与 3D 打印制造指南

### 1. 电子物料（立创商城 / JLCPCB SMT）
- **单模块驱动背板**（约 `$0.85` / 位）：详见 [hardware/openpe_backplane/BOM_JLCPCB.csv](hardware/openpe_backplane/BOM_JLCPCB.csv)，打样时务必选择 **哑光黑阻焊**。
- **ESP32-C3 主控底板**（约 `$2.55`）：详见 [hardware/openpe_master/BOM_JLCPCB.csv](hardware/openpe_master/BOM_JLCPCB.csv)。

### 2. 光学物料（单模块，方案 A2，全免胶装配）
- **微透镜**：12× `Ø4.0 mm`、`f = 10.0 mm` 平凸（或双凸）N-BK7/K9 球面镜（若为平凸，装配时**平面朝向菲林、凸面朝向主物镜**）
- **主物镜**：1× `Ø20.0 mm`、`f = 50.0 mm` 平凸（PCX）N-BK7/K9 球面镜（安装时**凸面朝向微透镜、平面朝向磨砂屏**）
- **字模菲林**：交付 [optics/approach_a/mask_artwork_a.svg](optics/approach_a/mask_artwork_a.svg) 至淘宝激光照排/PCB 菲林出片服务（4000 DPI 高反差负片，黑度 OD ≥ 3.8），裁切为 `22.4 × 29.2 mm`
- **背投磨砂屏**：`22.4 × 29.4 × 1.8 mm` 单面磨砂亚克力或喷砂 K9 玻璃（**磨砂面朝内对着透镜**，光面朝外）

### 3. 3D 打印参数与免支撑清单
- **推荐耗材**：哑光黑 PETG 或 ABS（0.4 mm 喷嘴，0.20 mm 层高，3 圈外壁，100% 填充防漏光，**全套 12 件免支撑**）。
- **单模块打印件**（`mechanical/stl/`，共 9 件）：
  1. `layer1_pcb_carrier.stl`（背面朝下）
  2. `layer2_approach_a_honeycomb_baffle.stl`（背面朝下）
  3. `layer2_approach_a_film_clamp.stl`（平放）
  4. `layer3_approach_a_lenslet_plate.stl`（集成 3×4 锥形前防重影光栅与 12 沉孔微透镜座，菲林面朝下）
  5. `layer3_approach_a_lenslet_cover.stl`（**0.9 mm 厚 12 孔微透镜前压盖**，平放打印 0% 悬垂，免胶三明治夹紧全部 12 颗微透镜）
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

# 4. 运行跨子系统端到端验证矩阵
python3 verification/run_e2e_verification.py
```
