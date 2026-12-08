from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import service
from app.modules.邻机禁借页 import diff_iso_col, peer_borrow_gate, seat_row_lock

api = APIRouter(prefix="/api")


class 开迁体(BaseModel):
    机号: str = "机甲"
    源宿: str = "宿甲"
    对端宿: str = "宿乙"


class 程号体(BaseModel):
    程号: str | None = None


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "活迁"}


@api.get("/总览")
def 总览():
    return service.总览()


@api.get("/迁成核")
def 迁成核():
    return service.迁成核()


@api.post("/迁面卸净")
def 迁面卸净():
    return service.迁面卸净()


@api.post("/纳入客机")
def 纳入客机():
    return service.纳入客机()


@api.post("/开迁程")
def 开迁程(body: 开迁体):
    return service.开迁程(body.机号, body.源宿, body.对端宿)


@api.post("/追赶一轮")
def 追赶一轮(body: 程号体 = 程号体()):
    return service.追赶一轮(body.程号)


@api.post("/开窗切轨")
def 开窗切轨(body: 程号体 = 程号体()):
    return service.开窗切轨(body.程号)


@api.post("/对端认领起卷")
def 对端认领起卷(body: 程号体 = 程号体()):
    return service.对端认领起卷(body.程号)


@api.post("/零一主链")
def 零一主链():
    return service.零一主链()


# —— 邻机禁借页 ——


class 借页体(BaseModel):
    程号: str | None = None
    席号: str | None = None
    帘号: str | None = None
    本机号: str | None = None
    邻机号: str | None = None
    禁借世代: int = 1
    证号: str = ""
    吸走: int = 256


@api.get("/邻机水位")
def 邻机水位():
    return {
        "邻机水位": service.rows(service.connect(), "SELECT * FROM 邻机水位 ORDER BY 机号"),
        "禁借证": diff_iso_col.导出对(),
    }


@api.post("/立禁借隔离")
def 立禁借隔离(body: 借页体 = 借页体()):
    return diff_iso_col.立隔离(
        本机号=body.本机号 or "机甲",
        邻机号=body.邻机号 or "机乙",
        吸走=body.吸走,
        禁借世代=body.禁借世代,
        证号=body.证号,
        程号=body.程号,
        席号=body.席号,
        帘号=body.帘号,
    )


@api.post("/撤禁借隔离")
def 撤禁借隔离(body: 借页体 = 借页体()):
    return diff_iso_col.撤隔离(
        本机号=body.本机号,
        邻机号=body.邻机号,
        程号=body.程号,
        席号=body.席号,
        帘号=body.帘号,
    )


@api.post("/邻机回写水位")
def 邻机回写水位(body: 借页体 = 借页体()):
    return diff_iso_col.回写水位(机号=body.邻机号)


@api.post("/借页核")
def 借页核(body: 借页体 = 借页体()):
    return peer_borrow_gate.判借(
        本机号=body.本机号 or "机甲",
        邻机号=body.邻机号 or "机乙",
        禁借世代=body.禁借世代,
        证号=body.证号,
        程号=body.程号,
        席号=body.席号,
        帘号=body.帘号,
    )


@api.get("/禁借灯")
def 禁借灯():
    con = service.connect()
    try:
        return {
            "席": seat_row_lock.席态(con),
            "帘": diff_iso_col.寻帘(con),
            "禁借证": diff_iso_col.导出对(con),
        }
    finally:
        con.close()
