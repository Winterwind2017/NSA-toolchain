"""
输送线与安全防护

常用输送线设计要点、安全防护设计。
"""

from dataclasses import dataclass
from typing import Dict, List


# 常用输送线类型
CONVEYOR_TYPES: Dict[str, Dict] = {
    "皮带输送线": {
        "load_capacity": "1-50kg/m",
        "speed_range": "0.1-2m/s",
        "application": "轻工、包装、电子",
        "advantages": ["结构简单", "成本低", "噪音小"],
        "disadvantages": ["负载小", "精度低"],
    },
    "滚筒输送线": {
        "load_capacity": "10-500kg/m",
        "speed_range": "0.1-1.5m/s",
        "application": "重载、箱装、托盘",
        "advantages": ["负载大", "结构坚固"],
        "disadvantages": ["噪音大", "成本较高"],
    },
    "链板输送线": {
        "load_capacity": "50-1000kg/m",
        "speed_range": "0.05-1m/s",
        "application": "重载、高温、油雾环境",
        "advantages": ["负载大", "耐高温", "耐油"],
        "disadvantages": ["成本高", "噪音大"],
    },
    "倍速链输送线": {
        "load_capacity": "10-100kg/m",
        "speed_range": "0.1-0.5m/s",
        "application": "装配线、流水线",
        "advantages": ["可积放", "节拍可调", "定位准"],
        "disadvantages": ["成本高", "维护复杂"],
    },
}

# 安全防护设计
SAFETY_DESIGN: Dict[str, Dict] = {
    "安全围栏": {
        "height": "1800-2200mm",
        "material": "铝型材+亚克力/网板",
        "application": "设备整体防护",
        "advantages": ["防护全面", "结构美观"],
    },
    "安全门开关": {
        "type": "电磁锁/机械锁",
        "application": "可开启的防护门",
        "advantages": ["开门断电", "安全可靠"],
    },
    "安全光幕": {
        "protection_height": "100-1500mm",
        "resolution": "14/20/30/40mm",
        "application": "人员可接触的危险区域",
        "advantages": ["无接触", "响应快"],
    },
    "急停按钮": {
        "type": "蘑菇头/拉绳",
        "color": "红色",
        "application": "紧急停止",
        "advantages": ["醒目", "操作方便"],
    },
    "安全地毯": {
        "size": "可定制",
        "application": "地面危险区域防护",
        "advantages": ["踩踏触发", "安装方便"],
    },
}

# 常用润滑方式
LUBRICATION_TYPES: Dict[str, Dict] = {
    "手动润滑": {
        "method": "黄油枪/油壶",
        "application": "低速、少润滑点",
        "advantages": ["成本低", "结构简单"],
        "disadvantages": ["维护工作量大"],
    },
    "油脂润滑": {
        "method": "脂润滑泵/分配器",
        "application": "中低速、多点润滑",
        "advantages": ["自动定时", "维护少"],
        "disadvantages": ["成本较高"],
    },
    "油雾润滑": {
        "method": "油雾发生器",
        "application": "高速、滚动轴承",
        "advantages": ["润滑均匀", "冷却好"],
        "disadvantages": ["需要气源", "有污染"],
    },
}


def get_conveyor_info(type: str) -> Dict:
    """获取输送线类型信息"""
    return CONVEYOR_TYPES.get(type, {})


def get_safety_info(type: str) -> Dict:
    """获取安全防护信息"""
    return SAFETY_DESIGN.get(type, {})


def get_lubrication_info(type: str) -> Dict:
    """获取润滑方式信息"""
    return LUBRICATION_TYPES.get(type, {})
