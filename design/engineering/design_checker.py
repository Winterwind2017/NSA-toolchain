"""
设计规范检查

自动检查设计是否符合常用规范。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class CheckResult:
    """检查结果"""
    item: str
    passed: bool
    message: str
    suggestion: str = ""


class DesignChecker:
    """设计规范检查器"""

    @staticmethod
    def check_bolt_design(
        bolt_size: str,
        load_kn: float,
        safety_factor: float = 1.5,
    ) -> CheckResult:
        """检查螺栓设计"""
        # 常用螺栓抗拉强度 (8.8级)
        bolt_tensile = {
            "M3": 5.0,
            "M4": 8.7,
            "M5": 13.0,
            "M6": 18.0,
            "M8": 32.0,
            "M10": 52.0,
            "M12": 75.0,
            "M16": 130.0,
            "M20": 200.0,
        }

        tensile = bolt_tensile.get(bolt_size, 0)
        required = load_kn * safety_factor

        passed = tensile >= required
        message = f"螺栓 {bolt_size} 抗拉 {tensile:.1f} kN, 要求 {required:.1f} kN"

        suggestion = ""
        if not passed:
            suggestion = f"建议选用更大螺栓，如 M{int(bolt_size[1:]) + 2}"

        return CheckResult(
            item=f"螺栓 {bolt_size} 强度校核",
            passed=passed,
            message=message,
            suggestion=suggestion,
        )

    @staticmethod
    def check_bearing_life(
        life_hours: float,
        required_hours: float = 20000,
    ) -> CheckResult:
        """检查轴承寿命"""
        passed = life_hours >= required_hours
        message = f"轴承寿命 {life_hours:.0f} 小时, 要求 {required_hours} 小时"

        suggestion = ""
        if not passed:
            suggestion = "建议选用更大载荷的轴承"

        return CheckResult(
            item="轴承寿命校核",
            passed=passed,
            message=message,
            suggestion=suggestion,
        )

    @staticmethod
    def check_cycle_time(
        cycle_time_s: float,
        target_uph: int,
    ) -> CheckResult:
        """检查节拍是否满足要求"""
        required_ct = 3600 / target_uph
        passed = cycle_time_s <= required_ct

        message = (
            f"实际节拍 {cycle_time_s:.1f}s = {3600/cycle_time_s:.0f} UPH, "
            f"目标 {target_uph} UPH = {required_ct:.1f}s"
        )

        suggestion = ""
        if not passed:
            suggestion = "建议优化动作流程，减少并行操作时间"

        return CheckResult(
            item="节拍校核",
            passed=passed,
            message=message,
            suggestion=suggestion,
        )

    @staticmethod
    def check_aluminum_profile(
        profile_size: str,
        load_kg: float,
        span_mm: float,
    ) -> CheckResult:
        """检查铝型材选型"""
        # 简化: 4040 型材在 500mm 跨度下承重约 50kg
        profile_capacity = {
            "2020": 10,
            "3030": 25,
            "4040": 50,
            "4080": 100,
            "8080": 200,
        }

        capacity = profile_capacity.get(profile_size, 50)
        # 跨度修正
        span_factor = (500 / span_mm) ** 2
        actual_capacity = capacity * span_factor

        passed = actual_capacity >= load_kg
        message = f"{profile_size} 型材在 {span_mm}mm 跨度下承重约 {actual_capacity:.1f} kg, 实际 {load_kg} kg"

        suggestion = ""
        if not passed:
            suggestion = f"建议选用更大型材，如 4080 或 8080"

        return CheckResult(
            item=f"铝型材 {profile_size} 承重校核",
            passed=passed,
            message=message,
            suggestion=suggestion,
        )

    @staticmethod
    def check_safety(
        has_emergency_stop: bool = True,
        has_safety_gate: bool = True,
        has_light_curtain: bool = False,
    ) -> List[CheckResult]:
        """安全设计检查"""
        results = []

        # 急停按钮
        results.append(CheckResult(
            item="急停按钮",
            passed=has_emergency_stop,
            message="已配置急停按钮" if has_emergency_stop else "未配置急停按钮",
            suggestion="所有设备必须配置急停按钮",
        ))

        # 安全门
        results.append(CheckResult(
            item="安全门开关",
            passed=has_safety_gate,
            message="已配置安全门开关" if has_safety_gate else "未配置安全门开关",
            suggestion="有运动部件的设备必须配置安全门开关",
        ))

        # 安全光幕
        if not has_light_curtain:
            results.append(CheckResult(
                item="安全光幕",
                passed=True,
                message="未配置安全光幕",
                suggestion="人员可接触的危险区域建议配置安全光幕",
            ))

        return results

    @classmethod
    def run_full_check(
        cls,
        bolt_size: str = "M8",
        load_kn: float = 20.0,
        cycle_time_s: float = 3.0,
        target_uph: int = 1200,
        profile_size: str = "4040",
        load_kg: float = 30.0,
        span_mm: float = 500.0,
    ) -> List[CheckResult]:
        """运行完整设计检查"""
        results = []

        results.append(cls.check_bolt_design(bolt_size, load_kn))
        results.append(cls.check_cycle_time(cycle_time_s, target_uph))
        results.append(cls.check_aluminum_profile(profile_size, load_kg, span_mm))
        results.extend(cls.check_safety())

        return results
