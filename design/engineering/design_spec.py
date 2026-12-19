"""
设计说明书模板

标准非标设备设计说明书模板。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class DesignSpec:
    """设计说明书"""
    project_name: str = ""
    project_no: str = ""
    design_date: str = ""
    designer: str = ""

    # 1. 项目概述
    background: str = ""
    requirements: str = ""
    design_goals: str = ""

    # 2. 技术参数
    work_piece: str = ""
    cycle_time_s: float = 0.0
    uph: int = 0
    accuracy_mm: float = 0.0
    footprint: str = ""
    power_requirement: str = ""

    # 3. 方案设计
    scheme_overview: str = ""
    workflow: List[str] = field(default_factory=list)
    key_mechanisms: List[str] = field(default_factory=list)

    # 4. 主要部件选型
    motor_selection: str = ""
    actuator_selection: str = ""
    drive_selection: str = ""
    sensor_selection: str = ""

    # 5. 结构设计
    frame_design: str = ""
    material_selection: str = ""
    weight_kg: float = 0.0

    # 6. 电气控制
    plc_model: str = ""
    hmi_model: str = ""
    electrical_architecture: str = ""

    # 7. 安全设计
    safety_features: List[str] = field(default_factory=list)

    # 8. 成本估算
    total_cost: float = 0.0

    def generate_markdown(self) -> str:
        """生成 Markdown 格式说明书"""
        lines = [
            f"# {self.project_name} 设计说明书",
            "",
            f"**项目编号:** {self.project_no}",
            f"**设计日期:** {self.design_date}",
            f"**设计人员:** {self.designer}",
            "",
            "---",
            "",
            "## 1. 项目概述",
            "",
            "### 1.1 项目背景",
            self.background,
            "",
            "### 1.2 设计要求",
            self.requirements,
            "",
            "### 1.3 设计目标",
            self.design_goals,
            "",
            "---",
            "",
            "## 2. 技术参数",
            "",
            f"| 参数 | 值 |",
            f"|------|-----|",
            f"| 工件 | {self.work_piece} |",
            f"| 节拍 | {self.cycle_time_s} s |",
            f"| UPH | {self.uph} |",
            f"| 定位精度 | ±{self.accuracy_mm} mm |",
            f"| 设备占地 | {self.footprint} |",
            f"| 电源要求 | {self.power_requirement} |",
            "",
            "---",
            "",
            "## 3. 方案设计",
            "",
            "### 3.1 方案概述",
            self.scheme_overview,
            "",
            "### 3.2 工作流程",
        ]

        for i, step in enumerate(self.workflow, 1):
            lines.append(f"{i}. {step}")

        lines.extend([
            "",
            "### 3.3 关键机构",
        ])

        for mechanism in self.key_mechanisms:
            lines.append(f"- {mechanism}")

        lines.extend([
            "",
            "---",
            "",
            "## 4. 主要部件选型",
            "",
            "### 4.1 驱动系统",
            self.motor_selection,
            "",
            "### 4.2 执行机构",
            self.actuator_selection,
            "",
            "### 4.3 传动系统",
            self.drive_selection,
            "",
            "### 4.4 传感器",
            self.sensor_selection,
            "",
            "---",
            "",
            "## 5. 结构设计",
            "",
            "### 5.1 机架设计",
            self.frame_design,
            "",
            "### 5.2 材料选择",
            self.material_selection,
            "",
            f"**设备总重:** {self.weight_kg:.0f} kg",
            "",
            "---",
            "",
            "## 6. 电气控制",
            "",
            f"**PLC:** {self.plc_model}",
            f"**HMI:** {self.hmi_model}",
            "",
            self.electrical_architecture,
            "",
            "---",
            "",
            "## 7. 安全设计",
            "",
        ])

        for safety in self.safety_features:
            lines.append(f"- {safety}")

        lines.extend([
            "",
            "---",
            "",
            "## 8. 成本估算",
            "",
            f"**项目总预算:** {self.total_cost:.0f} 元",
            "",
        ])

        return "\n".join(lines)


def create_sample_spec() -> DesignSpec:
    """创建示例说明书"""
    spec = DesignSpec()
    spec.project_name = "自动贴标机"
    spec.project_no = "NSTD-2026-001"
    spec.design_date = "2026-09-18"
    spec.designer = "俞程锦"

    spec.background = "客户需要为产品自动贴标，提高生产效率。"
    spec.requirements = "贴标精度 ±0.5mm，节拍 2s/件。"
    spec.design_goals = "实现自动上料、贴标、下料全流程自动化。"

    spec.work_piece = "50×50mm 方形产品"
    spec.cycle_time_s = 2.0
    spec.uph = 1800
    spec.accuracy_mm = 0.5
    spec.footprint = "1200×800mm"
    spec.power_requirement = "AC220V / 50Hz"

    spec.scheme_overview = "采用转盘式结构，4个工位同步工作。"
    spec.workflow = [
        "人工上料到定位工装",
        "转盘旋转到贴标工位",
        "贴标机构下降贴标",
        "转盘旋转到下料工位",
        "机械手取料下料",
    ]
    spec.key_mechanisms = [
        "凸轮分割器驱动转盘",
        "伺服控制贴标头",
        "真空吸盘取料",
    ]

    spec.motor_selection = "松下 400W 伺服电机"
    spec.actuator_selection = "SMC 气缸 φ20×50"
    spec.drive_selection = "凸轮分割器 RU60"
    spec.sensor_selection = "欧姆龙 E3Z-D61 光电传感器"

    spec.frame_design = "4040 铝型材机架，底部焊接钢板底座。"
    spec.material_selection = "机架: 6061铝合金; 安装板: 6061-T6"
    spec.weight_kg = 150.0

    spec.plc_model = "西门子 S7-200 SMART"
    spec.hmi_model = "威纶通 7寸触摸屏"
    spec.electrical_architecture = "PLC + HMI + 伺服 + 传感器"

    spec.safety_features = [
        "安全门开关",
        "急停按钮",
        "安全光幕",
    ]

    spec.total_cost = 35000.0

    return spec
