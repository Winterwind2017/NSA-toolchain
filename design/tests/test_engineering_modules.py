"""离线导入与功能冒烟测试：校验 design/engineering 下全部 21 个模块。"""

import importlib

import engineering


def test_all_21_engineering_modules_importable():
    assert len(engineering.__all__) == 21
    for name in engineering.__all__:
        mod = importlib.import_module(f"engineering.{name}")
        assert mod is not None


def test_core_review_selection_and_deliverable_smoke():
    from engineering import (
        bom_generator,
        cad_integration,
        design_checker,
        design_spec,
        material_selection_expert,
        quality_tools,
        report_generator,
        sensor_expert,
        standard_parts,
    )

    results = design_checker.DesignChecker.run_full_check(
        bolt_size="M8",
        load_kn=10.0,
        cycle_time_s=3.0,
        target_uph=1000,
        profile_size="4040",
        load_kg=25.0,
        span_mm=500.0,
    )
    assert isinstance(results, list) and len(results) >= 3

    bolt = standard_parts.get_bolt_info("M8")
    assert bolt

    mats = material_selection_expert.recommend_material(load_type="重载", environment="常温")
    assert isinstance(mats, list) and len(mats) > 0

    sensors = sensor_expert.recommend_sensor(material="金属", distance_mm=5)
    assert isinstance(sensors, list) and len(sensors) > 0

    bom = bom_generator.BOM()
    bom.add_item(
        bom_generator.BOMItem(
            item_no=1,
            name="底板",
            specification="200x150x20",
            material="45钢",
            quantity=1,
            part_type=bom_generator.PartType.MACHINED,
        )
    )
    assert "底板" in bom.to_markdown_table()

    spec = design_spec.create_sample_spec()
    assert "#" in spec.generate_markdown()

    report = report_generator.DesignReport(title="非标测试报告", project_name="压装工装")
    report.add_section(report_generator.ReportSection(title="概述", content="测试内容"))
    assert "非标测试报告" in report.generate_markdown()

    cpk = quality_tools.calculate_cpk(mean=10.00, std=0.01, usl=10.05, lsl=9.95)
    assert cpk["cpk"] > 1.33

    part_spec = cad_integration.StandardPartLibrary.get_cylinder_spec("SC40x100")
    assert part_spec is not None and part_spec["bore"] == 40
