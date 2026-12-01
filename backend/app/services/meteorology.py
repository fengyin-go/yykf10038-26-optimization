"""气象记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class MeteorologyService(BaseModuleService):
    MODULE = "meteorology"
    ENTITY = "气象数据"
    OPERATION_TERM = "确认数据"
    LIST_FIELDS = ["记录站点", "气温", "降水量", "风速", "记录日期", "记录人员", "数据状态", "备注说明"]
    REQUIRED_FIELDS = ["记录站点", "气温", "降水量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已存档"]
    ACTION_RULES = {"确认数据": "已确认", "修正异常": "草稿", "存档入库": "已存档"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 修正异常不再把已签发记录退回草稿：原页仍是已签发的本站记录，
        # 订正存档雨量须出具评估气象更正联，复签后同步追查受影响地块，
        # 保证订正后的存档与栖息地评估签档实际取用的雨量一致。
        if action == "修正异常":
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            entry["abnormal"] = True
            entry["数据状态"] = "异常待订正"
            return entry, "已标记异常：订正存档雨量须出具评估气象更正联，复签后同步追查受影响地块"
        return super().run_action(entry_id, action)
