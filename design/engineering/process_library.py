"""
热处理与表面处理工艺库

常用热处理工艺、表面处理工艺参数。
"""

from dataclasses import dataclass
from typing import Dict, List


# 常用热处理工艺
HEAT_TREATMENTS: Dict[str, Dict] = {
    "淬火": {
        "temperature": "820-860℃",
        "cooling": "水冷/油冷",
        "hardness": "HRC50-60",
        "application": "提高硬度和耐磨性",
    },
    "回火": {
        "temperature": "150-650℃",
        "cooling": "空冷",
        "hardness": "根据温度调整",
        "application": "消除应力、调整韧性",
    },
    "退火": {
        "temperature": "850-900℃",
        "cooling": "炉冷",
        "hardness": "HB170-200",
        "application": "细化晶粒、改善切削性",
    },
    "正火": {
        "temperature": "860-880℃",
        "cooling": "空冷",
        "hardness": "HB170-210",
        "application": "细化组织、提高强度",
    },
    "调质": {
        "temperature": "淬火+高温回火",
        "cooling": "油冷+空冷",
        "hardness": "HB220-280",
        "application": "综合力学性能良好",
    },
    "渗碳淬火": {
        "temperature": "900-950℃渗碳 + 800-850℃淬火",
        "cooling": "油冷",
        "hardness": "表面HRC58-62, 芯部HRC30-45",
        "application": "表面硬、芯部韧",
    },
    "氮化": {
        "temperature": "500-550℃",
        "cooling": "炉冷",
        "hardness": "HV800-1200",
        "application": "表面硬、变形小",
    },
}

# 常用表面处理工艺
SURFACE_TREATMENTS: Dict[str, Dict] = {
    "喷塑 (喷涂)": {
        "thickness": "60-120μm",
        "color": "多种颜色",
        "corrosion_resistance": "好",
        "application": "设备外壳、机架",
        "cost": "中",
    },
    "电镀锌": {
        "thickness": "5-15μm",
        "color": "蓝白/彩锌",
        "corrosion_resistance": "中",
        "application": "一般防锈件",
        "cost": "低",
    },
    "电镀硬铬": {
        "thickness": "10-50μm",
        "color": "银色",
        "corrosion_resistance": "好",
        "wear_resistance": "极好",
        "application": "耐磨件、活塞杆",
        "cost": "高",
    },
    "阳极氧化": {
        "thickness": "5-25μm",
        "color": "多种颜色",
        "corrosion_resistance": "好",
        "application": "铝合金件",
        "cost": "中",
    },
    "发黑 (发蓝)": {
        "thickness": "0.5-1μm",
        "color": "黑色",
        "corrosion_resistance": "差",
        "application": "装饰、一般防锈",
        "cost": "低",
    },
    "拉丝": {
        "thickness": "-",
        "color": "金属原色",
        "corrosion_resistance": "差",
        "application": "不锈钢外观件",
        "cost": "中",
    },
    "喷砂": {
        "thickness": "-",
        "color": "哑光",
        "corrosion_resistance": "中",
        "application": "外观件、去除氧化皮",
        "cost": "低",
    },
}


def get_heat_treatment_info(name: str) -> Dict:
    """获取热处理工艺信息"""
    return HEAT_TREATMENTS.get(name, {})


def get_surface_treatment_info(name: str) -> Dict:
    """获取表面处理工艺信息"""
    return SURFACE_TREATMENTS.get(name, {})


def list_heat_treatments() -> List[str]:
    """列出所有热处理工艺"""
    return list(HEAT_TREATMENTS.keys())


def list_surface_treatments() -> List[str]:
    """列出所有表面处理工艺"""
    return list(SURFACE_TREATMENTS.keys())
