"""非标自动化工程审查、选型专家库与交付报告模块集（共 21 个纯 Python 模块）。

来源：Winterwind2017/Non-standard-automation-design (`cad_framework/`)
用法（在仓库根目录将 `design` 加入 `PYTHONPATH`）：
    from engineering import design_checker, bom_generator, report_generator
    from engineering import material_selection_expert, sensor_expert, standard_parts
"""

__all__ = [
    # 规范审查与公差链
    "design_checker",
    "checklist_tolerance",
    "tolerance_chain_expert",
    # 标准件 / 材料 / 工艺 / 传感器 / 机构 / 品牌选型库
    "standard_parts",
    "material_library",
    "material_selection_expert",
    "process_library",
    "sensor_library",
    "sensor_expert",
    "mechanism_library",
    "brand_comparison",
    "residual_stress_control",
    # 交付文档与计算→CAD 胶水层
    "bom_generator",
    "design_spec",
    "report_generator",
    "cad_integration",
    # 外围系统 / 质量 / 项目管理参考库
    "fixture_vision_robot",
    "conveyor_safety",
    "control_reference",
    "quality_tools",
    "pm_tools",
]
