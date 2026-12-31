# nxkit

> **NSA = Non-standard automation（非标自动化）** —— 仓库名与 `nsa_*` 工具前缀都取自这个缩写。
> 本仓是这套工具链的一员：目标是**让做非标自动化设备设计的工程师，能更方便地驱动手边这些软件**，
> 把重复的建模、出图、编号、编程动作交给 agent，精力留在方案、机构与判断上。

UG NX 2512 自动化内核：**Python journal + 几何判据**。
宿主侧只负责拼任务、起 NX、跑判据；所有碰 NX 的代码都在 `nxkit.runtime`，
由 `run_journal.exe` 在 NX 进程内执行。

> 与 [acadkit](https://github.com/Winterwind2017/autocad-agent-kit) 同构：
> 能力表 + 四级判据 + 真机证据，不写"没验证过"的能力。

## 为什么是 Python journal

- NX 2512 自带 CPython 3.12 与 `NXOpen_*.pyd`（113 个扩展模块，117 MB），
  **不需要编译**，`run_journal -py` 直接跑；
- 一次 NX 会话约 **13 s**，10 条能力只占 **0.6 s** 计算，适合"一次会话跑一批"；
- 需要 .NET/C++ 才有的能力时，再走 `cs`/`cpp` journal（同一协议）。

## 安装

```bash
pip install -e .
nxkit status          # 找 run_journal、看能力数（不启动 NX）
nxkit selftest        # 离线自检：动作/判据/负例
```

要求：本机装 NX（默认路径 `D:\Program Files\Siemens\DesigncenterNX2512`，
可用 `NXKIT_RUN_JOURNAL` 覆盖）、许可证可检出。

## 用法

```bash
nxkit list                          # 能力清单
nxkit cap block.create              # 跑一条：建 -> 读回 -> 存盘重开 -> 判据
nxkit run --only assembly           # 跑一族
nxkit run                           # 全部，一次 NX 会话
```

`nxkit run` 输出：

```
171/171 通过  (会话 47.9s, 退出码 1)
  PASS block.create           0.19s
  PASS boolean.subtract       0.05s
  ...
```

## 许可证档位

NX 的每个特征调用都会 `JAM_reserve_uf_license("<feature>")`（反编译
`UF_MODL_create_block1` 证实），所以"能不能做"首先是"有没有这个 feature"。

```bash
nxkit licenses          # 读 SPLM .dat，看本机有哪些 feature、能力族缺不缺
```

本机 `.dat`（`C:\ProgramData\Siemens\siemens_SSQ.dat`）实测 **4,420 个 feature**，
覆盖本仓库用到的全部四类：

| 能力族 | 需要的 feature | 本机 |
|---|---|---|
| 建模 / 布尔 / 曲线 / 特征 / 草图 / 曲面 | `solid_modeling` | 有 |
| 制图（图纸页、视图） | `drafting` | 有 |
| 装配 | `assemblies` | 有 |
| 部件 / 属性 / 测量 / 检查 / 导出 / 文件 | `gateway` | 有 |

`selftest` 会自动做这项预检（读不到 `.dat` 时跳过，不误报）。

## 从零验证（本机实测通过）

```bash
git clone <repo> nxkit && cd nxkit
set PYTHONPATH=%CD%\src

python -m pytest -q tests        # 9 passed（离线：登记/判据负例/许可证解析/文档数字一致）
python -m nxkit selftest         # 102 条能力，动作与判据齐全，负例都能被拒绝
python -m nxkit licenses         # 本机 4,420 feature，四档齐全
python tools\check_consistency.py  # 五处数字一致（README/矩阵/STATUS/registry/快照）
python tools\nxapi.py CreateDirection --python  # NXOpen API 签名查询（见下）
python -m nxkit run              # 146/146，约 47 s（一次 NX 会话；DXF/DWG 翻译器占 34 s）
python -m nxkit run --only solid,part   # 快速冒烟，约 15 s
```

### `tools/nxapi.py` —— 查本机 NX 的 NXOpen API 签名

不用装任何东西、不联网、不下模型：直接读 NX 自带的
`<NX>\NXBIN\managed\NXOpen*.xml`（本机 NX2512 是 58 MB + 60 MB）。

**为什么需要**：NX 的 Python 绑定 docstring 只给参数名、不给类型，而且常常与真实签名
不符。实测踩过：docstring 写 `CreateDirection(origin, vector, update)`，实际要
`(face, NXOpen.Sense.Forward, NXOpen.SmartObject.UpdateOption.WithinModeling)`
—— `sense` 是枚举不是 bool，第三参是 `SmartObject.UpdateOption` 不是
`Direction.UpdateOption`。盲试 12 种组合全错，查 XML 一次命中。

```bash
python tools/nxapi.py CreateDirection              # 所有重载 + 说明 + 许可证要求
python tools/nxapi.py NXOpen.CAM.HoleBossGeom      # 整个类型
python tools/nxapi.py --grep "hole axis"           # 全文搜摘要/参数说明
python tools/nxapi.py CreateDirection --brief      # 只看签名
python tools/nxapi.py CreateDirection --python     # 并排：绑定真实重载 + 对应 .NET 类型
```

`--python` 把两个来源对上（参数名来自实际安装的绑定，类型来自 XML），直接给出
Python 侧可调用的签名。**限制**：NXOpen 只能在 NX 进程内导入，所以这一档要在 NX 里跑
（`ug_run_python` / journal），NX 外跑只给 .NET 侧并提示怎么进 NX。

找不到 XML 时设 `NX_MANAGED_DIR` 指向 `<NX>\NXBIN\managed`（Linux/macOS 同样适用）。

2026-10-21 用**全新 clone** 复跑过：9 passed / selftest 102 / licenses 全绿 /
真机 146 条全过；技能仓库 clone 后 `check_skill.py --check` 与 4 个测试同样通过。

## 现状与差距

- `docs/CAPABILITY_MATRIX.md`：族 × 层级 × 许可 × 是否 L4 的完整矩阵（脚本生成）
- `docs/STATUS.md、docs/VERIFY.md、docs/FINAL_REPORT.md`：条数、许可档位、未打通清单与"为什么没到 200+"的说明
- `docs/UNSUPPORTED.md`：每一项未打通能力的**错误原文**

## 判据怎么算

| 级别 | 内容 | 例子 |
|---|---|---|
| L1 | 计数 | 实体数 1、面 6、边 12 |
| L2 | 属性读回 | 特征名 `Block(0)`、字符串属性 |
| L3 | 几何自洽 | 体积 100000（100×50×20）、圆柱 37699.11 |
| L4 | 存盘重开 | 重开后体积/属性仍一致 |

判据只比 **NX 里读回来的读数**（`MeasureManager` / `GetBodies` / 属性），
不看返回值、不看异常。

## 能力（171 条，全部真机通过）

| 族 | 能力 |
|---|---|
| part | `part.new` `part.inch` |
| sketch | `sketch.rect` `sketch.extrude` `sketch.circle_extrude` `sketch.constraint` `sketch.horizontal` `sketch.vertical` `sketch.equal_length` `sketch.perpendicular` `sketch.dimension` `sketch.linear_dim` `sketch.fixed` `sketch.collinear` `sketch.concentric` `sketch.midpoint` `sketch.parallel` `sketch.equal_radius` `sketch.tangent` |
| solid | `block.create` `block.two_bodies` `cylinder.create` `cone` `sphere` `cone_frustum` `scale` |
| boolean | `subtract` `union` `intersect` `two_tools` `intersect_two` |
| curve | `curve.line` `curve.arc` `curve.ellipse` `curve.helix` `spring` `curve.hyperbola` `curve.parabola` |
| surface | `surface.bounded_plane` |
| feature | `extrude.rect` `extrude.ring` |
| assembly | `asm.add_component` `asm.two_components` `asm.three_components` `asm.four_components` `asm.nested` `asm.five_components` `asm.component_names` `asm.constraint_refs` |
| drawing | `drawing.sheet` `drawing.sheet_a4` `drawing.view_scale` `drawing.second_sheet` `drawing.base_view` `drawing.view_isometric` |
| attr | `attr.string` `attr.int` `attr.double` `attr.logical` `attr.on_body` `attr.on_feature` `attr.on_face` `attr.delete` `attr.update` `attr.count` |
| measure | `measure.mass` `measure.face_area` `measure.face_single` |
| inspect | `body.topo` `body_type` |
| export | `export.step` `export.step_ap203` `export.iges` `export.acis` `export.stl` |
| file | `file.roundtrip` `file.save_copy` |

## 结构

```
src/nxkit/
├─ caps.py            能力表（id/参数/期望读数/层级）
├─ judges.py          判据（只比读数，含 L4 重开）
├─ session.py         起 run_journal、超时杀进程、收 result.json
├─ live.py            一次会话跑一批
├─ protocol.py        job/result JSON 契约
├─ cli.py             status/list/registry/cap/run/selftest
└─ runtime/           在 NX 进程内
   ├─ runner.py       读 job → 逐条执行 → 立刻落盘
   └─ actions.py      22 条能力的实现（唯一碰 NXOpen 的地方）
```

## 已知边界

- `run_journal` 成功时也返回退出码 1（NX 自己的状态），**以 result.json 为准**；
- Python 绑定是 NXOpen 的**子集**（如 `ufs.Modl` 只有 213 个方法），
  缺的能力走 `cs`/`cpp` journal；
- 每个 UF 调用内部 `JAM_reserve_uf_license("<feature>")`，能力可用性取决于许可证；
- 详细坑见 [`docs/PITFALLS.md`](docs/PITFALLS.md)。

## 许可

MIT，见 [`LICENSE`](LICENSE)。
