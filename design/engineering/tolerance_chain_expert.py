"""
公差链分析专家库

基于行业实战经验的公差链分析方法。
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass
class ToleranceChain:
    """公差链"""
    closed_ring: float  # 封闭环基本尺寸
    increase_rings: List[float]  # 增环列表
    decrease_rings: List[float]  # 减环列表
    closed_tolerance: float  # 封闭环公差


# 公差链分析6步法
TOLERANCE_CHAIN_STEPS: List[Dict] = [
    {
        "step": 1,
        "name": "确定功能要求",
        "description": "先明确最终要控制哪个尺寸",
        "key_point": "从装配功能出发，明确控制目标",
    },
    {
        "step": 2,
        "name": "确定封闭环",
        "description": "把最终需要保证的尺寸确定为A0",
        "key_point": "A0是尺寸链的封闭环",
    },
    {
        "step": 3,
        "name": "寻找组成环",
        "description": "找到所有会直接影响A0的尺寸",
        "key_point": "一个都不能漏",
    },
    {
        "step": 4,
        "name": "判断增环和减环",
        "description": "同向变化是增环，反向变化是减环",
        "key_point": "看尺寸变化对A0的影响方向",
    },
    {
        "step": 5,
        "name": "建立尺寸链关系",
        "description": "封到所 = 增环之和 - 减环之和",
        "key_point": "A0 = ΣA增 - ΣA减",
    },
    {
        "step": 6,
        "name": "计算极值并和要求比较",
        "description": "判断最终装配是否存在超差风险",
        "key_point": "与装配要求对比，评估风险",
    },
]


# 三个核心公式
CORE_FORMULAS: Dict[str, str] = {
    "增环减环判断": "同向变化是增环，反向变化是减环。尺寸的变化方向决定它对封闭环的影响",
    "基本尺寸公式": "封闭环基本尺寸 = 增环之和 - 减环之和\nA0 = ΣA增 - ΣA减",
    "公差公式": "极值法下，封闭环公差 = 所有组成环公差之和\nTA0 = ΣTAi",
}


# 优化方向
OPTIMIZATION_DIRECTIONS: List[Dict] = [
    {
        "direction": "哪个组成环贡献的公差最大",
        "method": "找到主要矛盾，优先解决",
    },
    {
        "direction": "哪个尺寸有条件收紧",
        "method": "从工艺、成本、供应商能力等综合评估",
    },
    {
        "direction": "尺寸基准和标注方式能否优化",
        "method": "合理选择基准，改进标注，减少不必要的公差累积",
    },
    {
        "direction": "装配结构本身有没有改进空间",
        "method": "例如：调整结构、增加定位、改变装配顺序等",
    },
]


def calculate_tolerance_chain(
    increase_rings: List[Tuple[float, float]],
    decrease_rings: List[Tuple[float, float]],
) -> Dict:
    """
    计算公差链（极值法）

    Args:
        increase_rings: 增环列表，每个元素是 (基本尺寸, 公差)
        decrease_rings: 减环列表，每个元素是 (基本尺寸, 公差)

    Returns:
        封闭环计算结果
    """
    # 基本尺寸
    closed_basic = sum(r[0] for r in increase_rings) - sum(r[0] for r in decrease_rings)

    # 公差（极值法：所有组成环公差之和）
    closed_tolerance = sum(r[1] for r in increase_rings) + sum(r[1] for r in decrease_rings)

    # 上下偏差
    upper_dev = sum(r[1] / 2 for r in increase_rings) + sum(r[1] / 2 for r in decrease_rings)
    lower_dev = -upper_dev

    return {
        "closed_basic": closed_basic,
        "closed_tolerance": closed_tolerance,
        "upper_deviation": upper_dev,
        "lower_deviation": lower_dev,
        "max_size": closed_basic + upper_dev,
        "min_size": closed_basic + lower_dev,
    }
