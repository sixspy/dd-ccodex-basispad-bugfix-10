"""BUGFIX-10 争用失败测：两路并发抢「部分成交累加互斥」双写。

修复对打「部分成交累加互斥」只许一人成功：同委托两笔并发撮合抢同一份剩余量时，
只能一路原子累加成功；败方守卫 UPDATE 的 rowcount=0，当笔整笔回滚，正式
fills/tickets 零增、不留锁。争用独立成段，不与累加/假绿两测混用夹具。
口径标记：〈累加修锚：部〉甲路径——同事务原子条件累加，累加错误整笔回滚。
交班点名：委托号 TKT-BUG10-RACE，分段成交量 2 + 2（委托总量 2，两路抢同一份量）。

SQLite 写事务天然串行：两路连接各自延迟 BEGIN 并在屏障处对齐，守卫 UPDATE
借 busy_timeout 排队，胜方提交后败方再按新值重估 WHERE，rowcount 必须为 0。
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("BASISPAD_TEST", "1")

import db as dbmod  # noqa: E402

DB_PATH = ROOT / "data" / "test_bugfix10_race.db"
dbmod.DB_PATH = DB_PATH
if DB_PATH.exists():
    DB_PATH.unlink()

from app import app  # noqa: E402

# 红锚：修复后 matcher_svc 必须导出生产级原子条件累更新句式；修复前此导入即见红
from matcher_svc import GUARDED_FILL_SQL  # noqa: E402

# 埋雷句式对照：无剩余量守卫的赋值覆盖
BUGGY_OVERWRITE_SQL = "UPDATE tickets SET filled_qty=? WHERE id=?"

# 对打命令行 duel_partial_sum_pack 选择器：修复对打「部分成交累加互斥」
pytestmark = pytest.mark.duel_partial_sum_pack


@pytest.fixture(scope="module", autouse=True)
def client():
    if DB_PATH.exists():
        DB_PATH.unlink()
    with TestClient(app) as c:
        yield c


def _headers(client, username="trader", password="trader123") -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _create_ticket(client, h, code: str, qty: float = 2.0) -> int:
    r = client.post(
        "/api/tickets",
        headers=h,
        json={
            "code": code,
            "sleeve_id": 1,
            "instrument_id": 2,
            "side": "buy",
            "order_type": "limit",
            "price": 350.0,
            "qty": qty,
            "leverage": 3,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _seed_race_ticket(code: str) -> int:
    with dbmod.connect() as setup:
        cur = setup.execute(
            "INSERT INTO tickets(code,sleeve_id,instrument_id,side,order_type,price,qty,"
            "filled_qty,status,leverage,created_by,created_at)"
            " VALUES(?,1,2,'buy','limit',350,2,0,'open',3,'trader',0)",
            (code,),
        )
        setup.commit()
        return cur.lastrowid


def test_concurrent_guarded_accumulation_only_one_wins():
    """两路连接抢同一份剩余量：生产守卫 SQL 只许一路 rowcount=1，败方零改并回滚。"""
    tid = _seed_race_ticket("TKT-BUG10-RACE")
    barrier = threading.Barrier(2)
    outcomes: dict[str, int] = {}

    def contender(name: str) -> None:
        conn = dbmod.connect()
        conn.execute("PRAGMA busy_timeout=15000")
        try:
            conn.execute("BEGIN")
            barrier.wait(timeout=10)
            cur = conn.execute(GUARDED_FILL_SQL, (2.0, tid, 2.0))
            won = cur.rowcount
            if won:
                conn.execute(
                    "INSERT INTO fills(code,ticket_id,sleeve_id,instrument_id,side,price,qty,fee,"
                    "source,created_at,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (f"FIL-RACE-{name}", tid, 1, 2, "buy", 350.0, 2.0, 0.0, "matcher", 0.0, ""),
                )
                conn.commit()
            else:
                conn.rollback()
            outcomes[name] = won
        except BaseException:
            conn.rollback()
            outcomes[name] = 0
            raise
        finally:
            conn.close()

    t1 = threading.Thread(target=contender, args=("A",))
    t2 = threading.Thread(target=contender, args=("B",))
    t1.start(); t2.start()
    t1.join(timeout=20); t2.join(timeout=20)

    assert outcomes == {"A": 1, "B": 0} or outcomes == {"A": 0, "B": 1}, outcomes
    with dbmod.connect() as check:
        row = check.execute("SELECT filled_qty FROM tickets WHERE id=?", (tid,)).fetchone()
        n_fills = check.execute("SELECT COUNT(*) c FROM fills WHERE ticket_id=?", (tid,)).fetchone()["c"]
    # 只许一人成功：正式 filled_qty 不得被双写超出委托总量，正式成交只增一行
    assert row["filled_qty"] == pytest.approx(2.0)
    assert n_fills == 1


def test_buggy_overwrite_has_no_mutex_under_same_schedule():
    """对照：埋雷赋值句式在同一并发排程下两路都报 rowcount=1，互斥失效（本修消灭之）。"""
    tid = _seed_race_ticket("TKT-BUG10-RACE-BAD")
    barrier = threading.Barrier(2)
    outcomes: dict[str, int] = {}

    def contender(name: str) -> None:
        conn = dbmod.connect()
        conn.execute("PRAGMA busy_timeout=15000")
        try:
            conn.execute("BEGIN")
            barrier.wait(timeout=10)
            cur = conn.execute(BUGGY_OVERWRITE_SQL, (2.0, tid))
            # 旧句式双写：两路都插正式成交行（对照守卫路径败方零增），账实留痕可对账
            conn.execute(
                "INSERT INTO fills(code,ticket_id,sleeve_id,instrument_id,side,price,qty,fee,"
                "source,created_at,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (f"FIL-RACE-BAD-{name}", tid, 1, 2, "buy", 350.0, 2.0, 0.0, "matcher", 0.0, ""),
            )
            conn.commit()
            outcomes[name] = cur.rowcount
        finally:
            conn.close()

    t1 = threading.Thread(target=contender, args=("A",))
    t2 = threading.Thread(target=contender, args=("B",))
    t1.start(); t2.start()
    t1.join(timeout=20); t2.join(timeout=20)

    # 旧句式无剩余量守卫：串行放行后两路都自认成功，双写互斥不存在
    assert outcomes == {"A": 1, "B": 1}
    # 对照票本身是账实不符的脏数据（双写超量），断言后即清理，不污染后续测试的读侧对账
    with dbmod.connect() as cleanup:
        cleanup.execute("DELETE FROM fills WHERE ticket_id=?", (tid,))
        cleanup.execute("DELETE FROM tickets WHERE id=?", (tid,))
        cleanup.commit()


def test_endpoint_cross_user_match_is_mutually_exclusive(client):
    """端到端：跨用户并发撮合同一委托，只许一路 2xx，败方不得留下正式成交或锁。"""
    h_trader = _headers(client)
    h_admin = _headers(client, "admin", "admin123")
    tid = _create_ticket(client, h_trader, "TKT-BUG10-RACE-HTTP", qty=2.0)

    results: dict[str, int] = {}
    barrier = threading.Barrier(2)

    def fire(name: str, headers: dict) -> None:
        barrier.wait(timeout=10)
        r = client.post(
            "/api/matcher/match", headers=headers, json={"ticket_id": tid, "fill_qty": 2.0}
        )
        results[name] = r.status_code

    t1 = threading.Thread(target=fire, args=("trader", h_trader))
    t2 = threading.Thread(target=fire, args=("admin", h_admin))
    t1.start(); t2.start()
    t1.join(timeout=25); t2.join(timeout=25)

    assert sorted(results.values()) == [200, 409], results
    detail = client.get(f"/api/tickets/{tid}", headers=h_trader).json()
    assert detail["filled_qty"] == pytest.approx(2.0)
    assert len(detail["fills"]) == 1
    # 败方/胜方均不得残留资源锁
    locks = client.get("/api/locks", headers=h_admin).json()
    assert not [lk for lk in locks if lk["resource"] == f"ticket:{tid}"]

