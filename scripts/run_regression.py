#!/usr/bin/env python3
"""全仓离线回归入口：按包隔离 PYTHONPATH 跑完 1–17 项全部回归套件 + 便携路径门禁。

用法：
  python scripts/run_regression.py             # 跑全部离线回归并打印 1–17 覆盖矩阵
  python scripts/run_regression.py --json      # 输出机器可读 JSON
  python scripts/run_regression.py --matrix    # 仅打印 1–17 覆盖矩阵并校验文件存在
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

# 1–17 项能力缺口回归覆盖映射（与 kernels/sw/tests/test_gap18_regression.py 保持一致）
COVERAGE_MATRIX: List[Dict[str, Any]] = [
    {"item": 1, "name": "渐开线直齿轮实体",
     "tests": ["design/tests/test_added_checks.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_involute_gear.py"]},
    {"item": 2, "name": "圆孔未生成诊断",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_hole_miss.py"]},
    {"item": 3, "name": "已显示尺寸公差只读提取",
     "tests": ["kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_dimension_tolerance.py"]},
    {"item": 4, "name": "钻孔面板",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_drilling_panel.py"]},
    {"item": 5, "name": "焊件端部斜接和切割清单",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_miter_frame.py"]},
    {"item": 6, "name": "钣金原生展开 DXF",
     "tests": ["kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_flat_dxf.py"]},
    {"item": 7, "name": "原生 Pack and Go 与改名引用",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_pack_and_go.py"]},
    {"item": 8, "name": "无 SolidWorks 写出六种开放格式",
     "tests": ["kernels/acad/tests/test_brep.py"],
     "live": []},
    {"item": 9, "name": "模型尺寸进工程图及重叠/尺寸链复核",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py"],
     "live": ["kernels/sw/tests/live_model_dims.py"]},
    {"item": 10, "name": "投影公差带框下毫米高度",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_gtol_zone.py"]},
    {"item": 11, "name": "新建运动算例旋转马达",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_rotary_motor.py"]},
    {"item": 12, "name": "原生筋",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": ["kernels/sw/tests/live_rib_native.py"]},
    {"item": 13, "name": "CNC 圆角与减重（6 小项）",
     "tests": ["kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"],
     "live": [
         "kernels/sw/tests/live_face_fillet.py",
         "kernels/sw/tests/live_setback.py",
         "kernels/sw/tests/live_cnc_rest.py",
         "kernels/sw/tests/live_cnc_all.py",
         # 保持线圆角的独立手工实现（不经过 swkit.verified.cnc.hold_line_fillet 封装），
         # 与 live_cnc_all.py 里那一小项互为交叉验证
         "kernels/sw/tests/live_hold_probe.py",
     ]},
    {"item": 14, "name": "DXF 制图检查报告",
     "tests": ["kernels/acad/tests/test_dxf_review.py"],
     "live": []},
    {"item": 15, "name": "无 AutoCAD 的 DXF 预览",
     "tests": ["kernels/acad/tests/test_dxf_preview.py"],
     "live": []},
    {"item": 16, "name": "NSA 窗口预览台",
     "tests": ["kernels/sw/tests/test_preview_workbench.py", "design/tests/test_gapfill.py"],
     "live": []},
    {"item": 17, "name": "SolidWorks 进程内插件",
     "tests": ["kernels/sw/tests/test_addin.py"],
     "live": ["kernels/sw/tests/live_addin.py"]},
]


def _suite_specs() -> List[Dict[str, Any]]:
    specs: List[Dict[str, Any]] = [
        {
            "name": "swkit",
            "cwd": os.path.join(ROOT, "kernels", "sw"),
            "pythonpath": [os.path.join(ROOT, "kernels", "sw", "src")],
            "cmd": [
                PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q",
                "tests/test_offline.py",
                "tests/test_rib_weld_preview.py",
                "tests/test_preview_workbench.py",
                "tests/test_addin.py",
                "tests/test_weldment_library.py",
                "tests/test_gap18_regression.py",
            ],
        },
        {
            "name": "acadkit",
            "cwd": os.path.join(ROOT, "kernels", "acad"),
            "pythonpath": [os.path.join(ROOT, "kernels", "acad", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "nxkit",
            "cwd": os.path.join(ROOT, "kernels", "nx"),
            "pythonpath": [os.path.join(ROOT, "kernels", "nx", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "gxkit",
            "cwd": os.path.join(ROOT, "kernels", "gx"),
            "pythonpath": [os.path.join(ROOT, "kernels", "gx", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "codesyskit",
            "cwd": os.path.join(ROOT, "kernels", "codesys"),
            "pythonpath": [os.path.join(ROOT, "kernels", "codesys", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "autoshopkit",
            "cwd": os.path.join(ROOT, "kernels", "autoshop"),
            "pythonpath": [os.path.join(ROOT, "kernels", "autoshop", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "design",
            "cwd": os.path.join(ROOT, "design"),
            "pythonpath": [os.path.join(ROOT, "design"), os.path.join(ROOT, "kernels", "sw", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "hub",
            "cwd": os.path.join(ROOT, "hub"),
            "pythonpath": [os.path.join(ROOT, "hub", "src")],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "tests"],
        },
        {
            "name": "scripts",
            "cwd": ROOT,
            "pythonpath": [
                os.path.join(ROOT, "kernels", "acad", "src"),
                os.path.join(ROOT, "kernels", "sw", "src"),
            ],
            "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "scripts/tests"],
        },
        {
            "name": "portable_paths",
            "cwd": ROOT,
            "pythonpath": [],
            "cmd": [PY, os.path.join(ROOT, "scripts", "check_portable_paths.py")],
        },
    ]
    skills_root = os.path.join(ROOT, "skills")
    if os.path.isdir(skills_root):
        for name in sorted(os.listdir(skills_root)):
            test_file = os.path.join(skills_root, name, "tests", "test_skill.py")
            if os.path.isfile(test_file):
                specs.append({
                    "name": "skill:%s" % name,
                    "cwd": os.path.join(skills_root, name),
                    "pythonpath": [
                        os.path.join(ROOT, "kernels", "acad", "src"),
                        os.path.join(ROOT, "kernels", "sw", "src"),
                        os.path.join(ROOT, "kernels", "nx", "src"),
                        os.path.join(ROOT, "kernels", "gx", "src"),
                        os.path.join(ROOT, "kernels", "codesys", "src"),
                        os.path.join(ROOT, "kernels", "autoshop", "src"),
                    ],
                    "cmd": [PY, "-m", "pytest", "-p", "no:cacheprovider", "-q", test_file],
                })
    return specs


def _parse_pytest_counts(output: str) -> Dict[str, int]:
    counts = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    for key in ("passed", "failed", "skipped", "error", "errors"):
        match = re.search(r"(\d+)\s+%s\b" % key, output)
        if match:
            target = "errors" if key.startswith("error") else key
            counts[target] = max(counts[target], int(match.group(1)))
    return counts


def check_matrix() -> Dict[str, Any]:
    rows = []
    missing = []
    for entry in COVERAGE_MATRIX:
        ok_tests = all(os.path.isfile(os.path.join(ROOT, *p.split("/"))) for p in entry["tests"])
        ok_live = all(os.path.isfile(os.path.join(ROOT, *p.split("/"))) for p in entry["live"])
        item_ok = ok_tests and ok_live and bool(entry["tests"])
        if not item_ok:
            missing.append(entry["item"])
        rows.append({
            "item": entry["item"],
            "name": entry["name"],
            "offline_tests": entry["tests"],
            "live_tests": entry["live"],
            "ok": item_ok,
        })
    return {"ok": len(missing) == 0 and len(rows) == 17, "missing_items": missing, "items": rows}


def run_all() -> Dict[str, Any]:
    matrix = check_matrix()
    suites = []
    total = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0}
    for spec in _suite_specs():
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        extra_pp = [p for p in spec["pythonpath"] if os.path.isdir(p)]
        if extra_pp:
            existing = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = os.pathsep.join(extra_pp + ([existing] if existing else []))
        t0 = time.monotonic()
        proc = subprocess.run(
            spec["cmd"],
            cwd=spec["cwd"],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        elapsed = round(time.monotonic() - t0, 2)
        combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        counts = _parse_pytest_counts(combined) if "pytest" in spec["cmd"] else {
            "passed": 1 if proc.returncode == 0 else 0,
            "failed": 0 if proc.returncode == 0 else 1,
            "skipped": 0,
            "errors": 0,
        }
        for k in total:
            total[k] += counts[k]
        last_line = next((ln.strip() for ln in reversed(combined.splitlines()) if ln.strip()), "")
        suites.append({
            "name": spec["name"],
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "elapsed_s": elapsed,
            "counts": counts,
            "summary": last_line,
            "tail": combined[-1200:] if proc.returncode != 0 else "",
        })
    all_ok = matrix["ok"] and all(s["ok"] for s in suites)
    return {
        "ok": all_ok,
        "matrix": matrix,
        "totals": total,
        "suites": suites,
    }


def _print_text(report: Dict[str, Any], *, matrix_only: bool = False) -> None:
    print("== 1–17 项能力缺口回归覆盖矩阵 ==")
    for row in report["matrix"]["items"]:
        mark = "OK" if row["ok"] else "MISS"
        print("  [%s] %2d. %s  (offline=%d, live=%d)" % (
            mark, row["item"], row["name"], len(row["offline_tests"]), len(row["live_tests"]),
        ))
    if matrix_only:
        return
    print("\n== 离线回归套件结果 ==")
    for s in report["suites"]:
        mark = "PASS" if s["ok"] else "FAIL"
        print("  [%s] %-32s (%5.2fs)  %s" % (mark, s["name"], s["elapsed_s"], s["summary"]))
        if not s["ok"] and s["tail"]:
            print(s["tail"])
    t = report["totals"]
    print("\n总计：passed=%d  failed=%d  skipped=%d  errors=%d  结果=%s" % (
        t["passed"], t["failed"], t["skipped"], t["errors"],
        "PASS" if report["ok"] else "FAIL",
    ))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="NSA-toolchain 1–17 项全仓离线回归入口")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    parser.add_argument("--matrix", action="store_true", help="仅检查并打印 1–17 覆盖矩阵")
    args = parser.parse_args(argv)

    if args.matrix:
        report = {"ok": False, "matrix": check_matrix(), "totals": {}, "suites": []}
        report["ok"] = report["matrix"]["ok"]
    else:
        report = run_all()

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_text(report, matrix_only=args.matrix)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
