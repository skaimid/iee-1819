# IEE 1819-B 现代复刻：端到端跨子系统验证总报告

本报告由 `verification/run_e2e_verification.py` 与 `mechanical/verify_assembly.py` 自动化实测生成，覆盖 **OpenPE 电路/热电仿真**、**方案 A2 3D 斯涅尔光学追迹**、**3D 打印结构 CAD 零干涉与可打印性** 以及 **跨子系统精确坐标同步** 全部 17 项验收门限。

## 综合验收结果：**17 / 17 全部通过（ALL PASS）**

| 验证域 | 检查项 | 实测指标 | 结论 |
| :--- | :--- | :--- | :---: |
| **OpenPE 电路** | KiCad 10 原生格式 (`version 20260206/20260306`, `generator "openpe"`, 闭合 `Edge.Cuts`, 保存的铜皮填充) | 背板 + 主控双工程完整通过 | **PASS** |
| **OpenPE 电路** | JLCPCB BOM & CPL 完整性（所有器件均带有效 LCSC `Cxxxxx` 编号） | 背板 8 行 BOM / 19 贴片；主控 15 行 BOM / 18 贴片 | **PASS** |
| **OpenPE 电路** | OpenPE 内置 `ngspice-47` 瞬态仿真与 PETG 封闭热预算 | `I_LED = 35.29 mA`、`V_ripple = 12.47 mV`、标称 `27.94 °C`、双通道满载故障 `42.23 °C < 65 °C` | **PASS** |
| **OpenPE 电路** | ESP32 3.3V → TM5020A 5V 电平转换核验 | 主控板已集成 `SN74AHCT125PWR` (`C51423`) | **PASS** |
| **方案 A2 光学** | 3D 斯涅尔引擎自检（矢量折射定律 + 厚透镜 BFL + 球差） | Snell 误差 `4.44e-16`、BFL 误差 `5.28e-6 mm` | **PASS** |
| **方案 A2 光学** | 全 12 通道套准精度、字高一致性与锐度 | 最大中心偏差 **`0.00098 mm`**、字高 `13.49–13.50 mm`、中心多色 RMS `≤ 0.200 mm` | **PASS** |
| **方案 A2 光学** | 非序列串光/重影抑制与微透镜间壁厚 | 加入 3×4 锥形前防重影光栅后重影从 `60.42%` → **`0.00%`**，微透镜间壁厚 `1.36 mm` | **PASS** |
| **跨子系统同步** | PCB 12 颗 LED 坐标 ↔ 方案 A2 光学 12 通道 XY 对齐 | 最大误差 **`0.000000 mm`** | **PASS** |
| **跨子系统同步** | 方案 A2 Z 轴处方 ↔ 3D 结构 CAD 菲林面 & 磨砂屏内表面 | `ΔZ_film = 0.0000 mm`、`ΔZ_screen = 0.0000 mm` | **PASS** |
| **3D 打印结构** | 11 个可打印零件 STL 网格水密性、流形边、床面适配 | **11 / 11 全部 watertight & manifold**，无非流形边，全部适配 220×220 FDM 平台 | **PASS** |
| **3D 打印结构** | 最小壁厚（0.4 mm 喷嘴 ≥ 0.80 mm）与 FDM 装配间隙 | 最小壁厚 **`0.90 mm`**，配合间隙 `0.20–0.35 mm` | **PASS** |
| **3D 物理装配** | 单模块全组件精确 3D 布尔碰撞检测（`manifold3d`） | 18 个实体、153 对配对 → **0 处干涉碰撞（`0.000 mm³`）** | **PASS** |
| **3D 物理装配** | 4 位并联时钟 + 燕尾锁键 + ESP32 主控底座碰撞检测 | 29 个实体、406 对配对 → **0 处干涉碰撞（`0.000 mm³`）** | **PASS** |
| **3D 光路净空** | 实际 STL 实体网格 3D 光线投射验证 | 有效光锥 **0 / 144 遮挡**，相邻通道串光（含后蜂窝 + 前锥形防重影光栅）**100.0% 拦截** | **PASS** |

原始机器核验报告：[e2e_verification_results.json](e2e_verification_results.json)、[../mechanical/verification_report.json](../mechanical/verification_report.json)。
