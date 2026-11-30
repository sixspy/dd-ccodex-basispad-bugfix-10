"""变更与业务历史聚合。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from auth import current_user
from db import connect

router = APIRouter(prefix="/api/history", tags=["history"])


@router.get("/timeline")
def timeline(user=Depends(current_user)):
    with connect() as conn:
        # 〈累加修锚：部〉时间线委托事件附成交表分段合计，账实同源，禁止只看状态闪烁
        fill_agg = {
            r["ticket_id"]: r["ft"]
            for r in conn.execute(
                "SELECT ticket_id, COALESCE(SUM(qty),0) ft FROM fills GROUP BY ticket_id"
            ).fetchall()
        }
        events = []
        for r in conn.execute(
            "SELECT id, code, status, filled_qty, qty, created_at, 'ticket' AS kind"
            " FROM tickets ORDER BY id DESC LIMIT 30"
        ).fetchall():
            item = dict(r)
            item["fill_total"] = fill_agg.get(r["id"], 0.0)
            item["accounted"] = abs(item["filled_qty"] - item["fill_total"]) <= 1e-9
            events.append(item)
        for r in conn.execute(
            "SELECT id, code, source AS status, created_at, 'fill' AS kind FROM fills ORDER BY id DESC LIMIT 30"
        ).fetchall():
            events.append(dict(r))
        for r in conn.execute(
            "SELECT id, code, status, created_at, 'funding' AS kind FROM funding_snapshots ORDER BY id DESC LIMIT 20"
        ).fetchall():
            events.append(dict(r))
        for r in conn.execute(
            "SELECT id, code, status, created_at, 'settle' AS kind FROM settle_batches ORDER BY id DESC LIMIT 20"
        ).fetchall():
            events.append(dict(r))
        for r in conn.execute(
            "SELECT id, code, status, created_at, 'liq' AS kind FROM liquidation_queue ORDER BY id DESC LIMIT 20"
        ).fetchall():
            events.append(dict(r))
        events.sort(key=lambda x: x.get("created_at") or 0, reverse=True)
        return events[:80]
