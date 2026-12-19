"""
标准件参数库

常用标准件的标准尺寸、性能参数。
"""

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class Fastener:
    """紧固件"""
    name: str
    thread: str
    length: float
    strength_grade: str
    tensile_kn: float


# 常用螺栓参数 (GB/T 5783)
BOLT_STANDARD: Dict[str, Dict] = {
    "M3": {"head_dia": 5.5, "head_height": 2.0, "tensile_kn": 5.0},
    "M4": {"head_dia": 7.0, "head_height": 2.8, "tensile_kn": 8.7},
    "M5": {"head_dia": 8.5, "head_height": 3.5, "tensile_kn": 13.0},
    "M6": {"head_dia": 10.0, "head_height": 4.0, "tensile_kn": 18.0},
    "M8": {"head_dia": 13.0, "head_height": 5.3, "tensile_kn": 32.0},
    "M10": {"head_dia": 16.0, "head_height": 6.4, "tensile_kn": 52.0},
    "M12": {"head_dia": 18.0, "head_height": 7.5, "tensile_kn": 75.0},
    "M16": {"head_dia": 24.0, "head_height": 10.0, "tensile_kn": 130.0},
    "M20": {"head_dia": 30.0, "head_height": 12.5, "tensile_kn": 200.0},
}

# 常用螺母参数 (GB/T 6170)
NUT_STANDARD: Dict[str, Dict] = {
    "M3": {"across_flats": 5.5, "height": 2.4},
    "M4": {"across_flats": 7.0, "height": 3.2},
    "M5": {"across_flats": 8.0, "height": 4.7},
    "M6": {"across_flats": 10.0, "height": 5.2},
    "M8": {"across_flats": 13.0, "height": 6.8},
    "M10": {"across_flats": 16.0, "height": 8.4},
    "M12": {"across_flats": 18.0, "height": 10.8},
    "M16": {"across_flats": 24.0, "height": 14.8},
    "M20": {"across_flats": 30.0, "height": 18.0},
}

# 常用垫圈参数 (GB/T 97.1)
WASHER_STANDARD: Dict[str, Dict] = {
    "M3": {"inner_dia": 3.2, "outer_dia": 7.0, "thickness": 0.5},
    "M4": {"inner_dia": 4.3, "outer_dia": 9.0, "thickness": 0.8},
    "M5": {"inner_dia": 5.3, "outer_dia": 10.0, "thickness": 1.0},
    "M6": {"inner_dia": 6.4, "outer_dia": 12.0, "thickness": 1.6},
    "M8": {"inner_dia": 8.4, "outer_dia": 16.0, "thickness": 1.6},
    "M10": {"inner_dia": 10.5, "outer_dia": 20.0, "thickness": 2.0},
    "M12": {"inner_dia": 13.0, "outer_dia": 24.0, "thickness": 2.5},
    "M16": {"inner_dia": 17.0, "outer_dia": 30.0, "thickness": 3.0},
    "M20": {"inner_dia": 21.0, "outer_dia": 37.0, "thickness": 3.0},
}

# 常用铝型材参数 (欧标)
ALUMINUM_PROFILE: Dict[str, Dict] = {
    "2020": {"width": 20, "height": 20, "weight_kg_m": 1.5},
    "3030": {"width": 30, "height": 30, "weight_kg_m": 2.5},
    "4040": {"width": 40, "height": 40, "weight_kg_m": 3.5},
    "4080": {"width": 40, "height": 80, "weight_kg_m": 6.5},
    "8080": {"width": 80, "height": 80, "weight_kg_m": 10.5},
}

# 常用材料密度 (g/cm³)
MATERIAL_DENSITY: Dict[str, float] = {
    "Q235钢": 7.85,
    "45钢": 7.85,
    "304不锈钢": 7.93,
    "6061铝合金": 2.70,
    "7075铝合金": 2.81,
    "铜": 8.96,
    "黄铜": 8.50,
    "PEEK": 1.30,
    "POM": 1.41,
    "亚克力": 1.18,
}


def get_bolt_info(thread: str) -> Dict:
    """获取螺栓参数"""
    return BOLT_STANDARD.get(thread, {})


def get_nut_info(thread: str) -> Dict:
    """获取螺母参数"""
    return NUT_STANDARD.get(thread, {})


def get_washer_info(thread: str) -> Dict:
    """获取垫圈参数"""
    return WASHER_STANDARD.get(thread, {})


def get_profile_info(profile: str) -> Dict:
    """获取铝型材参数"""
    return ALUMINUM_PROFILE.get(profile, {})


def get_material_density(material: str) -> float:
    """获取材料密度"""
    return MATERIAL_DENSITY.get(material, 7.85)
