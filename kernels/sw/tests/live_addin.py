"""真机验证 SolidWorks 2025 进程内插件（连接、注册命令、打开任务窗格与属性页、干净卸载）。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw, val  # noqa: E402
from swkit.verified.addin import verify_addin_live  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402


def main() -> int:
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)

    # 打开一个空白零件，确保 PropertyManagerPage 也能真实弹出并激活
    doc = pyw().Dispatch(new_part())
    assert doc is not None, "未能新建零件文档"

    work_dir = Path(tempfile.mkdtemp(prefix="nsa-sw-addin-live-"))
    res = verify_addin_live(
        app,
        build_dir=work_dir,
        open_property_page=True,
        unload_after=True,
        cleanup_registry=True,
    )

    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        try:
            app.CloseAllDocuments(True)
        except Exception:  # noqa: BLE001
            pass

    report = {
        "revision": str(val(app, "RevisionNumber", "")),
        "ok": res["ok"],
        "checks": res["checks"],
        "detail": res["detail"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
