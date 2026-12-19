"""
CAD 与设计计算集成模块

功能：
1. 设计计算 → CAD 建模联动
2. 常用标准件参数化建模
3. BOM 自动提取
4. 自动设计校核
5. 设计报告自动生成
6. 跨软件模型转换
"""

import os
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any

try:
    from ..design_calc.common import CalcResult, ReportGenerator
except ImportError:
    from design_calc.common import CalcResult, ReportGenerator


# ═══════════════════════════════════════════════════════════
#  1. 常用标准件参数化建模
# ═══════════════════════════════════════════════════════════

@dataclass
class StandardPartSpec:
    """标准件规格参数"""
    part_type: str
    name: str
    parameters: Dict[str, float] = field(default_factory=dict)
    description: str = ""


class StandardPartLibrary:
    """常用标准件参数化建模库"""
    
    # 常用气缸规格 (SC系列标准气缸)
    CYLINDER_SPECS = {
        "SC32x50": {"bore": 32, "stroke": 50, "mount_height": 20, "rod_dia": 12},
        "SC40x100": {"bore": 40, "stroke": 100, "mount_height": 24, "rod_dia": 16},
        "SC50x100": {"bore": 50, "stroke": 100, "mount_height": 30, "rod_dia": 20},
        "SC63x150": {"bore": 63, "stroke": 150, "mount_height": 37, "rod_dia": 20},
        "SC80x200": {"bore": 80, "stroke": 200, "mount_height": 46, "rod_dia": 25},
    }
    
    # 直线导轨规格 (HG系列)
    GUIDE_SPECS = {
        "HG15": {"width": 34, "height": 24, "block_length": 60, "block_width": 47},
        "HG20": {"width": 44, "height": 30, "block_length": 70, "block_width": 63},
        "HG25": {"width": 48, "height": 40, "block_length": 86, "block_width": 70},
        "HG30": {"width": 60, "height": 45, "block_length": 96, "block_width": 90},
    }
    
    # 滚珠丝杆规格
    BALLSCREW_SPECS = {
        "1605": {"outer_dia": 16, "lead": 5, "nut_length": 40, "nut_dia": 28},
        "2005": {"outer_dia": 20, "lead": 5, "nut_length": 48, "nut_dia": 36},
        "2510": {"outer_dia": 25, "lead": 10, "nut_length": 60, "nut_dia": 40},
    }
    
    # 伺服电机规格 (法兰型)
    SERVO_SPECS = {
        "100W": {"flange": 40, "body_length": 60, "shaft_dia": 8, "torque_nm": 0.32},
        "200W": {"flange": 60, "body_length": 75, "shaft_dia": 14, "torque_nm": 0.64},
        "400W": {"flange": 60, "body_length": 95, "shaft_dia": 14, "torque_nm": 1.27},
        "750W": {"flange": 80, "body_length": 110, "shaft_dia": 19, "torque_nm": 2.39},
    }
    
    @classmethod
    def get_cylinder_spec(cls, spec_name: str) -> Optional[Dict[str, float]]:
        """获取气缸规格"""
        return cls.CYLINDER_SPECS.get(spec_name)
    
    @classmethod
    def get_guide_spec(cls, spec_name: str) -> Optional[Dict[str, float]]:
        """获取导轨规格"""
        return cls.GUIDE_SPECS.get(spec_name)
    
    @classmethod
    def get_ballscrew_spec(cls, spec_name: str) -> Optional[Dict[str, float]]:
        """获取丝杆规格"""
        return cls.BALLSCREW_SPECS.get(spec_name)
    
    @classmethod
    def get_servo_spec(cls, spec_name: str) -> Optional[Dict[str, float]]:
        """获取伺服电机规格"""
        return cls.SERVO_SPECS.get(spec_name)
    
    @classmethod
    def list_all_parts(cls) -> List[str]:
        """列出所有标准件规格"""
        all_parts = []
        all_parts.extend([f"气缸: {k}" for k in cls.CYLINDER_SPECS.keys()])
        all_parts.extend([f"导轨: {k}" for k in cls.GUIDE_SPECS.keys()])
        all_parts.extend([f"丝杆: {k}" for k in cls.BALLSCREW_SPECS.keys()])
        all_parts.extend([f"伺服: {k}" for k in cls.SERVO_SPECS.keys()])
        return all_parts


# ═══════════════════════════════════════════════════════════
#  2. BOM 数据结构与生成
# ═══════════════════════════════════════════════════════════

@dataclass
class BOMItem:
    """BOM 条目"""
    item_no: int
    part_name: str
    part_type: str
    specification: str
    quantity: int
    unit: str = "个"
    material: str = ""
    manufacturer: str = ""
    unit_price: float = 0.0
    remark: str = ""


class BOMGenerator:
    """BOM 生成器"""
    
    @staticmethod
    def generate_from_parts(parts: List[Dict[str, Any]]) -> List[BOMItem]:
        """
        从零件列表生成 BOM
        
        Args:
            parts: 零件列表，每个包含 name, type, spec, qty 等
        
        Returns:
            BOMItem 列表
        """
        bom = []
        for i, part in enumerate(parts):
            item = BOMItem(
                item_no=i + 1,
                part_name=part.get("name", ""),
                part_type=part.get("type", "标准件"),
                specification=part.get("spec", ""),
                quantity=part.get("qty", 1),
                unit=part.get("unit", "个"),
                material=part.get("material", ""),
                manufacturer=part.get("manufacturer", ""),
                unit_price=part.get("unit_price", 0.0),
                remark=part.get("remark", ""),
            )
            bom.append(item)
        return bom
    
    @staticmethod
    def to_markdown(bom: List[BOMItem], title: str = "物料清单 (BOM)") -> str:
        """生成 Markdown 格式的 BOM"""
        md = [f"## {title}\n"]
        md.append("| 序号 | 名称 | 类型 | 规格 | 数量 | 单位 | 材料 | 品牌 | 单价 | 备注 |")
        md.append("|------|------|------|------|------|------|------|------|------|------|")
        
        total_price = 0.0
        for item in bom:
            line_total = item.unit_price * item.quantity
            total_price += line_total
            md.append(
                f"| {item.item_no} | {item.part_name} | {item.part_type} | "
                f"{item.specification} | {item.quantity} | {item.unit} | "
                f"{item.material} | {item.manufacturer} | "
                f"{item.unit_price:.2f} | {item.remark} |"
            )
        
        md.append(f"\n**总计**: {total_price:.2f} 元")
        
        return "\n".join(md)


# ═══════════════════════════════════════════════════════════
#  3. 设计校核报告
# ═══════════════════════════════════════════════════════════

@dataclass
class DesignCheckItem:
    """设计校核条目"""
    check_name: str
    required_value: float
    actual_value: float
    unit: str
    passed: bool
    margin_percent: float
    remark: str = ""


class DesignCheckGenerator:
    """设计校核生成器"""
    
    @staticmethod
    def check(name: str, required: float, actual: float, 
              unit: str = "", margin: float = 0.0) -> DesignCheckItem:
        """
        生成一个校核条目
        
        Args:
            name: 校核项名称
            required: 要求值
            actual: 实际值
            unit: 单位
            margin: 允许偏差 (%)
        
        Returns:
            DesignCheckItem
        """
        if required == 0:
            passed = True
            margin_percent = 100.0
        else:
            margin_percent = (actual - required) / required * 100
            passed = abs(margin_percent) <= margin if margin > 0 else actual >= required
        
        return DesignCheckItem(
            check_name=name,
            required_value=required,
            actual_value=actual,
            unit=unit,
            passed=passed,
            margin_percent=margin_percent,
        )
    
    @staticmethod
    def to_markdown(checks: List[DesignCheckItem], 
                    title: str = "设计校核报告") -> str:
        """生成 Markdown 格式的校核报告"""
        md = [f"## {title}\n"]
        md.append("| 校核项目 | 要求值 | 实际值 | 单位 | 余量 | 结果 |")
        md.append("|---------|--------|--------|------|------|------|")
        
        passed_count = 0
        for check in checks:
            status = "✅ 通过" if check.passed else "❌ 不通过"
            if check.passed:
                passed_count += 1
            md.append(
                f"| {check.check_name} | {check.required_value:.4g} | "
                f"{check.actual_value:.4g} | {check.unit} | "
                f"{check.margin_percent:+.1f}% | {status} |"
            )
        
        md.append(f"\n**通过率**: {passed_count}/{len(checks)} "
                  f"({passed_count/len(checks)*100:.1f}%)" if checks else "")
        
        return "\n".join(md)


# ═══════════════════════════════════════════════════════════
#  4. 设计计算 → CAD 建模联动
# ═══════════════════════════════════════════════════════════

@dataclass
class ModelParameters:
    """模型参数"""
    length: float = 0.0
    width: float = 0.0
    height: float = 0.0
    hole_dia: float = 0.0
    hole_spacing_x: float = 0.0
    hole_spacing_y: float = 0.0
    thickness: float = 0.0
    material: str = "6061铝"


class DesignToCADLink:
    """设计计算 → CAD 建模联动"""
    
    @staticmethod
    def bracket_from_calculation(
        load_kg: float,
        span_mm: float,
        material: str = "6061铝",
        safety_factor: float = 3.0,
    ) -> ModelParameters:
        """
        根据载荷计算支架尺寸
        
        Args:
            load_kg: 载荷 kg
            span_mm: 跨距 mm
            material: 材料
            safety_factor: 安全系数
        
        Returns:
            ModelParameters
        """
        g = 9.81
        F = load_kg * g
        
        # 材料许用应力
        allowable_stress = {
            "6061铝": 100,  # MPa
            "45钢": 200,
            "Q235钢": 120,
        }.get(material, 100)
        
        # 简化计算：弯曲强度估算厚度
        # σ = M*y/I, 假设矩形截面
        # M = F * L / 4 (简支梁中点受载)
        M = F * span_mm / 4  # N·mm
        
        # 估算所需截面系数
        # W = M / σ_allow
        W = M / (allowable_stress / safety_factor)  # mm³
        
        # 假设宽度 = 100mm
        width = 100.0
        # W = b*h²/6 => h = sqrt(6*W/b)
        thickness = math.sqrt(6 * W / width)
        
        # 圆整
        thickness = math.ceil(thickness / 5) * 5  # 圆整到5mm
        
        return ModelParameters(
            length=span_mm + 20,
            width=width,
            height=thickness,
            thickness=thickness,
            material=material,
            hole_dia=8.0,
            hole_spacing_x=span_mm / 2,
            hole_spacing_y=width / 2 - 10,
        )
    
    @staticmethod
    def guide_mount_from_calculation(
        load_kg: float,
        guide_spec: str = "HG20",
    ) -> ModelParameters:
        """
        根据导轨规格计算安装板尺寸
        
        Args:
            load_kg: 负载质量
            guide_spec: 导轨规格
        
        Returns:
            ModelParameters
        """
        spec = StandardPartLibrary.get_guide_spec(guide_spec)
        if not spec:
            spec = StandardPartLibrary.get_guide_spec("HG20")
        
        return ModelParameters(
            length=200,
            width=spec["width"] + 20,
            height=10,
            thickness=10,
            material="6061铝",
            hole_dia=6.0,
            hole_spacing_x=100,
            hole_spacing_y=spec["width"] / 2,
        )


# ═══════════════════════════════════════════════════════════
#  5. 跨软件模型参数统一
# ═══════════════════════════════════════════════════════════

@dataclass
class UnifiedModelParams:
    """跨软件统一模型参数"""
    part_name: str
    length: float = 0.0
    width: float = 0.0
    height: float = 0.0
    material: str = ""
    mass_kg: float = 0.0
    volume_mm3: float = 0.0
    face_count: int = 0
    edge_count: int = 0


class CrossCADConverter:
    """跨软件模型参数转换"""
    
    @staticmethod
    def nx_params_to_unified(nx_data: Dict[str, Any]) -> UnifiedModelParams:
        """NX 参数转统一格式"""
        return UnifiedModelParams(
            part_name=nx_data.get("name", ""),
            length=nx_data.get("length", 0),
            width=nx_data.get("width", 0),
            height=nx_data.get("height", 0),
            material=nx_data.get("material", ""),
            mass_kg=nx_data.get("mass", 0),
            volume_mm3=nx_data.get("volume", 0),
        )
    
    @staticmethod
    def sw_params_to_unified(sw_data: Dict[str, Any]) -> UnifiedModelParams:
        """SolidWorks 参数转统一格式"""
        return UnifiedModelParams(
            part_name=sw_data.get("name", ""),
            length=sw_data.get("length", 0),
            width=sw_data.get("width", 0),
            height=sw_data.get("height", 0),
            material=sw_data.get("material", ""),
            mass_kg=sw_data.get("mass", 0),
            volume_mm3=sw_data.get("volume", 0),
        )
    
    @staticmethod
    def compare_models(model1: UnifiedModelParams, 
                       model2: UnifiedModelParams) -> Dict[str, float]:
        """对比两个模型的参数差异"""
        return {
            "length_diff": abs(model1.length - model2.length),
            "width_diff": abs(model1.width - model2.width),
            "height_diff": abs(model1.height - model2.height),
            "mass_diff_pct": abs(model1.mass_kg - model2.mass_kg) / model2.mass_kg * 100 
                             if model2.mass_kg > 0 else 0,
        }


# ═══════════════════════════════════════════════════════════
#  6. 综合设计报告生成
# ═══════════════════════════════════════════════════════════

class ComprehensiveDesignReport:
    """综合设计报告生成器"""
    
    @staticmethod
    def generate(
        project_name: str,
        design_calc_results: Dict[str, Any],
        bom_items: List[BOMItem],
        check_items: List[DesignCheckItem],
        author: str = "",
    ) -> str:
        """
        生成综合设计报告
        
        Args:
            project_name: 项目名称
            design_calc_results: 设计计算结果
            bom_items: BOM 清单
            check_items: 设计校核项
            author: 作者
        
        Returns:
            Markdown 格式报告
        """
        sections = [
            ("设计计算结果", "\n".join([f"- {k}: {v}" for k, v in design_calc_results.items()])),
            ("物料清单 (BOM)", BOMGenerator.to_markdown(bom_items)),
            ("设计校核", DesignCheckGenerator.to_markdown(check_items)),
        ]
        
        return ReportGenerator.generate(
            title=f"{project_name} - 设计计算报告",
            project=project_name,
            author=author,
            sections=sections,
        )
