"""
传感器选型库

常用光电/接近/压力/温度传感器选型参考。
"""

from dataclasses import dataclass
from typing import Dict, List


# 常用光电传感器
PHOTO_SENSORS: Dict[str, Dict] = {
    "漫反射式": {
        "detection_distance": "10-100cm",
        "application": "有无检测、透明体检测",
        "advantages": ["安装方便", "成本低"],
        "disadvantages": ["受颜色/反光影响大"],
    },
    "镜反射式": {
        "detection_distance": "0.1-5m",
        "application": "有无检测、定位",
        "advantages": ["检测距离远", "不受颜色影响"],
        "disadvantages": ["需要反射板"],
    },
    "对射式": {
        "detection_distance": "0.1-20m",
        "application": "有无检测、计数",
        "advantages": ["检测距离最远", "最可靠"],
        "disadvantages": ["需要成对安装", "成本较高"],
    },
    "光纤式": {
        "detection_distance": "1-100cm",
        "application": "狭小空间、微小物体检测",
        "advantages": ["体积小", "耐高温"],
        "disadvantages": ["成本高", "需要光纤放大器"],
    },
}

# 常用接近传感器
PROXIMITY_SENSORS: Dict[str, Dict] = {
    "电感式": {
        "detection_distance": "1-15mm",
        "detection_object": "金属",
        "application": "金属检测、定位",
        "advantages": ["无接触", "寿命长"],
        "disadvantages": ["只能检测金属"],
    },
    "电容式": {
        "detection_distance": "1-20mm",
        "detection_object": "金属/非金属/液体",
        "application": "液位检测、物料检测",
        "advantages": ["可检测非金属"],
        "disadvantages": ["受环境影响大"],
    },
    "磁性开关": {
        "detection_distance": "5-20mm",
        "detection_object": "磁性物体",
        "application": "气缸位置检测",
        "advantages": ["安装方便", "成本低"],
        "disadvantages": ["只能检测磁性物体"],
    },
}

# 常用压力传感器
PRESSURE_SENSORS: Dict[str, Dict] = {
    "机械式压力表": {
        "range": "0-10MPa",
        "accuracy": "1.6级",
        "application": "现场指示",
        "advantages": ["成本低", "无需电源"],
        "disadvantages": ["无输出", "不能远传"],
    },
    "压力开关": {
        "range": "0-10MPa",
        "accuracy": "±1%",
        "application": "压力上下限报警",
        "advantages": ["开关输出", "成本低"],
        "disadvantages": ["精度一般"],
    },
    "压力变送器": {
        "range": "0-100MPa",
        "accuracy": "±0.5%",
        "application": "压力连续测量",
        "advantages": ["精度高", "4-20mA输出"],
        "disadvantages": ["成本较高"],
    },
}

# 常用温度传感器
TEMPERATURE_SENSORS: Dict[str, Dict] = {
    "PT100铂电阻": {
        "range": "-200~600℃",
        "accuracy": "±0.1-0.5℃",
        "application": "中低温测量",
        "advantages": ["精度高", "稳定性好"],
        "disadvantages": ["成本较高"],
    },
    "K型热电偶": {
        "range": "-200~1300℃",
        "accuracy": "±0.5-1.5℃",
        "application": "高温测量",
        "advantages": ["测量范围广", "响应快"],
        "disadvantages": ["需要冷端补偿"],
    },
    "热敏电阻": {
        "range": "-50~150℃",
        "accuracy": "±0.5-1℃",
        "application": "常温测量",
        "advantages": ["成本低", "灵敏度高"],
        "disadvantages": ["范围小", "非线性"],
    },
}


def get_photo_sensor_info(type: str) -> Dict:
    """获取光电传感器信息"""
    return PHOTO_SENSORS.get(type, {})


def get_proximity_sensor_info(type: str) -> Dict:
    """获取接近传感器信息"""
    return PROXIMITY_SENSORS.get(type, {})


def get_pressure_sensor_info(type: str) -> Dict:
    """获取压力传感器信息"""
    return PRESSURE_SENSORS.get(type, {})


def get_temperature_sensor_info(type: str) -> Dict:
    """获取温度传感器信息"""
    return TEMPERATURE_SENSORS.get(type, {})
