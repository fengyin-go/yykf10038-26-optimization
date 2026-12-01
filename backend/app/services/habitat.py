"""栖息地评估领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class HabitatService(BaseModuleService):
    MODULE = "habitat"
    ENTITY = "评估记录"
    OPERATION_TERM = "确认评估"
    LIST_FIELDS = ["评估区域", "植被覆盖率", "水源情况", "干扰因素", "评估日期", "评估人员", "评估状态", "备注说明"]
    REQUIRED_FIELDS = ["评估区域", "植被覆盖率", "水源情况"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已归档"]
    ACTION_RULES = {"确认评估": "已确认", "补充检测": "草稿", "归档保存": "已归档"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        # 归档保存与气象订正同时送达时：签档引用的手簿页若已有已复签更正联，
        # 立即标记待补核并开立补核单，保证签档取用雨量最终与订正存档一致。
        if entry is not None and action == "归档保存":
            from app.services.met_correction import flag_filing_if_affected

            order = flag_filing_if_affected(entry)
            if order is not None:
                message += f"；引用的手簿页存在已复签更正联，已开立补核单{order.get('补核单编号')}"
        return entry, message
