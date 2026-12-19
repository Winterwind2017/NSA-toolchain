"""
夹具设计与视觉选型

常用夹具设计要点、机器视觉系统选型。
"""

from dataclasses import dataclass
from typing import Dict, List


# 常用夹具类型
FIXTURE_TYPES: Dict[str, Dict] = {
    "通用夹具": {
        "application": "小批量、多品种",
        "advantages": ["通用性强", "成本低", "调整方便"],
        "disadvantages": ["定位精度一般", "效率较低"],
    },
    "专用夹具": {
        "application": "大批量、单一品种",
        "advantages": ["定位精度高", "效率高", "操作简单"],
        "disadvantages": ["成本高", "通用性差"],
    },
    "气动夹具": {
        "application": "自动化生产",
        "advantages": ["夹紧快", "可自动化", "夹紧力可调"],
        "disadvantages": ["需要气源", "成本较高"],
    },
    "液压夹具": {
        "application": "大夹紧力场合",
        "advantages": ["夹紧力大", "夹紧平稳"],
        "disadvantages": ["成本高", "有泄漏风险"],
    },
    "真空夹具": {
        "application": "平整表面工件",
        "advantages": ["无损伤", "夹紧快", "适合薄片"],
        "disadvantages": ["需要平整表面", "有泄漏风险"],
    },
}

# 机器视觉系统选型
VISION_SYSTEMS: Dict[str, Dict] = {
    "智能相机": {
        "application": "简单检测、定位",
        "resolution": "100-500万像素",
        "speed": "快",
        "cost": "低",
        "advantages": ["集成度高", "成本低", "调试简单"],
        "disadvantages": ["功能有限", "灵活性差"],
    },
    "PC-based系统": {
        "application": "复杂检测、高精度",
        "resolution": "500-2000万像素",
        "speed": "中",
        "cost": "高",
        "advantages": ["功能强大", "灵活性高", "精度高"],
        "disadvantages": ["成本高", "调试复杂"],
    },
}

# 工业机器人选型
ROBOT_TYPES: Dict[str, Dict] = {
    "SCARA机器人": {
        "payload": "1-20kg",
        "reach": "300-1000mm",
        "repeatability": "±0.01-0.02mm",
        "application": "3C、轻工、装配",
        "advantages": ["速度快", "精度高", "结构紧凑"],
        "disadvantages": ["负载小", "工作范围小"],
    },
    "六轴机器人": {
        "payload": "3-500kg",
        "reach": "600-3000mm",
        "repeatability": "±0.02-0.1mm",
        "application": "通用工业、焊接、搬运",
        "advantages": ["自由度高", "灵活性好", "应用广泛"],
        "disadvantages": ["成本高", "速度一般"],
    },
    "协作机器人": {
        "payload": "3-20kg",
        "reach": "500-1800mm",
        "repeatability": "±0.02-0.05mm",
        "application": "人机协作、小批量生产",
        "advantages": ["安全", "部署快", "编程简单"],
        "disadvantages": ["速度慢", "负载小"],
    },
    "直角坐标机器人": {
        "payload": "10-200kg",
        "reach": "500-5000mm",
        "repeatability": "±0.05-0.1mm",
        "application": "大行程、搬运、点胶",
        "advantages": ["行程大", "刚性好", "成本低"],
        "disadvantages": ["灵活性差", "占地大"],
    },
}


def get_fixture_info(type: str) -> Dict:
    """获取夹具类型信息"""
    return FIXTURE_TYPES.get(type, {})


def get_vision_info(type: str) -> Dict:
    """获取视觉系统信息"""
    return VISION_SYSTEMS.get(type, {})


def get_robot_info(type: str) -> Dict:
    """获取机器人类型信息"""
    return ROBOT_TYPES.get(type, {})
