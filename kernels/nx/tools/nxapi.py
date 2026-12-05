"""查本机 NX 安装里的 NXOpen .NET API 文档（XML），免安装、秒回。

## 背景

NX 的 **Python 绑定 docstring 常常与真实签名不符**，靠猜会浪费很多轮。实测例子
（2026-12-05，卡了一整轮）：

    docstring 写   CreateDirection(origin, vector, update)
    实际要         CreateDirection(face, NXOpen.Sense.Forward,
                                   NXOpen.SmartObject.UpdateOption.WithinModeling)

`sense` 不是 bool 而是 `NXOpen.Sense` 枚举，第三参不是 `Direction.UpdateOption`
而是 `SmartObject.UpdateOption` —— 盲试 12 种组合全错，查 XML 一次命中。

## 数据源

NX 自带，不需要联网、不下模型、不装任何包：

    <NX>\\NXBIN\\managed\\NXOpen*.xml
        NXOpen.xml        ~58 MB  主 API
        NXOpen.UF.xml     ~60 MB  UF 层
        NXOpen.Guide.xml / NXOpen.Utilities.xml / NXOpenUI.xml

注意是 **NXBIN\\managed**，不是 UGII\\managed（nxopen-mcp 那个第三方包找的是后者，
本机装的是前者，所以它会报 "no NXOpen*.xml found"）。

## 用法

    python tools/nxapi.py CreateDirection              # 所有重载 + 说明 + 许可证
    python tools/nxapi.py NXOpen.CAM.HoleBossGeom      # 整个类型
    python tools/nxapi.py --grep "hole axis"           # 在摘要/参数说明里全文搜
    python tools/nxapi.py CreateDirection --brief      # 只看签名
    python tools/nxapi.py CreateDirection --limit 100  # 默认截断在 40 条

## --python 模式（值得用）

两个来源各有一半信息，**合起来才是 Python 侧能直接用的签名**：

| 来源 | 给什么 | CreateDirection 一例 |
|---|---|---|
| Python 绑定 `__doc__` | 真实重载数 + **参数名** | `CreateDirection(face, sense, updateOption)` |
| `NXOpen.xml` | **参数类型** + 摘要 + 许可证 | `(NXOpen.IParameterizedSurface, NXOpen.Sense, NXOpen.SmartObject.UpdateOption)` |

实测两边的参数名**逐字一致**（`origin, vector, update` / `line, sense, updateOption` / …），
所以按参数名序列匹配是可靠的。合并后直接得到可调用签名：

    CreateDirection(face, NXOpen.Sense.Forward, NXOpen.SmartObject.UpdateOption.WithinModeling)

绑定 `__doc__` 来自**实际安装的那份 NX**，比在线文档更准（在线只有 1872 / 1926，本机是 2512）。

**限制**：NXOpen 只能在 NX 进程内导入，NX 外跑 `--python` 只会给 .NET 侧并提示怎么在 NX 里跑。

    # NX 外
    python tools/nxapi.py CreateDirection --python
    # NX 内（ug_run_python / journal）
    exec(open(r'...\\tools\\nxapi.py').read()); import sys
    sys.argv = ['nxapi', '--python', 'CreateDirection']; main()

## 局限

这是 **API 参考**，不含识别/求解逻辑。例：AutomaticHoleMachining 为什么认不出
阶梯孔（沉头孔），文档里没有 —— 全文搜 "counterbore" 只有工程图注释相关条目。

不要整站抓取 Siemens 在线 Python Reference Guide：那是版权出版物。本项目的约定
（见 CLAUDE.md 对《机械设计手册》的写法）是「只做本机检索与短引用，不整卷复制」。
需要的信息本机两个来源已经够了，见上面 --python 模式。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

# NX 内跑（journal / ug_run_python）时 stdout 可能被换成 StringIO，没有 reconfigure
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
except Exception:
    pass

# 候选安装位置：环境变量优先，其次常见盘位/版本
# 注意：不要写死某台机器的版本号当唯一入口 —— 别人装的可能是 NX12 / NX1953 / NX2412，
# 也可能在 Linux 上（NX 在 RHEL/SUSE 上很常见）。所以真正的兜底是下面的 glob 扫描。
_CANDIDATES = [
    os.environ.get("NX_MANAGED_DIR", ""),
    r"D:\Program Files\Siemens\DesigncenterNX2512\NXBIN\managed",
    r"D:\Program Files\Siemens\NX12.0\NXBIN\managed",
    r"C:\Program Files\Siemens\DesigncenterNX2512\NXBIN\managed",
    "/opt/Siemens/DesigncenterNX2512/NXBIN/managed",
    "/opt/Siemens/NX12.0/NXBIN/managed",
    "/usr/local/Siemens/DesigncenterNX2512/NXBIN/managed",
]

# glob 兜底：扫所有版本目录
_SCAN_ROOTS = (
    r"D:\Program Files\Siemens",
    r"C:\Program Files\Siemens",
    "/opt/Siemens",
    "/usr/local/Siemens",
)


def find_managed() -> Path | None:
    for c in _CANDIDATES:
        if not c:
            continue
        p = Path(c)
        if p.is_dir() and any(p.glob("NXOpen*.xml")):
            return p
    for root in _SCAN_ROOTS:
        rp = Path(root)
        if not rp.is_dir():
            continue
        for hit in rp.glob("*/NXBIN/managed"):
            if any(hit.glob("NXOpen*.xml")):
                return hit
    return None


_MEM = re.compile(r'<member name="(?P<kind>[MPTF]):(?P<name>[^"]+)">(?P<body>.*?)</member>',
                  re.S)
_TAG = re.compile(r"<[^>]+>")


def clean(s: str) -> str:
    return " ".join(_TAG.sub(" ", s).split())


def iter_members(text: str):
    for m in _MEM.finditer(text):
        yield m.group("kind"), m.group("name"), m.group("body")


def show(kind: str, name: str, body: str, brief: bool = False) -> None:
    print("  %s %s" % (kind, name))
    if brief:
        return
    s = re.search(r"<summary>(.*?)</summary>", body, re.S)
    if s:
        print("      " + clean(s.group(1))[:400])
    for pm in re.finditer(r'<param name="(\w+)">(.*?)</param>', body, re.S):
        d = clean(pm.group(2))
        if d:
            print("        %-18s %s" % (pm.group(1) + ":", d[:200]))
    r = re.search(r"<returns>(.*?)</returns>", body, re.S)
    if r:
        d = clean(r.group(1))
        if d:
            print("        returns:           %s" % d[:200])
    lic = re.search(r"License requirements:(.*?)</para>", body, re.S)
    if lic:
        print("        license:           %s" % clean(lic.group(1))[:160])
    print()


def xml_overloads(docs, method: str):
    """从 XML 取某方法的全部 .NET 重载：[(类型元组, 参数名元组, summary)]"""
    out = []
    for doc in docs:
        text = doc.read_text(encoding="utf-8", errors="replace")
        for kind, name, body in iter_members(text):
            if kind != "M" or "(" not in name:
                continue
            head, arg = name.split("(", 1)
            short = head.rsplit(".", 1)[-1]      # 注意：不能直接 rsplit(".")，
            if short != method:                   # 参数类型里也有点（NXOpen.SmartObject.UpdateOption）
                continue
            arg = arg[:-1] if arg.endswith(")") else arg
            types = tuple(x.strip() for x in arg.split(",")) if arg else ()
            pnames = tuple(re.findall(r'<param name="(\w+)"', body))
            s = re.search(r"<summary>(.*?)</summary>", body, re.S)
            out.append((types, pnames, clean(s.group(1)) if s else "", doc.name))
    return out


def py_overloads(obj):
    """从 Python 绑定的 __doc__ 取真实重载：[(方法名, 参数名元组)]"""
    try:
        d = getattr(obj, "__doc__", None) or ""
    except Exception:
        return []
    out = []
    for line in d.splitlines():
        line = line.strip()
        if not line.startswith("*"):
            continue
        m = re.search(r"``(\w+)\((.*?)\)``", line)
        if not m:
            continue
        arg = m.group(2).strip()
        pnames = tuple(x.strip() for x in arg.split(",")) if arg else ()
        out.append((m.group(1), pnames))
    return out


def resolve_in_binding(symbol: str):
    """在 NXOpen 绑定里定位符号：先按点号路径走，退化则全局搜属性名。"""
    import NXOpen
    obj = NXOpen
    if "." in symbol:
        try:
            for part in symbol.split("."):
                if part == "NXOpen":
                    continue
                obj = getattr(obj, part)
            return symbol, obj
        except AttributeError:
            pass
    tail = symbol.rsplit(".", 1)[-1]
    hits = []

    def scan(mod, path):
        for nm in dir(mod):
            if nm.startswith("_"):
                continue
            try:
                sub = getattr(mod, nm)
            except Exception:
                continue
            if hasattr(sub, tail):
                hits.append(("%s.%s.%s" % (path, nm, tail), getattr(sub, tail)))
    scan(NXOpen, "NXOpen")
    for nm in dir(NXOpen):
        if nm.startswith("_") or not nm[0].isupper():
            continue
        try:
            sub = getattr(NXOpen, nm)
        except Exception:
            continue
        if type(sub).__name__ == "module":
            try:
                scan(sub, "NXOpen." + nm)
            except Exception:
                pass
    return (hits[0] if hits else (None, None)), len(hits)


def python_mode(docs, symbol: str, limit: int) -> int:
    try:
        import NXOpen  # noqa: F401
    except ImportError:
        print("!! NXOpen 只能在 NX 进程内导入（NX 外报 ModuleNotFoundError）。")
        print("   在 NX 里跑：")
        print("     exec(open(r'%s').read())" % Path(__file__).resolve())
        print("     import sys; sys.argv = ['nxapi', '--python', '%s']; main()" % symbol)
        print("   或用 nsa-mcp-hub 的 ug_run_python 调本文件。\n")

    name = symbol.rsplit(".", 1)[-1]
    xs = xml_overloads(docs, name)
    print("XML 侧：%s 有 %d 个 .NET 重载" % (name, len(xs)))
    if not xs:
        print("  （XML 里没找到，检查方法名拼写）")
        return 1

    try:
        import NXOpen  # noqa: F401
        (path, obj), n_hits = resolve_in_binding(symbol)   # 返回 ((path, obj), 命中数)
        if obj is None:
            print("Python 侧：绑定里找不到 %s" % symbol)
            return 1
        if n_hits > 1:
            print("  （绑定里有 %d 处同名成员，取第一个；用带命名空间的路径可精确指定）" % n_hits)
        ps = py_overloads(obj)
        print("Python 侧：%s 有 %d 个重载（来自实际安装的绑定，最权威）\n" % (path, len(ps)))
        # 按参数名序列匹配；同名序列可能有多个（类型不同），全部列出
        by_names = {}
        for types, pnames, summ, src in xs:
            by_names.setdefault(pnames, []).append((types, summ, src))
        unmatched = []
        for i, (mname, pnames) in enumerate(ps[:limit], 1):
            cands = by_names.get(pnames, [])
            print("  %2d  %s(%s)" % (i, mname, ", ".join(pnames)))
            if not cands:
                print("        （XML 里没有参数名完全一致的重载）")
                unmatched.append(pnames)
                continue
            for types, summ, src in cands:
                print("        → (%s)   [%s]" % (", ".join(types), src))
                if summ:
                    print("          %s" % summ[:150])
        if len(ps) > limit:
            print("  ... 另有 %d 个重载被 --limit 截断" % (len(ps) - limit))
        if unmatched:
            print("\n  未匹配 %d 个：%s" % (len(unmatched), unmatched[:6]))
        return 0
    except ImportError:
        print("Python 侧：当前不在 NX 内，只给 .NET 侧")
        for i, (types, pnames, summ, src) in enumerate(xs[:limit], 1):
            print("  %2d  (%s)" % (i, ", ".join(types)))
            print("        参数名 %s   [%s]" % (", ".join(pnames) or "-", src))
            if summ:
                print("        %s" % summ[:150])
        return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="查本机 NX 的 NXOpen .NET API 文档")
    ap.add_argument("symbol", nargs="?", help="类型名或成员名（可带命名空间）")
    ap.add_argument("--grep", help="在摘要/参数说明里全文搜")
    ap.add_argument("--brief", action="store_true", help="只打印签名")
    ap.add_argument("--python", action="store_true",
                    help="并排显示 Python 绑定的真实重载 + 对应 .NET 类型（需在 NX 内跑）")
    ap.add_argument("--limit", type=int, default=40)
    a = ap.parse_args()

    if not a.symbol and not a.grep:
        ap.print_help()
        return 2

    managed = find_managed()
    if managed is None:
        print("找不到 NXOpen*.xml。设 NX_MANAGED_DIR 指向 <NX>\\NXBIN\\managed")
        return 1
    docs = sorted(managed.glob("NXOpen*.xml"))
    print("数据源: %s" % managed)
    print("        %s\n" % ", ".join(p.name for p in docs))

    if a.python:
        return python_mode(docs, a.symbol, a.limit)

    hits = 0
    for doc in docs:
        text = doc.read_text(encoding="utf-8", errors="replace")
        for kind, name, body in iter_members(text):
            if a.grep:
                if a.grep.lower() not in clean(body).lower():
                    continue
            else:
                tail = name.rsplit(".", 1)[-1]
                if not (a.symbol in name or a.symbol == tail
                        or name.startswith(a.symbol + ".")):
                    continue
            hits += 1
            if hits > a.limit:
                print("... 超过 --limit %d 条，截断" % a.limit)
                break
            print("[%s]" % doc.name)
            show(kind, name, body, a.brief)
        if hits > a.limit:
            break
    print("共 %d 条" % hits)
    return 0


if __name__ == "__main__":
    sys.exit(main())
