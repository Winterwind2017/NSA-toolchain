"""
常用机构库

顶升/翻转/移栽/夹爪等常用机构设计要点与选型。
"""

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class Mechanism:
    """机构"""
    name: str
    type: str
    load_capacity_kg: float
    stroke_mm: float
    speed_mm_s: float
    accuracy_mm: float
    cost_level: str
    application: str
    advantages: List[str] = field(default_factory=list)
    disadvantages: List[str] = field(default_factory=list)


# 顶升机构库
LIFT_MECHANISMS: Dict[str, Dict] = {
    "气缸顶升": {
        "type": "气动",
        "load_range": "0-50kg",
        "stroke_range": "50-300mm",
        "speed": "快 (200-500mm/s)",
        "accuracy": "±0.5mm",
        "cost": "低",
        "application": "短行程、轻负载顶升",
        "advantages": ["速度快", "成本低", "结构简单"],
        "disadvantages": ["行程有限", "推力有限"],
    },
    "丝杠顶升": {
        "type": "电动",
        "load_range": "0-500kg",
        "stroke_range": "100-1000mm",
        "speed": "中 (50-200mm/s)",
        "accuracy": "±0.05mm",
        "cost": "中",
        "application": "长行程、高精度顶升",
        "advantages": ["精度高", "行程大", "推力大"],
        "disadvantages": ["速度慢", "成本较高"],
    },
    "电动缸顶升": {
        "type": "电动",
        "load_range": "0-2000kg",
        "stroke_range": "100-500mm",
        "speed": "中 (50-300mm/s)",
        "accuracy": "±0.02mm",
        "cost": "高",
        "application": "高精度、大负载顶升",
        "advantages": ["精度极高", "推力大", "可控性好"],
        "disadvantages": ["成本高", "维护复杂"],
    },
}

# 翻转机构库
FLIP_MECHANISMS: Dict[str, Dict] = {
    "气缸翻转": {
        "type": "气动",
        "load_range": "0-20kg",
        "angle_range": "90°/180°",
        "speed": "快",
        "accuracy": "±1°",
        "cost": "低",
        "application": "轻负载翻转",
        "advantages": ["速度快", "成本低", "结构简单"],
        "disadvantages": ["负载小", "冲击大"],
    },
    "电机翻转": {
        "type": "电动",
        "load_range": "0-100kg",
        "angle_range": "任意角度",
        "speed": "可调",
        "accuracy": "±0.1°",
        "cost": "中",
        "application": "中负载、高精度翻转",
        "advantages": ["精度高", "角度可调", "负载大"],
        "disadvantages": ["成本较高", "需要减速机"],
    },
    "凸轮分割器翻转": {
        "type": "凸轮",
        "load_range": "0-50kg",
        "angle_range": "90°/180°/270°",
        "speed": "快",
        "accuracy": "±0.05°",
        "cost": "中高",
        "application": "高速间歇翻转",
        "advantages": ["精度极高", "速度快", "自锁"],
        "disadvantages": ["成本高", "角度固定"],
    },
}

# 移栽机构库
TRANSFER_MECHANISMS: Dict[str, Dict] = {
    "直线模组移栽": {
        "type": "电动",
        "load_range": "0-50kg",
        "stroke_range": "100-2000mm",
        "speed": "快 (500-1500mm/s)",
        "accuracy": "±0.05mm",
        "cost": "中",
        "application": "直线移栽、定位",
        "advantages": ["精度高", "速度快", "行程大"],
        "disadvantages": ["成本中等"],
    },
    "龙门移栽": {
        "type": "电动",
        "load_range": "0-200kg",
        "stroke_range": "500-5000mm",
        "speed": "中 (300-800mm/s)",
        "accuracy": "±0.1mm",
        "cost": "高",
        "application": "大负载、大行程移栽",
        "advantages": ["负载大", "行程大", "刚性好"],
        "disadvantages": ["成本高", "占地大"],
    },
    "皮带移栽": {
        "type": "电动",
        "load_range": "0-10kg",
        "stroke_range": "1000-10000mm",
        "speed": "快 (1000-3000mm/s)",
        "accuracy": "±0.5mm",
        "cost": "低",
        "application": "轻负载、长距离输送",
        "advantages": ["成本低", "速度快", "行程大"],
        "disadvantages": ["精度低", "负载小"],
    },
}

# 夹爪机构库
GRIPPER_MECHANISMS: Dict[str, Dict] = {
    "平行夹爪": {
        "type": "气动",
        "grip_force_range": "5-100N",
        "stroke_range": "2-20mm",
        "application": "方形/规则工件抓取",
        "advantages": ["结构简单", "成本低", "夹持稳定"],
        "disadvantages": ["行程小", "适应性差"],
    },
    "角度夹爪": {
        "type": "气动",
        "grip_force_range": "5-50N",
        "angle_range": "30°/60°/90°",
        "application": "圆形/不规则工件抓取",
        "advantages": ["适应性强", "结构紧凑"],
        "disadvantages": ["夹持力小"],
    },
    "真空吸附": {
        "type": "气动",
        "grip_force_range": "10-200N",
        "application": "平整表面工件抓取",
        "advantages": ["无接触损伤", "速度快", "适合薄片"],
        "disadvantages": ["需要平整表面", "有泄漏风险"],
    },
    "电动夹爪": {
        "type": "电动",
        "grip_force_range": "10-500N",
        "stroke_range": "5-50mm",
        "application": "精密抓取、力控抓取",
        "advantages": ["力控精确", "行程可调", "可编程"],
        "disadvantages": ["成本高", "速度较慢"],
    },
}


def recommend_lift_mechanism(
    load_kg: float,
    stroke_mm: float,
    precision_required: bool = False,
) -> List[Dict]:
    """推荐顶升机构"""
    recommendations = []
    for name, info in LIFT_MECHANISMS.items():
        # 简化匹配
        recommendations.append({"name": name, **info})
    return recommendations


def recommend_transfer_mechanism(
    load_kg: float,
    stroke_mm: float,
    speed_mm_s: float = 500,
) -> List[Dict]:
    """推荐移栽机构"""
    recommendations = []
    for name, info in TRANSFER_MECHANISMS.items():
        recommendations.append({"name": name, **info})
    return recommendations
