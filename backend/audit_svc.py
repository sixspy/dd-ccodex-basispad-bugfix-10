"""审计只读。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from auth import current_user
from db import connect

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def list_audit(limit: int = 100, user=Depends(current_user)):
    limit = max(1, min(limit, 500))
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/match-trail")
def match_trail(user=Depends(current_user)):
    """〈累加修锚：部〉按委托串起逐笔撮合成交与正式 filled_qty，供交班对账。

    每笔 match 审计对应一条 fills 行；委托正式 filled_qty 必须等于其下分段量之和。
    """
    with connect() as conn:
        trail = []
        for t in conn.execute("SELECT * FROM tickets ORDER BY id").fetchall():
            fills = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, code, qty, price, created_at FROM fills WHERE ticket_id=? ORDER BY id",
                    (t["id"],),
                ).fetchall()
            ]
            fill_total = sum(f["qty"] for f in fills)
            trail.append(
                {
                    "ticket_id": t["id"],
                    "code": t["code"],
                    "qty": t["qty"],
                    "filled_qty": t["filled_qty"],
                    "status": t["status"],
                    "fill_count": len(fills),
                    "fill_total": fill_total,
                    "accounted": abs(t["filled_qty"] - fill_total) <= 1e-9,
                    "fills": fills,
                }
            )
        return trail
