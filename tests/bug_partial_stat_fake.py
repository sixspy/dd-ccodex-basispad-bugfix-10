"""BUGFIX-10 失败测乙：委托页把未累加当成已全部 filled 的假绿。

委托撮合页 /api/tickets 必须按成交表合计对账：filled_qty 等于该委托全部成交
分段量之和，且只有成交合计达委托总量才允许 filled；禁止只改成交页闪烁。
口径标记：〈累加修锚：部〉部分成交数量必须累加 filled（甲路径同事务原子累加）。
交班点名：委托号 TKT-BUG10-FAKE，分段成交量 4 + 4（委托总量 10）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("BASISPAD_TEST", "1")

import db as dbmod  # noqa: E402

DB_PATH = ROOT / "data" / "test_bugfix10_fake.db"
dbmod.DB_PATH = DB_PATH
if DB_PATH.exists():
    DB_PATH.unlink()

from app import app  # noqa: E402

# 对打命令行 duel_partial_sum_pack 选择器：修复对打「部分成交累加互斥」
pytestmark = pytest.mark.duel_partial_sum_pack


@pytest.fixture(scope="module")
def client():
    if DB_PATH.exists():
        DB_PATH.unlink()
    with TestClient(app) as c:
        yield c


def _headers(client) -> dict:
    r = client.post("/api/auth/login", json={"username": "trader", "password": "trader123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_ticket_list_has_no_fake_green_after_two_partials(client):
    """委托列表/详情的 filled_qty 必须等于成交合计，未达量不得假绿 filled。"""
    h = _headers(client)
    body = {
        "code": "TKT-BUG10-FAKE",
        "sleeve_id": 1,
        "instrument_id": 2,
        "side": "buy",
        "order_type": "limit",
        "price": 350.0,
        "qty": 10.0,
        "leverage": 3,
    }
    r = client.post("/api/tickets", headers=h, json=body)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]

    for leg in (4.0, 4.0):
        rr = client.post("/api/matcher/match", headers=h, json={"ticket_id": tid, "fill_qty": leg})
        assert rr.status_code == 200, rr.text

    # 成交回报页侧：成交表合计为 8
    fills = [f for f in client.get("/api/matcher/fills", headers=h).json() if f["ticket_id"] == tid]
    fill_total = pytest.approx(sum(f["qty"] for f in fills))
    assert fill_total == pytest.approx(8.0)

    # 委托撮合页（列表服务）：禁止把未累加当成已全部 filled 的假绿
    rows = [t for t in client.get("/api/tickets", headers=h).json() if t["id"] == tid]
    assert rows, "委托列表缺少目标委托"
    row = rows[0]
    # 红：埋雷代码正式 filled_qty 停在 4（首笔量），与成交合计 8 账实不符
    assert row["filled_qty"] == pytest.approx(8.0), (
        "委托页假绿/假暗：filled_qty 与成交表合计不一致"
    )
    assert row["status"] != "filled", "成交合计未达委托总量，不得显示 filled 假绿"
    assert row["status"] == "partial"

    detail = client.get(f"/api/tickets/{tid}", headers=h).json()
    assert detail["filled_qty"] == pytest.approx(sum(f["qty"] for f in detail["fills"]))
    assert detail["status"] != "filled"


def test_ticket_turns_filled_only_when_fill_total_reaches_qty(client):
    """达量才 filled：分段 6 + 4 后，委托页状态方可转 filled 且账实一致。"""
    h = _headers(client)
    body = {
        "code": "TKT-BUG10-FAKE-DONE",
        "sleeve_id": 1,
        "instrument_id": 2,
        "side": "buy",
        "order_type": "limit",
        "price": 350.0,
        "qty": 10.0,
        "leverage": 3,
    }
    r = client.post("/api/tickets", headers=h, json=body)
    tid = r.json()["id"]

    for leg in (6.0, 4.0):
        client.post("/api/matcher/match", headers=h, json={"ticket_id": tid, "fill_qty": leg})

    row = [t for t in client.get("/api/tickets", headers=h).json() if t["id"] == tid][0]
    # 红：埋雷代码 filled_qty=4 卡 partial，达量也无法转 filled
    assert row["filled_qty"] == pytest.approx(10.0)
    assert row["status"] == "filled"

