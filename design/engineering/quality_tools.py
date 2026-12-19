"""
质量工具专家库

西格玛水平、Cpk、过程能力分析等。
"""

from dataclasses import dataclass
from typing import Dict, List


# 质量指标逻辑链
QUALITY_LOGIC_CHAIN: Dict[str, Dict] = {
    "σ (标准差)": {
        "看什么": "看波动",
        "描述": "描述过程的波动大小，σ越小，过程越稳定",
        "特点": "同样的规格，σ不同，结果完全不同",
    },
    "Z值": {
        "看什么": "看距离",
        "描述": "表示过程均值到最近规格限的距离（以σ为单位）",
        "特点": "Z越大，离规格限越远，越不容易超差",
    },
    "Cpk": {
        "看什么": "看能力",
        "描述": "综合考虑均值位置和过程波动，反映过程满足规格要求的能力",
        "特点": "Z（或Cpk）越大，过程能力越强",
    },
    "PPM / 良率": {
        "看什么": "看结果",
        "描述": "把过程表现转化为最终的不良水平",
        "特点": "Z（或Cpk）越大，PPM越低，良率越高",
    },
}


# 西格玛水平对照表
SIGMA_LEVEL_TABLE: Dict[int, Dict] = {
    1: {"ppm": 691500, "yield": 30.85, "description": "极低水平"},
    2: {"ppm": 308537, "yield": 69.15, "description": "低水平"},
    3: {"ppm": 66807, "yield": 93.32, "description": "一般水平"},
    4: {"ppm": 6210, "yield": 99.38, "description": "良好水平"},
    5: {"ppm": 233, "yield": 99.977, "description": "优秀水平"},
    6: {"ppm": 3.4, "yield": 99.99966, "description": "卓越水平"},
}


# Cpk 评价标准
CPK_STANDARDS: Dict[str, Dict] = {
    "Cpk < 1.0": {
        "level": "不足",
        "description": "过程能力不足，必须改进",
        "action": "立即采取措施，提高过程能力",
    },
    "1.0 ≤ Cpk < 1.33": {
        "level": "尚可",
        "description": "过程能力尚可，但不稳定",
        "action": "需要监控，持续改进",
    },
    "1.33 ≤ Cpk < 1.67": {
        "level": "充足",
        "description": "过程能力充足，稳定",
        "action": "正常监控即可",
    },
    "Cpk ≥ 1.67": {
        "level": "过剩",
        "description": "过程能力过剩，可考虑降低成本",
        "action": "可考虑放宽要求，降低成本",
    },
}


# 短期 vs 长期
SHORT_TERM_VS_LONG_TERM: Dict[str, str] = {
    "短期能力": "Cpk、短期Z值",
    "长期表现": "Ppk、长期Z值",
    "注意": "长期过程会有漂移，长期能力比短期低约1.5σ",
}


def calculate_cpk(
    mean: float,
    std: float,
    usl: float,
    lsl: float,
) -> Dict:
    """
    计算Cpk

    Args:
        mean: 过程均值
        std: 标准差
        usl: 上规格限
        lsl: 下规格限
    """
    cpu = (usl - mean) / (3 * std)
    cpl = (mean - lsl) / (3 * std)
    cpk = min(cpu, cpl)

    return {
        "cpu": cpu,
        "cpl": cpl,
        "cpk": cpk,
        "evaluation": "充足" if cpk >= 1.33 else "不足",
    }


def sigma_to_ppm(sigma_level: int) -> float:
    """西格玛水平转PPM"""
    return SIGMA_LEVEL_TABLE.get(sigma_level, {}).get("ppm", 0)
