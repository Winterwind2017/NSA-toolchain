"""
设计检查清单与公差速查

设计完成后的检查清单、常用公差配合速查。
"""

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class DesignChecklist:
    """设计检查清单"""
    category: str
    items: List[str] = field(default_factory=list)


# 常用设计检查清单
DESIGN_CHECKLISTS: List[DesignChecklist] = [
    DesignChecklist(
        category="结构设计",
        items=[
            "是否满足强度要求？",
            "是否满足刚度要求？",
            "是否考虑了装配工艺？",
            "是否考虑了维护空间？",
            "是否有干涉风险？",
            "是否考虑了重量优化？",
        ],
    ),
    DesignChecklist(
        category="零件设计",
        items=[
            "是否有倒角/圆角？",
            "是否有退刀槽？",
            "是否有便于加工的结构？",
            "公差是否标注合理？",
            "材料选择是否合适？",
            "热处理要求是否标注？",
        ],
    ),
    DesignChecklist(
        category="装配设计",
        items=[
            "是否便于装配？",
            "是否有定位结构？",
            "是否有紧固结构？",
            "是否考虑了装配顺序？",
            "是否有防错设计？",
        ],
    ),
    DesignChecklist(
        category="电气设计",
        items=[
            "是否有足够的走线空间？",
            "是否有散热考虑？",
            "是否有接地设计？",
            "是否有安全防护？",
        ],
    ),
    DesignChecklist(
        category="安全设计",
        items=[
            "是否有急停按钮？",
            "是否有安全门开关？",
            "是否有安全光幕？",
            "是否有安全标识？",
            "运动部件是否有防护？",
        ],
    ),
]

# 常用公差配合速查
TOLERANCE_FITS: Dict[str, Dict] = {
    "间隙配合": {
        "H7/g6": "小间隙，精密定位",
        "H7/h6": "零间隙，精密滑动",
        "H8/f7": "中等间隙，一般滑动",
        "H9/d9": "大间隙，松散配合",
    },
    "过渡配合": {
        "H7/k6": "小过盈/间隙，定位好",
        "H7/js6": "过渡，一般定位",
        "H7/n6": "小过盈，需要敲入",
    },
    "过盈配合": {
        "H7/p6": "轻压入，永久连接",
        "H7/s6": "中压入，过盈较大",
        "H7/u6": "重压入，过盈很大",
    },
}

# 常用形位公差
GEOMETRIC_TOLERANCES: Dict[str, str] = {
    "平面度": "0.01-0.05mm",
    "平行度": "0.02-0.1mm",
    "垂直度": "0.02-0.1mm",
    "同轴度": "0.01-0.05mm",
    "圆度": "0.005-0.02mm",
    "圆柱度": "0.01-0.05mm",
    "位置度": "0.05-0.2mm",
}


def get_checklist(category: str = "") -> List[DesignChecklist]:
    """获取检查清单"""
    if category:
        return [c for c in DESIGN_CHECKLISTS if c.category == category]
    return DESIGN_CHECKLISTS


def get_tolerance_fit(type: str = "") -> Dict:
    """获取公差配合"""
    if type:
        return TOLERANCE_FITS.get(type, {})
    return TOLERANCE_FITS


def get_geometric_tolerance(name: str = "") -> str:
    """获取形位公差"""
    if name:
        return GEOMETRIC_TOLERANCES.get(name, "")
    return GEOMETRIC_TOLERANCES
