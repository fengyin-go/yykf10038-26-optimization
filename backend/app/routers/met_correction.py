"""评估气象更正联路由：出具、复签、反查、签认、办理，与栖息地签档联动。

前缀：/api。固定路径必须在通用资源路由 /{module} 之前注册。
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.services import met_correction as svc

router = APIRouter(prefix="/api", tags=["评估气象更正联"])


class CorrectionPayload(BaseModel):
    更正联编号: str | None = None
    订正雨量: str
    提交来源: str = "气象台"
    备注: str | None = None


class CountersignPayload(BaseModel):
    复签人: str = "气象台值班长"


class LogbookRewritePayload(BaseModel):
    抄录雨量: str


class SignoffPayload(BaseModel):
    met_record_id: int


class HandlingPayload(BaseModel):
    处置: str
    更正联编号: str | None = None


@router.get("/meteorology/{met_id}/corrections")
def list_record_corrections(met_id: int) -> dict:
    """气象站订正条目反查：原手簿与地块采用结果同步对照。"""
    result, message = svc.corrections_for_record(met_id)
    if result is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, **result}


@router.post("/meteorology/{met_id}/corrections")
def issue_correction(met_id: int, payload: CorrectionPayload) -> dict:
    """出具评估气象更正联；同一编号重复提交时合并。"""
    slip, message = svc.issue_correction(met_id, payload.model_dump())
    if slip is None:
        return {"ok": False, "message": message}
    detail, _ = svc.correction_detail(int(slip["id"]))
    return {"ok": True, "message": message, **(detail or {})}


@router.post("/meteorology/{met_id}/logbook-rewrite")
def rewrite_logbook(met_id: int, payload: LogbookRewritePayload) -> dict:
    """把订正值填进旧手簿抄录栏：已签发原页属混合证据，不能放行。"""
    ok, message = svc.rewrite_logbook_page(met_id, payload.抄录雨量)
    return {"ok": ok, "message": message}


@router.get("/met-correction/pending-rechecks")
def get_pending_rechecks() -> dict:
    """全部待补核地块（还需要去现场核查的地块）。"""
    return {"ok": True, "待补核地块": svc.pending_rechecks()}


@router.get("/met-correction/{slip_id}")
def get_correction(slip_id: int) -> dict:
    """更正联详情：可追到在用雨量和待补核的地块。"""
    detail, message = svc.correction_detail(slip_id)
    if detail is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, **detail}


@router.post("/met-correction/{slip_id}/countersign")
def countersign_correction(slip_id: int, payload: CountersignPayload) -> dict:
    """复签更正联：订正存档雨量并追查受影响地块。"""
    slip, affected, message = svc.countersign_correction(slip_id, payload.复签人)
    if slip is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, "correction": slip, "affected_plots": affected}


@router.get("/habitat/{hab_id}/filing-result")
def get_filing_result(hab_id: int) -> dict:
    """签档结果：送审手簿页、实际被接受的值、补核单与关联更正联。"""
    result, message = svc.filing_result(hab_id)
    if result is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, "filing": result}


@router.post("/habitat/{hab_id}/rainfall-signoff")
def signoff_rainfall(hab_id: int, payload: SignoffPayload) -> dict:
    """评估班签认雨量手簿页；若该页已有已复签更正联则立即补核。"""
    entry, message = svc.rainfall_signoff(hab_id, payload.met_record_id)
    return {"ok": entry is not None, "message": message, "entry": entry}


@router.post("/habitat/{hab_id}/correction-handling")
def handle_correction(hab_id: int, payload: HandlingPayload) -> dict:
    """评估班办理更正联：归档保存（采用订正雨量）或补核（待现场核查）。"""
    entry, message = svc.handle_correction(hab_id, payload.处置, payload.更正联编号)
    return {"ok": entry is not None, "message": message, "entry": entry}
