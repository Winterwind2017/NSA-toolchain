"""
材料牌号选型专家库

机械加工常用材料牌号选型实战经验。
"""

from dataclasses import dataclass
from typing import Dict, List


# 碳钢与低合金钢
CARBON_STEELS: Dict[str, Dict] = {
    "Q235": {
        "category": "普通碳素结构钢",
        "performance": "σs≥235MPa; σb≥370~500MPa; A≥26%",
        "advantages": "便宜、焊接简单、塑性好",
        "disadvantages": "强度一般，不能用于高载关键件",
        "application": "支架、底座、机架",
    },
    "Q355 (原Q345)": {
        "category": "低合金高强度结构钢",
        "performance": "σs≥355MPa; σb≥470~630MPa; A≥20-22%",
        "advantages": "价格适中、强度远高Q235、焊接性能良好",
        "disadvantages": "成本较高",
        "application": "称重机架、结构件、支撑件",
    },
    "45钢": {
        "category": "优质中碳钢",
        "performance": "σs≥355MPa; σb≥600MPa; A≥16%",
        "advantages": "机械通用零件，加工性好",
        "disadvantages": "淬透性一般",
        "application": "轴、销、套、齿轮、联轴器",
    },
}


# 合金结构钢
ALLOY_STEELS: Dict[str, Dict] = {
    "40Cr": {
        "category": "合金结构钢、调质钢",
        "performance": "σs≥785MPa; 调质σb≥980MPa",
        "advantages": "综合性好，性价比高",
        "disadvantages": "焊接性差",
        "application": "轴、齿轮、连杆，中载调质",
    },
    "20CrMnTi": {
        "category": "合金渗碳钢",
        "performance": "渗碳淬火后表面约HRC58-62",
        "advantages": "表硬心韧，齿轮常用",
        "disadvantages": "需要渗碳淬火",
        "application": "齿轮、花键轴、链轮、耐磨传动件",
    },
    "35CrMo": {
        "category": "铬钼合金结构钢",
        "performance": "σs≥835MPa; 调质σb≥980MPa; A≥12%",
        "advantages": "强度、韧性、耐冲击较好",
        "disadvantages": "成本高",
        "application": "高强螺栓、齿轮轴、疲劳件",
    },
    "42CrMo": {
        "category": "高强调质钢",
        "performance": "σs≥930MPa; 调质σb≥1080MPa; A≥12%",
        "advantages": "强度高，淬透性好，适合重载",
        "disadvantages": "成本昂贵，加工热处理要求高",
        "application": "重载轴、大扭矩件、关键连接件",
    },
}


# 弹簧钢与轴承钢
SPECIAL_STEELS: Dict[str, Dict] = {
    "65Mn": {
        "category": "弹簧钢",
        "performance": "淬透性较好，回火稳定性一般",
        "advantages": "价格便宜，淬透性较好",
        "disadvantages": "耐热性差",
        "application": "弹簧、发条、弹性件",
    },
    "GCr15": {
        "category": "轴承钢",
        "performance": "高碳铬钢，高硬度、高耐磨",
        "advantages": "高硬度、高耐磨、接触疲劳强度高",
        "disadvantages": "对白点敏感",
        "application": "轴承、滚珠、精密轴、套圈",
    },
    "SKD11 (Cr12MoV)": {
        "category": "冷作模具钢",
        "performance": "高耐磨、微变形",
        "advantages": "高耐磨、微变形、淬透性好",
        "disadvantages": "成本高",
        "application": "冲裁模、冷镦模、刀具、量规",
    },
    "SKD61 (H13)": {
        "category": "热作模具钢",
        "performance": "耐热性、热强性好",
        "advantages": "耐热疲劳、韧性好",
        "disadvantages": "成本高",
        "application": "压铸模、热挤压模、塑料模",
    },
}


# 不锈钢
STAINLESS_STEELS: Dict[str, Dict] = {
    "201不锈钢": {
        "category": "铬锰镍不锈钢",
        "performance": "耐腐蚀性一般，加工硬化大",
        "advantages": "价格便宜",
        "disadvantages": "易生锈，耐腐蚀性差",
        "application": "装饰件、室内一般件",
    },
    "304不锈钢": {
        "category": "奥氏体不锈钢",
        "performance": "耐腐蚀性好，无磁性",
        "advantages": "耐腐蚀性好、加工性好",
        "disadvantages": "强度一般",
        "application": "食品设备、医疗器械、一般耐腐蚀件",
    },
    "430不锈钢": {
        "category": "铁素体不锈钢",
        "performance": "有磁性，耐腐蚀性较好",
        "advantages": "有磁性、价格比304低",
        "disadvantages": "耐腐蚀性不如304",
        "application": "装饰件、餐具、室内耐腐蚀件",
    },
    "316L不锈钢": {
        "category": "超低碳奥氏体不锈钢",
        "performance": "耐酸碱、耐腐蚀更好",
        "advantages": "耐腐蚀性更好、耐酸碱",
        "disadvantages": "成本高",
        "application": "化工设备、医疗植入、海水环境",
    },
}


# 铝合金
ALUMINUM_ALLOYS: Dict[str, Dict] = {
    "1系 (纯铝)": {
        "category": "工业纯铝",
        "performance": "纯度高，导电导热好",
        "advantages": "导电导热好、耐腐蚀好",
        "disadvantages": "强度低",
        "application": "导电件、导热件、装饰品",
    },
    "2系 (铝铜)": {
        "category": "铝铜合金",
        "performance": "强度高，耐热性好",
        "advantages": "强度高、耐热",
        "disadvantages": "耐腐蚀性差",
        "application": "航空结构件、高载荷件",
    },
    "3系 (铝锰)": {
        "category": "铝锰合金",
        "performance": "防锈性能好",
        "advantages": "防锈好、成形性好",
        "disadvantages": "强度低",
        "application": "油箱、防锈钣金、钣金件",
    },
    "5系 (铝镁)": {
        "category": "铝镁合金",
        "performance": "强度中等，焊接性好",
        "advantages": "焊接性好、耐腐蚀性好",
        "disadvantages": "不能热处理强化",
        "application": "船舶、焊接结构、压力容器",
    },
    "6系 (铝镁硅)": {
        "category": "铝镁硅合金",
        "performance": "中等强度，挤压性好",
        "advantages": "挤压性好、耐腐蚀性好",
        "disadvantages": "强度中等",
        "application": "铝型材、框架、结构件",
    },
    "7系 (铝锌镁)": {
        "category": "超硬铝",
        "performance": "强度最高",
        "advantages": "强度最高",
        "disadvantages": "耐腐蚀性差、成本高",
        "application": "航空结构、高强件",
    },
}


def recommend_material(
    load_type: str = "一般",
    environment: str = "常温",
    cost_sensitive: bool = True,
) -> List[Dict]:
    """
    根据工况推荐材料

    Args:
        load_type: 载荷类型 (一般/重载/耐磨/耐蚀)
        environment: 环境 (常温/腐蚀/高温)
        cost_sensitive: 是否成本敏感
    """
    recommendations = []

    if load_type == "一般" and cost_sensitive:
        recommendations.append({"name": "Q235", **CARBON_STEELS["Q235"]})
        recommendations.append({"name": "45钢", **CARBON_STEELS["45钢"]})

    if load_type == "重载":
        recommendations.append({"name": "40Cr", **ALLOY_STEELS["40Cr"]})
        recommendations.append({"name": "42CrMo", **ALLOY_STEELS["42CrMo"]})

    if load_type == "耐磨":
        recommendations.append({"name": "GCr15", **SPECIAL_STEELS["GCr15"]})
        recommendations.append({"name": "20CrMnTi", **ALLOY_STEELS["20CrMnTi"]})

    if environment == "腐蚀":
        recommendations.append({"name": "304不锈钢", **STAINLESS_STEELS["304不锈钢"]})
        recommendations.append({"name": "316L不锈钢", **STAINLESS_STEELS["316L不锈钢"]})

    return recommendations
