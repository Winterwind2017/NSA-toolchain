"""
详细材料库

常用金属材料、工程塑料的完整性能参数。
"""

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class Material:
    """材料"""
    name: str
    category: str
    density: float
    elastic_modulus: float
    yield_strength: float
    tensile_strength: float
    hardness: str
    application: str


# 常用金属材料性能数据库
METAL_MATERIALS: Dict[str, Dict] = {
    # 碳钢
    "Q235B": {
        "category": "碳钢",
        "density": 7.85,
        "elastic_modulus": 206000,
        "yield_strength": 235,
        "tensile_strength": 400,
        "hardness": "HB120-160",
        "application": "一般结构件、机架",
    },
    "45钢": {
        "category": "碳钢",
        "density": 7.85,
        "elastic_modulus": 209000,
        "yield_strength": 355,
        "tensile_strength": 600,
        "hardness": "HB170-217",
        "application": "轴类、齿轮、连杆",
    },
    "40Cr": {
        "category": "合金钢",
        "density": 7.85,
        "elastic_modulus": 209000,
        "yield_strength": 785,
        "tensile_strength": 980,
        "hardness": "HB200-250",
        "application": "重要轴类、齿轮",
    },
    # 不锈钢
    "304不锈钢": {
        "category": "不锈钢",
        "density": 7.93,
        "elastic_modulus": 193000,
        "yield_strength": 205,
        "tensile_strength": 520,
        "hardness": "HB187",
        "application": "耐腐蚀件、食品设备",
    },
    "316L不锈钢": {
        "category": "不锈钢",
        "density": 7.98,
        "elastic_modulus": 193000,
        "yield_strength": 205,
        "tensile_strength": 485,
        "hardness": "HB187",
        "application": "耐酸碱、医疗设备",
    },
    # 铝合金
    "6061-T6铝合金": {
        "category": "铝合金",
        "density": 2.70,
        "elastic_modulus": 68900,
        "yield_strength": 276,
        "tensile_strength": 310,
        "hardness": "HB95",
        "application": "一般结构件、安装板",
    },
    "7075-T6铝合金": {
        "category": "铝合金",
        "density": 2.81,
        "elastic_modulus": 71700,
        "yield_strength": 503,
        "tensile_strength": 572,
        "hardness": "HB150",
        "application": "高强度结构件、航空件",
    },
    # 铜
    "黄铜 H62": {
        "category": "铜合金",
        "density": 8.50,
        "elastic_modulus": 100000,
        "yield_strength": 200,
        "tensile_strength": 330,
        "hardness": "HB56",
        "application": "导电件、衬套",
    },
}

# 常用工程塑料性能数据库
PLASTIC_MATERIALS: Dict[str, Dict] = {
    "POM (赛钢)": {
        "category": "工程塑料",
        "density": 1.41,
        "elastic_modulus": 2800,
        "yield_strength": 70,
        "tensile_strength": 70,
        "hardness": "M94",
        "application": "耐磨件、齿轮、滑块",
    },
    "PEEK": {
        "category": "工程塑料",
        "density": 1.30,
        "elastic_modulus": 3600,
        "yield_strength": 100,
        "tensile_strength": 100,
        "hardness": "M100",
        "application": "耐高温耐磨件",
    },
    "PA66 (尼龙)": {
        "category": "工程塑料",
        "density": 1.14,
        "elastic_modulus": 2800,
        "yield_strength": 80,
        "tensile_strength": 80,
        "hardness": "M80",
        "application": "齿轮、衬套、绝缘件",
    },
    "亚克力 (PMMA)": {
        "category": "工程塑料",
        "density": 1.18,
        "elastic_modulus": 3000,
        "yield_strength": 70,
        "tensile_strength": 70,
        "hardness": "M90",
        "application": "透明罩、视窗",
    },
}


def get_material_info(name: str) -> Dict:
    """获取材料性能"""
    all_materials = {**METAL_MATERIALS, **PLASTIC_MATERIALS}
    return all_materials.get(name, {})


def list_materials(category: str = "") -> List[str]:
    """列出所有材料"""
    all_materials = {**METAL_MATERIALS, **PLASTIC_MATERIALS}
    if category:
        return [name for name, info in all_materials.items() if info["category"] == category]
    return list(all_materials.keys())
