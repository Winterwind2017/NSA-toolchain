"""
项目经理必备7个工具

6W2H、PDCA、SMART、SWOT、WBS、二八原则、时间管理。
"""

from dataclasses import dataclass
from typing import Dict, List


# 项目经理7个工具
PM_TOOLS: Dict[str, Dict] = {
    "6W2H": {
        "purpose": "把事情问明白",
        "items": {
            "Why": "为什么做？",
            "What": "做什么？",
            "Who": "谁来做？",
            "When": "什么时候做？",
            "Where": "在哪里做？",
            "Which": "哪个方案？",
            "How": "怎么做？",
            "How much": "花多少钱？",
        },
        "application": "项目立项、需求分析",
    },
    "PDCA": {
        "purpose": "边做边调整",
        "items": {
            "Plan": "计划",
            "Do": "执行",
            "Check": "检查",
            "Act": "处理",
        },
        "application": "持续改进、循环迭代",
    },
    "SMART": {
        "purpose": "目标别写成口号",
        "items": {
            "Specific": "具体的",
            "Measurable": "可测量的",
            "Achievable": "可实现的",
            "Relevant": "相关的",
            "Time-bound": "有时限的",
        },
        "application": "制定项目目标、KPI",
    },
    "SWOT": {
        "purpose": "先把局面看清楚",
        "items": {
            "Strengths": "优势",
            "Weaknesses": "劣势",
            "Opportunities": "机会",
            "Threats": "威胁",
        },
        "application": "项目分析、决策",
    },
    "WBS": {
        "purpose": "大项目拆小了才好管",
        "items": "工作分解结构，把大项目拆成小任务",
        "application": "项目分解、任务分配、进度管理",
    },
    "二八原则": {
        "purpose": "别平均用力",
        "items": "80%的成果来自20%的关键工作",
        "application": "优先级排序、资源分配",
    },
    "时间管理": {
        "purpose": "别天天被急事牵着走",
        "items": "重要紧急四象限",
        "application": "时间管理、优先级排序",
    },
}


# 项目推进逻辑
PROJECT_LOGIC: List[str] = [
    "1. 6W2H：把事情问明白",
    "2. SWOT：先把局面看清楚",
    "3. SMART：目标别写成口号",
    "4. WBS：大项目拆小了才好管",
    "5. 二八原则：别平均用力",
    "6. PDCA：边做边调整",
    "7. 时间管理：别天天被急事牵着走",
]
