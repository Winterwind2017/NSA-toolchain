# nxkit 现状（自动生成）

引擎：NX 2512 @ `D:\Program Files\Siemens\DesigncenterNX2512`；内核：nxkit 0.2.0；技能：ww-nx-automation。

## 数字

- 真机通过能力：**171** 条（一次会话 / 无头常驻 Daemon 均可运行，Phase 1–4 全绿）
- 其中带 L4（存盘→重开→复测）：**60** 条
- 架构扩展：无头常驻 Daemon（50–300ms 延迟）+ 确定性稳定拓扑 ID + Feature Graph 原子编译器 + `.NET` `NXOpen.UF` 桥接（含 `UFClone` 装配克隆）+ 原生 NX CLI 快速通道
- 残余未打通（有证据）：**2** 项（明细见 `UNSUPPORTED.md`）

## 按族

| family | 能力数 | L4 |
|---|---:|---:|
| feature | 34 | 29 |
| drawing | 20 | 0 |
| sketch | 19 | 2 |
| solid | 12 | 9 |
| curve | 11 | 0 |
| export | 11 | 0 |
| assembly | 10 | 1 |
| attr | 10 | 2 |
| boolean | 7 | 7 |
| inspect | 7 | 0 |
| measure | 6 | 2 |
| surface | 6 | 1 |
| part | 4 | 1 |
| sheet_metal | 4 | 3 |
| cam | 3 | 0 |
| file | 2 | 1 |
| cae | 1 | 0 |
| pmi | 1 | 0 |
| sim | 1 | 1 |
| structure | 1 | 1 |
| validate | 1 | 0 |

## 残余未打通（按证据）

| 能力 | 卡在哪里 |
|---|---|
| `sketch.slope` / `sketch.constant_angle` / `sketch.constant_length` | 传统草图约束 API 在 journal 下报 `Unable to create sketch geometric constraint`（可用 `sketch.equal_length` / `sketch.dimension` / 新求解器 `SketchMake*Builder` 替代） |
| `DxfdwgCreator.Commit()`（旧路径） | journal 下静默空操作；已由 `dxfdwg.exe` CLI 完全替代（`export.dxf`/`export.dwg` 均已通过） |

## 相关文档

- `CAPABILITY_MATRIX.md`：全量能力矩阵
- `PITFALLS.md`：踩坑记录
- `UNSUPPORTED.md`：残余边界与已翻案记录
- `FINAL_REPORT.md`：收口报告
