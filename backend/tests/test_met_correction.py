"""评估气象更正联测试：订正存档雨量，与栖息地签档实际取用的雨量保持一致。

场景：清水河评估班按2号雨量筒手簿抄录的24毫米签档，气象台查出手簿读数
抄高了一倍（实为12毫米），出具勘误联；复签后追查受影响地块并开补核单。
"""
from __future__ import annotations

import threading

from fastapi.testclient import TestClient


def _countersign_seeded(client: TestClient) -> dict:
    """复签种子勘误联 MWC-2026-001（幂等，重复调用安全）。"""
    resp = client.post("/api/met-correction/1/countersign", json={"复签人": "气象台值班长"})
    return resp.json()


class TestLogbookGuard:
    def test_rewrite_issued_page_rejected(self, client: TestClient):
        """把订正的12毫米填进旧手簿抄录栏：混合证据不能放行"""
        resp = client.post("/api/meteorology/4/logbook-rewrite", json={"抄录雨量": "12.0mm"})
        body = resp.json()
        assert body["ok"] is False
        assert "混合证据" in body["message"]
        # 原页仍是已签发的本站记录，抄录栏保持24毫米
        entry = client.get("/api/meteorology/4").json()
        assert entry["雨量手簿"]["抄录雨量"] == "24.0mm"
        assert entry["雨量手簿"]["页面状态"] == "已签发"

    def test_signed_record_traces_logbook(self, client: TestClient):
        """重新进入已签记录，能按原表追到雨量筒、测雨时段和抄表人"""
        entry = client.get("/api/meteorology/4").json()
        page = entry["雨量手簿"]
        assert page["手簿页码"] == "YL-02-2026-112"
        assert page["雨量筒"] == "2号雨量筒"
        assert page["测雨时段"] == "2026-11-20 08:00—2026-11-21 08:00"
        assert page["抄表人"] == "值班员赵启明"


class TestIssueCorrection:
    def test_seeded_errata_pending_countersign(self, client: TestClient):
        """气象台拿来的12毫米勘误还差复签：原页24毫米仍是已签发记录"""
        resp = client.get("/api/met-correction/1")
        body = resp.json()
        assert body["ok"] is True
        slip = body["correction"]
        assert slip["status"] == "待复签"
        assert slip["原抄录雨量"] == "24.0mm"
        assert slip["订正雨量"] == "12.0mm"
        # 更正联可追到在用雨量；尚未复签，暂无待补核地块
        assert any(p["在用雨量"] == "24.0mm" for p in body["在用雨量"])
        assert body["待补核地块"] == []
        # 存档雨量还未订正
        entry = client.get("/api/meteorology/4").json()
        assert entry["降水量"] == "24.0mm"

    def test_duplicate_submit_from_two_sources_merged(self, client: TestClient):
        """同一张勘误联从值班室和气象台同时提交，只开立一张"""
        payload = {"更正联编号": "MWC-2026-901", "订正雨量": "3.1mm", "提交来源": "值班室"}
        first = client.post("/api/meteorology/5/corrections", json=payload).json()
        assert first["ok"] is True
        again = client.post(
            "/api/meteorology/5/corrections", json={**payload, "提交来源": "气象台"}
        ).json()
        assert again["ok"] is True
        assert again["correction"]["id"] == first["correction"]["id"]
        assert "合并" in again["message"]
        slips = client.get("/api/meteorology/5/corrections").json()["corrections"]
        assert len([s for s in slips if s["更正联编号"] == "MWC-2026-901"]) == 1

    def test_issue_without_logbook_rejected(self, client: TestClient):
        """没有雨量手簿页的记录不能出具更正联"""
        resp = client.post("/api/meteorology/1/corrections", json={"订正雨量": "1.0mm"})
        assert resp.json()["ok"] is False


class TestCountersign:
    def test_countersign_corrects_archive_and_traces_plots(self, client: TestClient):
        """勘误一经复签：存档订正为12毫米，并追查受影响地块"""
        body = _countersign_seeded(client)
        assert body["ok"] is True
        assert body["correction"]["status"] == "已复签"
        # 存档雨量已订正，与更正联一致
        entry = client.get("/api/meteorology/4").json()
        assert entry["降水量"] == "12.0mm"
        assert entry["数据状态"] == "已订正"
        # 原手簿页仍是24毫米已签发
        assert entry["雨量手簿"]["抄录雨量"] == "24.0mm"
        # 受影响地块被追查出来，清水河这块地只开一张补核单
        affected = body["affected_plots"]
        assert len(affected) == 1
        assert affected[0]["评估区域"] == "清水河北岸坡面恢复地块"
        orders = body["correction"]["recheck_orders"]
        assert len(orders) == 1
        assert orders[0]["状态"] == "待补核"

    def test_countersign_and_resend_are_idempotent(self, client: TestClient):
        """站点见不到回信再送一份：重复复签、重复提交都不重复生效"""
        _countersign_seeded(client)
        again = _countersign_seeded(client)
        assert again["ok"] is True
        assert "已复签" in again["message"]
        assert len(again["correction"]["recheck_orders"]) == 1
        resent = client.post(
            "/api/meteorology/4/corrections",
            json={"更正联编号": "MWC-2026-001", "订正雨量": "12.0mm", "提交来源": "气象台"},
        ).json()
        assert resent["ok"] is True
        assert "合并" in resent["message"]
        slips = client.get("/api/meteorology/4/corrections").json()["corrections"]
        assert len([s for s in slips if s["更正联编号"] == "MWC-2026-001"]) == 1
        orders = [o for s in slips for o in s["recheck_orders"]]
        assert len(orders) == 1


class TestReverseLookup:
    def test_correction_record_traces_affected_filings(self, client: TestClient):
        """两个班同看清水河坡面：从气象站订正记录反查原签档依据"""
        _countersign_seeded(client)
        body = client.get("/api/meteorology/4/corrections").json()
        assert body["ok"] is True
        # 站点的原手簿和地块采用结果同步对照
        assert body["原手簿"]["抄录雨量"] == "24.0mm"
        assert body["存档雨量"] == "12.0mm"
        adoption = body["地块采用对照"]
        assert any(row["评估区域"] == "清水河北岸坡面恢复地块" for row in adoption)
        # 气象台从订正条目查回仍受原引用影响的地块
        slip = client.get("/api/met-correction/1").json()
        assert any(p["评估区域"] == "清水河北岸坡面恢复地块" for p in slip["在用雨量"])


class TestFilingResult:
    def test_filing_result_shows_original_page_and_accepted_value(self, client: TestClient):
        """刷新后从签档结果查原手簿、实际被接受的值"""
        _countersign_seeded(client)
        body = client.get("/api/habitat/4/filing-result").json()
        assert body["ok"] is True
        filing = body["filing"]
        # 已经签档的恢复地块可翻到送审时的雨量手簿页
        page = filing["送审手簿页"]
        assert page["手簿页码"] == "YL-02-2026-112"
        assert page["雨量筒"] == "2号雨量筒"
        assert page["抄表人"] == "值班员赵启明"
        assert page["送审雨量"] == "24.0mm"
        # 复签后、办理前：签档实际取用仍是24毫米，与订正后的存档12毫米不一致 → 待补核
        assert filing["实际被接受的值"] == "24.0mm"
        assert filing["存档订正值"] == "12.0mm"
        assert filing["补核状态"] == "待补核"
        assert len(filing["补核单"]) == 1


class TestHandleCorrection:
    def test_archive_save_adopts_corrected_value(self, client: TestClient):
        """评估班办理归档保存：签档取用与订正后的存档一致"""
        _countersign_seeded(client)
        resp = client.post("/api/habitat/4/correction-handling", json={"处置": "归档保存"})
        assert resp.json()["ok"] is True
        filing = client.get("/api/habitat/4/filing-result").json()["filing"]
        assert filing["实际被接受的值"] == "12.0mm"
        assert filing["补核状态"] == "已办结"
        assert filing["补核单"][0]["状态"] == "已办结"
        # 订正存档雨量与签档实际取用的雨量保持一致
        entry = client.get("/api/meteorology/4").json()
        assert entry["降水量"] == filing["实际被接受的值"]
        # 送审时的手簿页仍是24毫米原页
        assert filing["送审手簿页"]["送审雨量"] == "24.0mm"


class TestSignoffRace:
    def test_signoff_meets_active_correction(self, client: TestClient):
        """评估班提交24毫米手簿签认，站点12毫米订正同时送达：立即开立补核单"""
        _countersign_seeded(client)
        resp = client.post("/api/habitat/5/rainfall-signoff", json={"met_record_id": 4})
        body = resp.json()
        assert body["ok"] is True
        assert "补核单" in body["message"]
        filing = client.get("/api/habitat/5/filing-result").json()["filing"]
        assert filing["补核状态"] == "待补核"
        assert filing["实际被接受的值"] == "24.0mm"
        # 清水河这块地只开一张补核单
        assert len(filing["补核单"]) == 1
        # 待补核地块清单能查到这块还需要去现场核查的地块
        pending = client.get("/api/met-correction/pending-rechecks").json()["待补核地块"]
        assert any(p["评估区域"] == "清水河南岸坡面恢复地块" for p in pending)

    def test_recheck_disposition_keeps_order_open(self, client: TestClient):
        """办理补核：地块保持待补核，重复办理仍只有一张补核单"""
        _countersign_seeded(client)
        client.post("/api/habitat/5/rainfall-signoff", json={"met_record_id": 4})
        resp = client.post("/api/habitat/5/correction-handling", json={"处置": "补核"})
        assert resp.json()["ok"] is True
        client.post("/api/habitat/5/correction-handling", json={"处置": "补核"})
        filing = client.get("/api/habitat/5/filing-result").json()["filing"]
        assert filing["补核状态"] == "待补核"
        assert len(filing["补核单"]) == 1
        pending = client.get("/api/met-correction/pending-rechecks").json()["待补核地块"]
        assert any(p["评估区域"] == "清水河南岸坡面恢复地块" for p in pending)


class TestMeteorologyAction:
    def test_fix_anomaly_marks_record_without_resetting(self, client: TestClient):
        """修正异常不再退回草稿：标记异常并引导出具更正联"""
        resp = client.post("/api/meteorology/4/actions", json={"action": "修正异常"})
        body = resp.json()
        assert body["ok"] is True
        assert "更正联" in body["message"]
        entry = client.get("/api/meteorology/4").json()
        assert entry["status"] == "已存档"
        assert entry["abnormal"] is True
        assert entry["数据状态"] == "异常待订正"


class TestConcurrency:
    def test_concurrent_duplicate_submit_merges(self, client: TestClient):
        """值班室和气象台同时提交同一张勘误联：只开立一张"""
        from app.services import met_correction as svc

        results: list[tuple[dict, str]] = []

        def submit(source: str) -> None:
            slip, message = svc.issue_correction(5, {
                "更正联编号": "MWC-2026-902",
                "订正雨量": "3.1mm",
                "提交来源": source,
            })
            results.append((slip, message))

        threads = [threading.Thread(target=submit, args=(s,)) for s in ("值班室", "气象台")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(results) == 2
        assert results[0][0]["id"] == results[1][0]["id"]
        slips = client.get("/api/meteorology/5/corrections").json()["corrections"]
        assert len([s for s in slips if s["更正联编号"] == "MWC-2026-902"]) == 1

    def test_concurrent_countersign_takes_effect_once(self, client: TestClient):
        """同一勘误联被并发复签：只生效一次，订正记录不重复"""
        from app.services import met_correction as svc

        svc.issue_correction(5, {"更正联编号": "MWC-2026-903", "订正雨量": "3.1mm", "提交来源": "气象台"})
        slip = svc.find_slip_by_code("MWC-2026-903")
        assert slip is not None

        def countersign() -> None:
            svc.countersign_correction(int(slip["id"]), "气象台值班长")

        threads = [threading.Thread(target=countersign) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert slip["status"] == "已复签"
        entry = client.get("/api/meteorology/5").json()
        assert entry["降水量"] == "3.1mm"
        assert len(entry["订正记录"]) == 1
