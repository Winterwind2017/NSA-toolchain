"""
残余应力专家库

残余应力的来源、影响和控制方法。
"""

from dataclasses import dataclass
from typing import Dict, List


RESIDUAL_STRESS_BASICS: Dict[str, str] = {
    "什么是残余应力": "外力去除后，残留在工件内部的应力",
    "残余应力为什么重要": "影响零件的尺寸稳定性、疲劳强度、耐腐蚀性能",
    "残余应力从哪里来": "热处理、焊接、机械加工、铸造、锻造等过程都会产生",
}


RESIDUAL_STRESS_SOURCES: List[Dict] = [
    {
        "source": "热处理",
        "description": "淬火时表面和芯部冷却速度不同，产生组织应力和热应力",
        "effect": "拉应力可能导致淬火裂纹",
    },
    {
        "source": "焊接",
        "description": "焊接区域局部加热和冷却不均匀",
        "effect": "焊接变形、焊接裂纹",
    },
    {
        "source": "机械加工",
        "description": "切削力和切削热导致表面塑性变形",
        "effect": "表面残余应力影响尺寸稳定性",
    },
    {
        "source": "铸造/锻造",
        "description": "冷却收缩不均匀",
        "effect": "铸造裂纹、变形",
    },
]


RESIDUAL_STRESS_CONTROL: List[Dict] = [
    {
        "method": "去应力退火",
        "description": "加热到Ac1以下，保温后缓慢冷却",
        "application": "铸件、焊接件、粗加工后",
    },
    {
        "method": "时效处理",
        "description": "自然时效或人工时效",
        "application": "精密零件、机架",
    },
    {
        "method": "喷丸/喷砂",
        "description": "表面产生残余压应力",
        "application": "提高疲劳强度",
    },
    {
        "method": "合理安排工序",
        "description": "粗加工→去应力→精加工",
        "application": "精密零件加工",
    },
]


# 控制计划基础
CONTROL_PLAN_BASICS: Dict[str, str] = {
    "控制计划到底是什么": "对产品和过程进行控制的结构化文件",
    "控制计划管的三件事": "产品特性、过程参数、测量方法",
    "产品特性": "产品的尺寸、性能、外观等要求",
    "过程参数": "温度、压力、时间、速度等工艺参数",
    "测量方法": "用什么量具、什么方法测量",
    "频次与样本量": "多久测一次，每次测几个",
    "反应计划": "出了问题怎么办",
    "SPC的角色": "统计过程控制，监控过程波动",
    "与PFMEA的关系": "PFMEA识别风险，控制计划落实控制措施",
}
