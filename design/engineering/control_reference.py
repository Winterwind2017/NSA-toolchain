"""
电机控制与电气设计参考

常用电机控制接线、参数设置、电气设计要点。
"""

from dataclasses import dataclass
from typing import Dict, List


# 常用电机控制方式
MOTOR_CONTROL_TYPES: Dict[str, Dict] = {
    "接触器直接启动": {
        "power_range": "<15kW",
        "application": "小功率电机",
        "advantages": ["结构简单", "成本低", "维护方便"],
        "disadvantages": ["启动电流大", "对电网冲击大"],
    },
    "星三角启动": {
        "power_range": "15-75kW",
        "application": "中大功率电机",
        "advantages": ["启动电流小", "成本较低"],
        "disadvantages": ["启动转矩小", "需要6根线"],
    },
    "软启动器": {
        "power_range": "15-500kW",
        "application": "中大功率电机",
        "advantages": ["启动平滑", "可调启动时间"],
        "disadvantages": ["成本较高", "有谐波"],
    },
    "变频器": {
        "power_range": "0.4-500kW",
        "application": "需要调速的场合",
        "advantages": ["调速范围宽", "节能", "保护功能全"],
        "disadvantages": ["成本高", "有谐波"],
    },
    "伺服驱动器": {
        "power_range": "0.1-15kW",
        "application": "高精度定位场合",
        "advantages": ["精度高", "响应快", "可控性好"],
        "disadvantages": ["成本高", "调试复杂"],
    },
}

# 常用气动回路
PNEUMATIC_CIRCUITS: Dict[str, Dict] = {
    "单作用气缸回路": {
        "components": ["单作用气缸", "3/2电磁阀", "减压阀", "过滤器"],
        "application": "简单往复运动",
        "advantages": ["结构简单", "耗气量小"],
        "disadvantages": ["推力小", "行程短"],
    },
    "双作用气缸回路": {
        "components": ["双作用气缸", "5/2电磁阀", "减压阀", "过滤器", "油雾器"],
        "application": "一般往复运动",
        "advantages": ["推力大", "行程大"],
        "disadvantages": ["耗气量较大"],
    },
    "速度控制回路": {
        "components": ["气缸", "单向节流阀", "电磁阀"],
        "application": "需要调节速度的场合",
        "advantages": ["速度可调", "结构简单"],
        "disadvantages": ["速度受负载影响"],
    },
    "增压回路": {
        "components": ["增压器", "气缸", "电磁阀"],
        "application": "需要高压的场合",
        "advantages": ["输出压力高", "结构紧凑"],
        "disadvantages": ["耗气量大", "成本高"],
    },
    "真空回路": {
        "components": ["真空发生器", "真空吸盘", "过滤器", "压力开关"],
        "application": "吸附平整表面工件",
        "advantages": ["无接触损伤", "速度快"],
        "disadvantages": ["需要平整表面"],
    },
}

# 电气设计要点
ELECTRICAL_DESIGN_POINTS: List[str] = [
    "电源容量是否足够？",
    "断路器额定电流是否合适？",
    "电缆截面积是否足够？",
    "是否有接地保护？",
    "是否有过载保护？",
    "是否有短路保护？",
    "是否有漏电保护？",
    "走线槽是否足够？",
    "是否有散热考虑？",
    "是否有电磁兼容考虑？",
]


def get_motor_control_info(type: str) -> Dict:
    """获取电机控制方式信息"""
    return MOTOR_CONTROL_TYPES.get(type, {})


def get_pneumatic_circuit_info(type: str) -> Dict:
    """获取气动回路信息"""
    return PNEUMATIC_CIRCUITS.get(type, {})


def get_electrical_design_points() -> List[str]:
    """获取电气设计要点"""
    return ELECTRICAL_DESIGN_POINTS
