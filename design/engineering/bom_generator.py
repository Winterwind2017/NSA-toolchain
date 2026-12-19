"""
BOM 自动生成

从设计计算结果自动生成 BOM 表。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum


class PartType(Enum):
    """零件类型"""
    STANDARD = "标准件"
    MACHINED = "机加工件"
    PURCHASED = "外购件"
    ASSEMBLY = "部件"


@dataclass
class BOMItem:
    """BOM 项"""
    item_no: int = 0
    name: str = ""
    specification: str = ""
    material: str = ""
    quantity: int = 1
    unit: str = "件"
    part_type: PartType = PartType.STANDARD
    brand: str = ""
    remark: str = ""


@dataclass
class BOM:
    """BOM 表"""
    items: List[BOMItem] = field(default_factory=list)
    total_standard_cost: float = 0.0
    total_machined_cost: float = 0.0
    total_purchased_cost: float = 0.0

    def add_item(self, item: BOMItem):
        """添加 BOM 项"""
        item.item_no = len(self.items) + 1
        self.items.append(item)

    def get_total_count(self) -> int:
        """获取总零件数"""
        return len(self.items)

    def filter_by_type(self, part_type: PartType) -> List[BOMItem]:
        """按类型过滤"""
        return [item for item in self.items if item.part_type == part_type]

    def to_markdown_table(self) -> str:
        """转换为 Markdown 表格"""
        lines = [
            "| 序号 | 名称 | 规格 | 材料 | 数量 | 单位 | 类型 | 品牌 | 备注 |",
            "|------|------|------|------|------|------|------|------|------|",
        ]
        for item in self.items:
            lines.append(
                f"| {item.item_no} | {item.name} | {item.specification} | "
                f"{item.material} | {item.quantity} | {item.unit} | "
                f"{item.part_type.value} | {item.brand} | {item.remark} |"
            )
        return "\n".join(lines)


class BOMGenerator:
    """BOM 生成器"""

    @staticmethod
    def generate_from_design(
        motor: str = "",
        motor_power_kw: float = 0.0,
        cylinder_count: int = 0,
        guide_count: int = 0,
        ballscrew_count: int = 0,
        sensor_count: int = 0,
    ) -> BOM:
        """从设计参数生成 BOM"""
        bom = BOM()

        # 电机
        if motor:
            bom.add_item(BOMItem(
                name="伺服电机",
                specification=f"{motor_power_kw}W",
                quantity=1,
                brand="松下/安川",
                remark=motor,
            ))

        # 气缸
        if cylinder_count > 0:
            bom.add_item(BOMItem(
                name="气缸",
                specification="φ32×100",
                quantity=cylinder_count,
                brand="SMC",
            ))

        # 导轨
        if guide_count > 0:
            bom.add_item(BOMItem(
                name="直线导轨",
                specification="HGH20×500",
                quantity=guide_count,
                brand="HIWIN/上银",
            ))

        # 丝杆
        if ballscrew_count > 0:
            bom.add_item(BOMItem(
                name="滚珠丝杆",
                specification="SFU1605×500",
                quantity=ballscrew_count,
                brand="THK/银泰",
            ))

        # 传感器
        if sensor_count > 0:
            bom.add_item(BOMItem(
                name="光电传感器",
                specification="E3Z-D61",
                quantity=sensor_count,
                brand="欧姆龙",
            ))

        return bom


# 常用标准件价格参考
STANDARD_PART_PRICES: Dict[str, float] = {
    "伺服电机_100W": 2000,
    "伺服电机_200W": 3000,
    "伺服电机_400W": 4000,
    "气缸_32": 200,
    "气缸_40": 300,
    "导轨_20": 80,
    "丝杆_1605": 500,
    "传感器": 100,
}
