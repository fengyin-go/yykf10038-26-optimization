"""评估气象更正联领域服务：订正存档雨量，并与栖息地签档实际取用的雨量保持一致。

业务规则：
- 原手簿页是已签发的本站记录，不得把订正值直接填进旧手簿抄录栏；
  混合证据不能放行，订正必须出具评估气象更正联。
- 更正联复签后生效：存档雨量改为订正值，同时追查仍引用原手簿页的签档地块，
  同一地块只开一张补核单。
- 同一张更正联从值班室和气象台同时提交、或站点见不到回信再送一份，
  都按同一编号合并，不重复开立、不重复生效。
- 评估班从栖息地评估列表页打开更正联，办理归档保存（采用订正雨量）或补核（待现场核查）。
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from app.store import store

MODULE = "met_correction"
_lock = threading.Lock()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _slips() -> list[dict[str, Any]]:
    return store.rows(MODULE)


def find_slip(slip_id: int) -> dict[str, Any] | None:
    return store.find(MODULE, slip_id)


def find_slip_by_code(code: str) -> dict[str, Any] | None:
    for slip in _slips():
        if slip.get("更正联编号") == code:
            return slip
    return None


def _filings_for_page(page_code: str | None) -> list[dict[str, Any]]:
    """仍引用该手簿页的栖息地签档。"""
    return [
        row for row in store.rows("habitat")
        if isinstance(row.get("rainfall_ref"), dict)
        and row["rainfall_ref"].get("手簿页码") == page_code
    ]


def in_use_rainfall(slip: dict[str, Any]) -> list[dict[str, Any]]:
    """更正联的在用雨量：各签档当前实际取用的雨量。"""
    return [
        {
            "habitat_id": row.get("id"),
            "评估区域": row.get("评估区域"),
            "送审雨量": row["rainfall_ref"].get("送审雨量"),
            "在用雨量": row["rainfall_ref"].get("在用雨量"),
            "补核状态": row.get("补核状态", "无需补核"),
        }
        for row in _filings_for_page(slip.get("手簿页码"))
    ]


def pending_recheck_plots(slip: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """待补核地块：指定更正联（或全部更正联）尚未办结的补核单。"""
    slips = [slip] if slip is not None else _slips()
    plots: list[dict[str, Any]] = []
    for item in slips:
        for order in item.get("recheck_orders", []):
            if order.get("状态") == "待补核":
                plots.append({
                    **order,
                    "更正联编号": item.get("更正联编号"),
                    "原抄录雨量": item.get("原抄录雨量"),
                    "订正雨量": item.get("订正雨量"),
                    "手簿页码": item.get("手簿页码"),
                })
    return plots


def _open_recheck_order(slip: dict[str, Any], habitat_row: dict[str, Any]) -> dict[str, Any]:
    """给地块开补核单；同一更正联、同一地块只开一张。"""
    orders = slip.setdefault("recheck_orders", [])
    for order in orders:
        if order.get("habitat_id") == habitat_row.get("id"):
            return order
    order = {
        "补核单编号": f"BH-{slip.get('更正联编号')}-{habitat_row.get('id')}",
        "habitat_id": habitat_row.get("id"),
        "评估区域": habitat_row.get("评估区域"),
        "状态": "待补核",
        "开立时间": _now(),
        "办结时间": "",
    }
    orders.append(order)
    return order


def flag_filing_if_affected(habitat_row: dict[str, Any]) -> dict[str, Any] | None:
    """签档引用的手簿页若已有已复签更正联，标记待补核并开补核单。

    签认手簿页、归档保存与更正联复签同时送达时，无论谁先谁后，
    签档最终都会被同一张补核单追踪。
    """
    ref = habitat_row.get("rainfall_ref")
    if not isinstance(ref, dict):
        return None
    for slip in _slips():
        if slip.get("status") != "已复签":
            continue
        if slip.get("手簿页码") != ref.get("手簿页码"):
            continue
        if ref.get("在用雨量") != slip.get("原抄录雨量"):
            continue
        habitat_row["abnormal"] = True
        habitat_row["补核状态"] = "待补核"
        return _open_recheck_order(slip, habitat_row)
    return None


def issue_correction(met_id: int, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """出具评估气象更正联。同一编号（或相同订正内容）重复提交时合并。"""
    met_entry = store.find("meteorology", met_id)
    if met_entry is None:
        return None, f"气象数据 {met_id} 不存在或已归档"
    logbook = met_entry.get("雨量手簿")
    if not isinstance(logbook, dict):
        return None, f"气象数据 {met_id} 没有雨量手簿页，不能出具更正联"
    corrected = str(values.get("订正雨量") or "").strip()
    if not corrected:
        return None, "缺少订正雨量"
    source = str(values.get("提交来源") or "").strip() or "气象台"
    code = str(values.get("更正联编号") or "").strip()
    with _lock:
        # 先按编号合并同一张勘误联：站点见不到回信再送一份时，
        # 即使存档已按该联订正，也应识别为重复提交而不是"无需更正"。
        if code:
            existing = find_slip_by_code(code)
            if existing is not None:
                return existing, f"更正联{code}已受理，{source}重复提交已合并"
        original = str(met_entry.get("降水量") or logbook.get("抄录雨量") or "")
        if corrected == original:
            return None, f"订正雨量与存档雨量{original}一致，无需更正"
        if not code:
            for slip in _slips():
                if (
                    slip.get("met_record_id") == met_id
                    and slip.get("订正雨量") == corrected
                    and slip.get("status") == "待复签"
                ):
                    return slip, f"相同订正内容的更正联{slip.get('更正联编号')}已受理，重复提交已合并"
        new_id = max((int(s.get("id", 0)) for s in _slips()), default=0) + 1
        if not code:
            code = f"MWC-2026-{new_id:03d}"
        slip = {
            "id": new_id,
            "status": "待复签",
            "pending": True,
            "abnormal": False,
            "更正联编号": code,
            "met_record_id": met_id,
            "记录站点": met_entry.get("记录站点"),
            "手簿页码": logbook.get("手簿页码"),
            "雨量筒": logbook.get("雨量筒"),
            "测雨时段": logbook.get("测雨时段"),
            "抄表人": logbook.get("抄表人"),
            "原抄录雨量": original,
            "订正雨量": corrected,
            "提交来源": source,
            "提交时间": _now(),
            "复签人": "",
            "复签时间": "",
            "recheck_orders": [],
            "备注说明": str(values.get("备注") or ""),
        }
        _slips().append(slip)
        met_entry["abnormal"] = True
        met_entry["数据状态"] = "待订正"
    return slip, f"评估气象更正联{code}已出具，待复签"


def countersign_correction(
    slip_id: int, reviewer: str
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    """复签更正联：订正存档雨量并追查受影响地块。重复复签不再生效。"""
    slip = find_slip(slip_id)
    if slip is None:
        return None, [], f"更正联 {slip_id} 不存在"
    with _lock:
        if slip.get("status") == "已复签":
            return slip, pending_recheck_plots(slip), f"更正联{slip.get('更正联编号')}已复签，重复复签不再生效"
        slip["status"] = "已复签"
        slip["pending"] = False
        slip["复签人"] = reviewer
        slip["复签时间"] = _now()
        met_entry = store.find("meteorology", int(slip.get("met_record_id", 0)))
        if met_entry is not None:
            met_entry["降水量"] = slip.get("订正雨量")
            met_entry["数据状态"] = "已订正"
            met_entry["abnormal"] = False
            met_entry.setdefault("订正记录", []).append({
                "更正联编号": slip.get("更正联编号"),
                "原雨量": slip.get("原抄录雨量"),
                "订正雨量": slip.get("订正雨量"),
                "提交来源": slip.get("提交来源"),
                "复签人": reviewer,
                "复签时间": slip.get("复签时间"),
            })
        affected: list[dict[str, Any]] = []
        for row in _filings_for_page(slip.get("手簿页码")):
            ref = row["rainfall_ref"]
            if ref.get("在用雨量") != slip.get("原抄录雨量"):
                continue
            row["abnormal"] = True
            row["补核状态"] = "待补核"
            order = _open_recheck_order(slip, row)
            affected.append({
                "habitat_id": row.get("id"),
                "评估区域": row.get("评估区域"),
                "在用雨量": ref.get("在用雨量"),
                "补核单编号": order.get("补核单编号"),
            })
    return (
        slip,
        affected,
        f"更正联{slip.get('更正联编号')}已复签，存档雨量订正为{slip.get('订正雨量')}，"
        f"追查受影响地块{len(affected)}块",
    )


def correction_detail(slip_id: int) -> tuple[dict[str, Any] | None, str]:
    """更正联详情：可追到在用雨量和待补核的地块。"""
    slip = find_slip(slip_id)
    if slip is None:
        return None, f"更正联 {slip_id} 不存在"
    detail = {
        "correction": slip,
        "在用雨量": in_use_rainfall(slip),
        "待补核地块": pending_recheck_plots(slip),
    }
    return detail, f"更正联{slip.get('更正联编号')}（{slip.get('status')}）"


def corrections_for_record(met_id: int) -> tuple[dict[str, Any] | None, str]:
    """气象站订正条目反查：原手簿与地块采用结果同步对照。"""
    met_entry = store.find("meteorology", met_id)
    if met_entry is None:
        return None, f"气象数据 {met_id} 不存在或已归档"
    slips = [s for s in _slips() if s.get("met_record_id") == met_id]
    adoption: list[dict[str, Any]] = []
    for slip in slips:
        for row in _filings_for_page(slip.get("手簿页码")):
            ref = row["rainfall_ref"]
            order = next(
                (o for o in slip.get("recheck_orders", []) if o.get("habitat_id") == row.get("id")),
                None,
            )
            adoption.append({
                "更正联编号": slip.get("更正联编号"),
                "habitat_id": row.get("id"),
                "评估区域": row.get("评估区域"),
                "送审雨量": ref.get("送审雨量"),
                "在用雨量": ref.get("在用雨量"),
                "补核状态": row.get("补核状态", "无需补核"),
                "补核单编号": order.get("补核单编号") if order else "",
                "补核单状态": order.get("状态") if order else "",
            })
    result = {
        "记录站点": met_entry.get("记录站点"),
        "存档雨量": met_entry.get("降水量"),
        "数据状态": met_entry.get("数据状态"),
        "原手簿": met_entry.get("雨量手簿"),
        "订正记录": met_entry.get("订正记录", []),
        "corrections": [
            {**s, "受影响地块": in_use_rainfall(s), "待补核地块": pending_recheck_plots(s)}
            for s in slips
        ],
        "地块采用对照": adoption,
    }
    return result, f"气象数据 {met_id} 订正条目{len(slips)}条"


def rewrite_logbook_page(met_id: int, new_value: str) -> tuple[bool, str]:
    """把订正值直接填进旧手簿抄录栏：已签发原页属混合证据，不能放行。"""
    met_entry = store.find("meteorology", met_id)
    if met_entry is None:
        return False, f"气象数据 {met_id} 不存在或已归档"
    logbook = met_entry.get("雨量手簿")
    if not isinstance(logbook, dict):
        return False, f"气象数据 {met_id} 没有雨量手簿页"
    if logbook.get("页面状态") == "已签发":
        return False, (
            f"手簿页{logbook.get('手簿页码')}是已签发的本站记录，"
            "不得把订正值填进原页抄录栏；混合证据不能放行，请出具评估气象更正联"
        )
    logbook["抄录雨量"] = new_value
    return True, "手簿页抄录栏已更新"


def rainfall_signoff(hab_id: int, met_id: int) -> tuple[dict[str, Any] | None, str]:
    """评估班签认雨量手簿页：签档引用送审时的手簿页。

    若该页已有已复签的更正联（签认与订正同时送达），立即标记待补核并开补核单。
    """
    hab = store.find("habitat", hab_id)
    if hab is None:
        return None, f"评估记录 {hab_id} 不存在或已归档"
    met_entry = store.find("meteorology", met_id)
    if met_entry is None:
        return None, f"气象数据 {met_id} 不存在或已归档"
    logbook = met_entry.get("雨量手簿")
    if not isinstance(logbook, dict):
        return None, f"气象数据 {met_id} 没有雨量手簿页，不能签认"
    with _lock:
        hab["rainfall_ref"] = {
            "met_record_id": met_id,
            "手簿页码": logbook.get("手簿页码"),
            "送审雨量": logbook.get("抄录雨量"),
            "在用雨量": logbook.get("抄录雨量"),
        }
        hab["补核状态"] = "无需补核"
        order = flag_filing_if_affected(hab)
    page_no = logbook.get("手簿页码")
    if order is not None:
        return hab, (
            f"已签认手簿页{page_no}（{logbook.get('抄录雨量')}）；"
            f"该页存在已复签更正联，已开立补核单{order.get('补核单编号')}"
        )
    return hab, f"已签认手簿页{page_no}（{logbook.get('抄录雨量')}）"


def filing_result(hab_id: int) -> tuple[dict[str, Any] | None, str]:
    """签档结果：送审时的雨量手簿页、实际被接受的值、补核单与关联更正联。"""
    hab = store.find("habitat", hab_id)
    if hab is None:
        return None, f"评估记录 {hab_id} 不存在或已归档"
    ref = hab.get("rainfall_ref")
    if not isinstance(ref, dict):
        return None, f"评估记录 {hab_id} 尚未签认雨量手簿页"
    met_entry = store.find("meteorology", int(ref.get("met_record_id", 0)))
    logbook = met_entry.get("雨量手簿") if met_entry else None
    slips = [s for s in _slips() if s.get("手簿页码") == ref.get("手簿页码")]
    orders = [
        {**order, "更正联编号": slip.get("更正联编号")}
        for slip in slips
        for order in slip.get("recheck_orders", [])
        if order.get("habitat_id") == hab_id
    ]
    result = {
        "habitat_id": hab_id,
        "评估区域": hab.get("评估区域"),
        "status": hab.get("status"),
        "补核状态": hab.get("补核状态", "无需补核"),
        "送审手簿页": {
            "手簿页码": ref.get("手簿页码"),
            "雨量筒": (logbook or {}).get("雨量筒"),
            "测雨时段": (logbook or {}).get("测雨时段"),
            "抄表人": (logbook or {}).get("抄表人"),
            "送审雨量": ref.get("送审雨量"),
            "页面状态": (logbook or {}).get("页面状态"),
        },
        "实际被接受的值": ref.get("在用雨量"),
        "存档订正值": met_entry.get("降水量") if met_entry else None,
        "关联更正联": [
            {
                "更正联编号": slip.get("更正联编号"),
                "status": slip.get("status"),
                "原抄录雨量": slip.get("原抄录雨量"),
                "订正雨量": slip.get("订正雨量"),
                "提交来源": slip.get("提交来源"),
            }
            for slip in slips
        ],
        "补核单": orders,
    }
    return result, f"评估记录 {hab_id} 签档结果"


def handle_correction(
    hab_id: int, disposition: str, code: str | None = None
) -> tuple[dict[str, Any] | None, str]:
    """评估班办理更正联：归档保存采用订正雨量，或登记补核待现场核查。"""
    hab = store.find("habitat", hab_id)
    if hab is None:
        return None, f"评估记录 {hab_id} 不存在或已归档"
    ref = hab.get("rainfall_ref")
    if not isinstance(ref, dict):
        return None, f"评估记录 {hab_id} 尚未签认雨量手簿页"
    slips = [
        s for s in _slips()
        if s.get("手簿页码") == ref.get("手簿页码") and s.get("status") == "已复签"
    ]
    if code:
        slips = [s for s in slips if s.get("更正联编号") == code]
    if not slips:
        return None, f"评估记录 {hab_id} 没有已复签的更正联可办理"
    slip = slips[-1]
    with _lock:
        if disposition == "归档保存":
            ref["在用雨量"] = slip.get("订正雨量")
            hab["补核状态"] = "已办结"
            hab["abnormal"] = False
            hab["status"] = "已归档"
            hab["pending"] = False
            for order in slip.get("recheck_orders", []):
                if order.get("habitat_id") == hab_id and order.get("状态") == "待补核":
                    order["状态"] = "已办结"
                    order["办结时间"] = _now()
            return hab, f"已按订正雨量{slip.get('订正雨量')}归档保存，与气象存档一致"
        if disposition == "补核":
            hab["补核状态"] = "待补核"
            hab["abnormal"] = True
            order = _open_recheck_order(slip, hab)
            return hab, f"已登记补核单{order.get('补核单编号')}，待现场核查"
    return None, f"未知处置方式：{disposition}"


def pending_rechecks() -> list[dict[str, Any]]:
    """全部待补核地块（还需要去现场核查的地块）。"""
    return pending_recheck_plots(None)
