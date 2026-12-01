"""SolidWorks 进程内插件的离线契约与判据测试（不启动 SolidWorks）。"""

from __future__ import annotations

from swkit.registry import REGISTRY
from swkit.verified.addin import (
    ADDIN_GUID,
    SOURCE_FILES,
    addin_source_dir,
    judge_addin_status,
)


def test_addin_source_and_registry_ready() -> None:
    src_dir = addin_source_dir()
    assert src_dir.is_dir()
    assert (src_dir / "Nsa.SwAddin.csproj").is_file()
    for name in SOURCE_FILES:
        assert (src_dir / name).is_file(), f"缺少源码文件 {name}"

    entry = REGISTRY["sw_inproc_addin"]
    assert entry.status == "verified"
    assert entry.implemented is True
    assert "33.4.1" in entry.evidence


def _healthy_snapshot() -> dict:
    return {
        "addin_guid": ADDIN_GUID,
        "connected": True,
        "cookie": 4,
        "callback_bound": True,
        "in_process_pid": 13320,
        "process_name": "SLDWORKS",
        "command_group_id": 17017,
        "command_group_activated": True,
        "command_ids": [41655, 41656, 41657],
        "command_names": ["打开任务窗格", "打开属性页", "刷新插件状态"],
        "taskpane_created": True,
        "taskpane_shown": True,
        "property_page_created": True,
        "property_page_shown": True,
    }


def test_judge_addin_status_passes_on_complete_snapshot() -> None:
    checks = judge_addin_status(
        _healthy_snapshot(),
        expected_sw_pid=13320,
        require_property_page=True,
    )
    assert all(checks.values()), checks


def test_judge_addin_status_rejects_pid_mismatch_missing_commands_and_closed_ui() -> None:
    wrong_pid = _healthy_snapshot()
    wrong_pid["in_process_pid"] = 99999
    assert judge_addin_status(wrong_pid, expected_sw_pid=13320)["in_process_pid"] is False

    no_cmds = _healthy_snapshot()
    no_cmds["command_ids"] = []
    assert judge_addin_status(no_cmds)["commands_registered"] is False

    no_ui = _healthy_snapshot()
    no_ui["taskpane_shown"] = False
    no_ui["property_page_shown"] = False
    assert judge_addin_status(no_ui)["taskpane_or_property_page"] is False

    no_pm = _healthy_snapshot()
    no_pm["property_page_shown"] = False
    assert judge_addin_status(no_pm, require_property_page=False)["taskpane_or_property_page"] is True
    assert judge_addin_status(no_pm, require_property_page=True)["property_page_opened"] is False
