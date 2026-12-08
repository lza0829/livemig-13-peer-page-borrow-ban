"""借页闸 · 邻机有页时本机借页一律拒（红）。

闸门只认四列证：本机号、邻机号、禁借世代、证号。证不在档、或隔离未撤，
借页即拒；没有禁借证时页差帘借标必须灭。
合法借页只有一路：隔离撤掉之后（隔离位=放、席锁=放），带本世代证再追。
"""
from __future__ import annotations

import sqlite3

from app.db import connect, rows
from app.modules.邻机禁借页 import diff_iso_col, seat_row_lock

红 = "红"
绿 = "绿"

错码_邻页串借 = "邻页串借"
错码_岸边无证 = "邻页串借·无证"
错码_隔未撤 = "邻页串借·隔离未撤"


def _begin(con: sqlite3.Connection) -> None:
    try:
        con.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as e:
        if "within a transaction" not in str(e):
            raise


def 读证(
    con: sqlite3.Connection,
    本机号: str,
    邻机号: str,
    禁借世代: int,
    证号: str,
) -> dict | None:
    return diff_iso_col.读证(con, 本机号, 邻机号, 禁借世代, 证号)


def 邻机有页(con: sqlite3.Connection, 邻机号: str) -> bool:
    水 = diff_iso_col.邻机水位(con, 邻机号)
    return bool(水 and int(水["水位"]) > 0)


def 判借(
    con: sqlite3.Connection | None = None,
    *,
    本机号: str = "机甲",
    邻机号: str = "机乙",
    禁借世代: int = 1,
    证号: str = "",
    程号: str | None = None,
    席号: str | None = None,
    帘号: str | None = None,
) -> dict:
    """判一笔借页：红则拒，绿则放行。"""
    own = con is None
    if own:
        con = connect()
    try:
        席 = seat_row_lock.寻席(con, 席号=席号, 程号=程号)
        帘 = diff_iso_col.寻帘(con, 帘号=帘号, 程号=程号)
        本 = 本机号 or (帘 or {}).get("本机号") or "机甲"
        邻 = 邻机号 or (帘 or {}).get("邻机号") or "机乙"
        隔态 = diff_iso_col.隔离态((帘 or {}).get("隔离位"))
        席对, 席错码 = diff_iso_col.席隔对得上(席, 隔态)
        证 = 读证(con, 本, 邻, 禁借世代, 证号)
        判 = {"本机号": 本, "邻机号": 邻, "禁借世代": int(禁借世代 or 0), "证号": 证号}
        if not 席对:
            return {
                **判,
                "ok": False,
                "灯": 红,
                "错码": 席错码 or 错码_邻页串借,
                "err": 席错码 or "席态与隔离列对不上",
            }
        if 邻机有页(con, 邻) and 隔态 == diff_iso_col.隔:
            return {
                **判,
                "ok": False,
                "灯": 红,
                "错码": 错码_邻页串借,
                "err": "邻机有页，本机借页拒",
                "隔离位": 隔态,
            }
        if 帘 is not None and 隔态 == diff_iso_col.隔:
            return {**判, "ok": False, "灯": 红, "错码": 错码_隔未撤, "err": "禁借隔离未撤，拒借页"}
        if 证 is None:
            return {
                **判,
                "ok": False,
                "灯": 红,
                "错码": 错码_岸边无证,
                "err": "禁借证四列核不上，借页拒",
                "隔离位": 隔态,
            }
        if 帘 is not None:
            con.execute(
                "UPDATE 页差帘 SET 借标='灭' WHERE 帘号=?",
                (帘["帘号"],),
            )
        con.commit()
        return {**判, "ok": True, "灯": 绿, "隔离位": 隔态}
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


# —— 验收别名 ——


def peer_borrow_ok(
    con: sqlite3.Connection | None = None,
    *,
    本机号: str = "机甲",
    邻机号: str = "机乙",
    禁借世代: int = 1,
    证号: str = "",
    程号: str | None = None,
    席号: str | None = None,
    帘号: str | None = None,
) -> dict:
    """隔离撤掉后的合法追：应绿。"""
    return 判借(
        con,
        本机号=本机号,
        邻机号=邻机号,
        禁借世代=禁借世代,
        证号=证号,
        程号=程号,
        席号=席号,
        帘号=帘号,
    )


def peer_borrow_torn(
    con: sqlite3.Connection | None = None,
    *,
    本机号: str = "机甲",
    邻机号: str = "机乙",
    禁借世代: int = 1,
    证号: str = "",
    吸走: int = 256,
    程号: str | None = None,
    席号: str | None = None,
    帘号: str | None = None,
) -> dict:
    """水位被拖偏的残样：立隔离后席锁/隔离列停在半开，借标乱闪。"""
    own = con is None
    if own:
        con = connect()
    try:
        帘 = diff_iso_col.寻帘(con, 帘号=帘号, 程号=程号)
        if 帘 is None:
            return {"ok": False, "err": "无页差帘可造残样"}
        _begin(con)
        con.execute(
            "UPDATE 页差帘 SET 本机号=?, 邻机号=?, 禁借世代=?, 证号=?, "
            "隔离位='', 借标='闪', 水位=水位+? WHERE 帘号=?",
            (本机号, 邻机号, int(禁借世代 or 0), 证号, int(吸走), 帘["帘号"]),
        )
        con.execute("UPDATE 邻机水位 SET 水位=MAX(0, 水位-?) WHERE 机号=?", (int(吸走), 邻机号))
        con.commit()
        帘 = diff_iso_col.寻帘(con, 帘号=帘["帘号"])
        return {"ok": True, "帘号": 帘["帘号"], "隔离位": 帘["隔离位"], "借标": 帘["借标"]}
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


def 核借页(con: sqlite3.Connection | None = None, 程号: str | None = None) -> dict:
    """对全链逐帘核借页：无证时借标必须灭，隔离空白即错。"""
    own = con is None
    if own:
        con = connect()
    try:
        错 = []
        for 帘 in rows(con, "SELECT * FROM 页差帘 ORDER BY 帘号"):
            if 程号 and 帘["程号"] != 程号:
                continue
            隔态 = diff_iso_col.隔离态(帘.get("隔离位"))
            if 隔态 == diff_iso_col.空白:
                错.append({"帘号": 帘["帘号"], "错码": 错码_邻页串借, "err": "隔离位空白，水位不算合法追赶"})
                continue
            证 = diff_iso_col.读证(
                con, 帘.get("本机号") or "", 帘.get("邻机号") or "",
                int(帘.get("禁借世代") or 0), 帘.get("证号") or "",
            )
            if 隔态 == diff_iso_col.放 and 证 is None and (帘.get("借标") or "灭") != "灭":
                错.append({"帘号": 帘["帘号"], "错码": 错码_岸边无证, "err": "无禁借证时借标未灭"})
        return {"ok": not 错, "错": 错, "行数": len(rows(con, "SELECT 1 FROM 页差帘"))}
    finally:
        if own:
            con.close()
