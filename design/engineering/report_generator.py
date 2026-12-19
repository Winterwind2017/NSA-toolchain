"""
报告生成器

自动生成设计报告、选型报告、BOM 报告。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime


@dataclass
class ReportSection:
    """报告章节"""
    title: str
    content: str = ""
    items: List[str] = field(default_factory=list)


@dataclass
class DesignReport:
    """设计报告"""
    title: str = ""
    project_name: str = ""
    project_no: str = ""
    date: str = ""
    author: str = ""

    sections: List[ReportSection] = field(default_factory=list)

    def add_section(self, title: str, content: str = "", items: List[str] = None):
        """添加章节"""
        section = ReportSection(title=title, content=content, items=items or [])
        self.sections.append(section)

    def generate_markdown(self) -> str:
        """生成 Markdown 格式报告"""
        lines = [
            f"# {self.title}",
            "",
            f"**项目名称:** {self.project_name}",
            f"**项目编号:** {self.project_no}",
            f"**日期:** {self.date}",
            f"**设计人员:** {self.author}",
            "",
            "---",
            "",
        ]

        for i, section in enumerate(self.sections, 1):
            lines.append(f"## {i}. {section.title}")
            lines.append("")
            if section.content:
                lines.append(section.content)
                lines.append("")
            for item in section.items:
                lines.append(f"- {item}")
            lines.append("")
            lines.append("---")
            lines.append("")

        return "\n".join(lines)


class ReportGenerator:
    """报告生成器"""

    @staticmethod
    def create_selection_report(
        project_name: str,
        selections: Dict[str, str],
        calculations: Dict[str, str],
    ) -> DesignReport:
        """创建选型报告"""
        report = DesignReport()
        report.title = "选型计算报告"
        report.project_name = project_name
        report.date = datetime.now().strftime("%Y-%m-%d")

        # 1. 概述
        report.add_section(
            "项目概述",
            f"本报告为 {project_name} 的部件选型计算报告。",
        )

        # 2. 选型清单
        report.add_section(
            "选型清单",
            items=[f"{k}: {v}" for k, v in selections.items()],
        )

        # 3. 计算过程
        report.add_section(
            "计算过程",
            items=[f"{k}: {v}" for k, v in calculations.items()],
        )

        # 4. 结论
        report.add_section(
            "结论",
            "所有部件选型均满足设计要求，详见各章节计算。",
        )

        return report

    @staticmethod
    def create_design_report(
        project_name: str,
        parameters: Dict[str, str],
        design: Dict[str, str],
    ) -> DesignReport:
        """创建设计报告"""
        report = DesignReport()
        report.title = "设计报告"
        report.project_name = project_name
        report.date = datetime.now().strftime("%Y-%m-%d")

        # 1. 项目概述
        report.add_section(
            "项目概述",
            f"本报告为 {project_name} 的设计报告。",
        )

        # 2. 技术参数
        report.add_section(
            "技术参数",
            items=[f"{k}: {v}" for k, v in parameters.items()],
        )

        # 3. 设计方案
        report.add_section(
            "设计方案",
            items=[f"{k}: {v}" for k, v in design.items()],
        )

        # 4. 结论
        report.add_section(
            "结论",
            "设计方案满足技术要求，详见各章节说明。",
        )

        return report
