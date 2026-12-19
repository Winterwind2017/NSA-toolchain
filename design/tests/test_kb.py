"""知识库（kb/）完整性校验与中英文/国标/件号检索回归测试。"""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
KB_SCRIPTS = REPO_ROOT / "kb" / "scripts"
if str(KB_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(KB_SCRIPTS))

import kb_index  # noqa: E402
import kb_search  # noqa: E402
import kb_validate  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _ensure_fresh_kb_index():
    """Ensure manifest.json & kb.sqlite are freshly built for offline CI runs."""
    kb_index.build_index()


def test_kb_validate_clean():
    errors = kb_validate.validate()
    assert errors == [], f"KB 校验存在错误: {errors}"


def test_kb_search_public_standards_handbook_and_checklists():
    # 1) Chinese phrase -> hits L2 GB/T 25198 elliptical head
    hits_head = kb_search.search("椭圆封头", limit=5)
    assert any(h["id"] == "L2-STD-GB25198-HEADS" for h in hits_head)

    # 2) Standard filter
    hits_std = kb_search.search(std="GB/T 25198", limit=5)
    assert any(h["id"] == "L2-STD-GB25198-HEADS" for h in hits_std)

    # 3) Diameter symbol normalization (Ø50.5)
    hits_ferrule = kb_search.search("Ø50.5", layer="L2", limit=5)
    assert any(h["id"] == "L2-STD-SANITARY-FITTINGS" for h in hits_ferrule)

    # 4) Pipe thread G1/2
    hits_g12 = kb_search.search("G1/2", layer="L2", limit=5)
    assert any(h["id"] == "L2-STD-THREADS-G-METRIC" for h in hits_g12)

    # 5) GB/T 1804 tolerances & anti-poisoning check
    hits_1804 = kb_search.search(std="GB/T 1804", layer="L2", limit=5)
    assert any(h["id"] == "L2-STD-GB1804-DRAWING-TOLERANCES" for h in hits_1804)
    tol_doc = json.loads(
        (REPO_ROOT / "kb/02_standards_data/drawing_general_tolerances.json").read_text(encoding="utf-8")
    )
    assert "workshop_nonstandard_titleblock_default" not in tol_doc

    # 6) L1 engineering module indexing
    hits_eng = kb_search.search("DesignChecker", layer="L1", limit=5)
    assert any(h["id"] == "L1-ENG-design_checker" for h in hits_eng)

    # 7) L3 Handbook pian routing
    hits_hb = kb_search.search("制动器", layer="L3", limit=5)
    assert any(h["layer"] == "L3" for h in hits_hb)

    # 8) L4 Generic audit checklists & outsourced red flags
    hits_sw = kb_search.search("五项联检 干涉检查", layer="L4", limit=5)
    assert any(h["id"] == "L4-CHK-SW-ASSEMBLY-AUDIT" for h in hits_sw)

    hits_elec = kb_search.search("屏蔽层接地 水流开关", layer="L4", limit=5)
    assert any(h["id"] == "L4-CHK-ELECTRICAL-PLC-WIRING" for h in hits_elec)

    hits_itpm = kb_search.search("Muting ITPM", layer="L4", limit=5)
    assert any(h["id"] == "L4-CHK-ENTERPRISE-SPEC-SAFETY-ITPM" for h in hits_itpm)

    hits_def4 = kb_search.search("角度公差 线径 镜像标准件", layer="L4", limit=5)
    assert any(h["id"] == "L4-DEF-004" for h in hits_def4)
