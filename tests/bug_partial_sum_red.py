"""BUGFIX-10 累加消缺复现夹具起笔：二笔部分成交后 filled_qty 未累加复现。

失败测甲（本文件）：两笔部分成交后，正式 tickets.filled_qty 仍停在首笔量，
状态卡在 partial —— 埋雷点为 matcher_svc 把 filled_qty 赋值覆盖成当笔量。
口径标记：〈累加修锚：部〉部分成交数量必须累加 filled（甲路径：同事务原子累加，
累加错误则当笔撮合整笔回滚，成交正式零增）。
交班点名：委托号 TKT-BUG10-SUM，分段成交量 3 + 3（委托总量 10）。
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

DB_PATH = ROOT / "data" / "test_bugfix10_sum.db"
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


def _create_ticket(client, h, code: str, qty: float = 10.0) -> int:
    body = {
        "code": code,
        "sleeve_id": 1,
        "instrument_id": 2,
        "side": "buy",
        "order_type": "limit",
        "price": 350.0,
        "qty": qty,
        "leverage": 3,
    }
    r = client.post("/api/tickets", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _get_ticket(client, h, tid: int) -> dict:
    r = client.get(f"/api/tickets/{tid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_two_partial_fills_must_accumulate_filled_qty(client):
    """累加修锚：TKT-BUG10-SUM 分段成交 3 + 3 后正式 filled_qty 必须为 6，而非停在首笔 3。"""
    h = _headers(client)
    tid = _create_ticket(client, h, "TKT-BUG10-SUM", qty=10.0)

    r1 = client.post("/api/matcher/match", headers=h, json={"ticket_id": tid, "fill_qty": 3.0})
    assert r1.status_code == 200, r1.text
    first = _get_ticket(client, h, tid)
    assert first["filled_qty"] == pytest.approx(3.0)
    assert first["status"] == "partial"

    r2 = client.post("/api/matcher/match", headers=h, json={"ticket_id": tid, "fill_qty": 3.0})
    assert r2.status_code == 200, r2.text

    detail = _get_ticket(client, h, tid)
    # 红：埋雷代码此处 filled_qty 被覆盖回当笔量 3，状态卡 partial
    assert detail["filled_qty"] == pytest.approx(6.0), (
        "部分成交数量未累加：两笔成交后正式 filled_qty 仍等于首笔"
    )
    assert detail["status"] == "partial"
    # 成交表确有两行，合计 6
    assert len(detail["fills"]) == 2
    assert sum(f["qty"] for f in detail["fills"]) == pytest.approx(6.0)


def test_filled_qty_equals_fill_total_and_filled_only_when_quantity_reached(client):
    """累加修锚：filled_qty 等于成交合计；达量才 filled（3 + 7 收尾）。"""
    h = _headers(client)
    tid = _create_ticket(client, h, "TKT-BUG10-SUM-DONE", qty=10.0)

    client.post("/api/matcher/match", headers=h, json={"ticket_id": tid, "fill_qty": 3.0})
    client.post("/api/matcher/match", headers=h, json={"ticket_id": tid, "fill_qty": 7.0})

    detail = _get_ticket(client, h, tid)
    assert sum(f["qty"] for f in detail["fills"]) == pytest.approx(10.0)
    # 红：埋雷代码收尾笔后 filled_qty=7、status 永远 partial，无法达量 filled
    assert detail["filled_qty"] == pytest.approx(10.0)
    assert detail["status"] == "filled"

