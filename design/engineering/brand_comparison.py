"""
常用品牌选型对比

电机、气动、导轨、PLC 等常用品牌选型对比。
"""

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class BrandInfo:
    """品牌信息"""
    name: str
    country: str
    price_level: str  # 低/中/高
    quality_level: str  # 低/中/高
    after_sales: str  # 好/中/差
    application: str


# 伺服电机品牌对比
SERVO_MOTOR_BRANDS: Dict[str, Dict] = {
    "松下 (Panasonic)": {
        "country": "日本",
        "price_level": "中",
        "quality_level": "高",
        "after_sales": "好",
        "application": "一般工业设备",
    },
    "安川 (Yaskawa)": {
        "country": "日本",
        "price_level": "中高",
        "quality_level": "高",
        "after_sales": "好",
        "application": "高精度、高性能场合",
    },
    "三菱 (Mitsubishi)": {
        "country": "日本",
        "price_level": "中高",
        "quality_level": "高",
        "after_sales": "好",
        "application": "通用工业设备",
    },
    "台达 (Delta)": {
        "country": "中国台湾",
        "price_level": "低",
        "quality_level": "中",
        "after_sales": "好",
        "application": "性价比要求高的场合",
    },
    "汇川 (Inovance)": {
        "country": "中国大陆",
        "price_level": "低",
        "quality_level": "中",
        "after_sales": "好",
        "application": "国产替代、性价比场合",
    },
}

# 气动品牌对比
PNEUMATIC_BRANDS: Dict[str, Dict] = {
    "SMC": {
        "country": "日本",
        "price_level": "高",
        "quality_level": "高",
        "after_sales": "好",
        "application": "高精度、高可靠性场合",
    },
    "费斯托 (Festo)": {
        "country": "德国",
        "price_level": "高",
        "quality_level": "高",
        "after_sales": "好",
        "application": "高端设备、汽车行业",
    },
    "亚德客 (AirTAC)": {
        "country": "中国台湾",
        "price_level": "中",
        "quality_level": "中",
        "after_sales": "好",
        "application": "通用工业设备",
    },
    "气立可 (Chelic)": {
        "country": "中国台湾",
        "price_level": "中低",
        "quality_level": "中",
        "after_sales": "中",
        "application": "性价比场合",
    },
}

# 直线导轨品牌对比
GUIDE_BRANDS: Dict[str, Dict] = {
    "THK": {
        "country": "日本",
        "price_level": "高",
        "quality_level": "高",
        "after_sales": "好",
        "application": "高精度、高刚性场合",
    },
    "HIWIN (上银)": {
        "country": "中国台湾",
        "price_level": "中",
        "quality_level": "高",
        "after_sales": "好",
        "application": "通用工业设备",
    },
    "PMI (银泰)": {
        "country": "中国台湾",
        "price_level": "中低",
        "quality_level": "中",
        "after_sales": "中",
        "application": "性价比场合",
    },
    "ABBA": {
        "country": "中国台湾",
        "price_level": "中低",
        "quality_level": "中",
        "after_sales": "中",
        "application": "一般精度场合",
    },
}

# PLC 品牌对比
PLC_BRANDS: Dict[str, Dict] = {
    "西门子 (Siemens)": {
        "country": "德国",
        "price_level": "高",
        "quality_level": "高",
        "after_sales": "好",
        "application": "中大型设备、高端场合",
    },
    "三菱 (Mitsubishi)": {
        "country": "日本",
        "price_level": "中",
        "quality_level": "高",
        "after_sales": "好",
        "application": "中小型设备",
    },
    "欧姆龙 (Omron)": {
        "country": "日本",
        "price_level": "中",
        "quality_level": "高",
        "after_sales": "好",
        "application": "中小型设备",
    },
    "台达 (Delta)": {
        "country": "中国台湾",
        "price_level": "低",
        "quality_level": "中",
        "after_sales": "好",
        "application": "性价比场合",
    },
    "汇川 (Inovance)": {
        "country": "中国大陆",
        "price_level": "低",
        "quality_level": "中",
        "after_sales": "好",
        "application": "国产替代场合",
    },
}


def recommend_brand(
    category: str,
    budget_level: str = "中",
    quality_required: str = "中",
) -> List[Dict]:
    """推荐品牌"""
    brand_map = {
        "servo_motor": SERVO_MOTOR_BRANDS,
        "pneumatic": PNEUMATIC_BRANDS,
        "guide": GUIDE_BRANDS,
        "plc": PLC_BRANDS,
    }

    brands = brand_map.get(category, {})
    recommendations = []

    for name, info in brands.items():
        # 简化匹配
        if info["price_level"] == budget_level and info["quality_level"] >= quality_required:
            recommendations.append({"name": name, **info})

    return recommendations
