"""隔离列 · 页差帘隔离列与禁借水位。

隔离列只有两种明态：隔（禁借隔离在位上）与放（隔离已撤、可合法追）。
其余（NULL、空串、空）一律算空白：水位被吸走时隔离位空白，即整笔不算合法追赶。
本模块是隔离列、借标、水位三列的唯一写入口；立隔离/撤隔离都与认领席行锁同事务。
"""
from __future__ import annotations

import sqlite3

from app.db import connect, rows
from app.modules.邻机禁借页 import seat_row_lock

隔 = "隔"
放 = "放"
空白 = "空白"

错码_席隔半开 = "禁借·席隔半开"
错码_无证立隔 = "禁借·水位无证"


def _begin(con: sqlite3.Connection) -> None:
    try:
        con.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as e:
        if "within a transaction" not in str(e):
            raise


def 隔离态(值) -> str:
    if 值 == 隔:
        return 隔
    if 值 == 放:
        return 放
    return 空白


def 寻帘(
    con: sqlite3.Connection,
    *,
    帘号: str | None = None,
    程号: str | None = None,
) -> dict | None:
    if 帘号:
        r = rows(con, "SELECT * FROM 页差帘 WHERE 帘号=?", (帘号,))
        return r[0] if r else None
    if 程号:
        r = rows(con, "SELECT * FROM 页差帘 WHERE 程号=? ORDER BY 帘号 DESC LIMIT 1", (程号,))
        return r[0] if r else None
    r = rows(con, "SELECT * FROM 页差帘 ORDER BY 帘号 DESC LIMIT 1")
    return r[0] if r else None


def 读证(con: sqlite3.Connection, 本机号: str, 邻机号: str, 禁借世代: int, 证号: str) -> dict | None:
    """按本机号、邻机号、禁借世代、证号四列核证。"""
    if not 证号:
        return None
    r = rows(
        con,
        "SELECT * FROM 禁借证 WHERE 本机号=? AND 邻机号=? AND 禁借世代=? AND 证号=?",
        (本机号, 邻机号, int(禁借世代 or 0), 证号),
    )
    return r[0] if r else None


def 席隔对得上(席: dict | None, 隔离位: str) -> tuple[bool, str]:
    """席锁与隔离列必须同态：锁↔隔，放↔放，任何一半都不行。"""
    if 席 is None:
        return False, 错码_席隔半开
    锁态 = 席.get("席锁") or seat_row_lock.放
    隔态 = 隔离态(隔离位)
    if 锁态 == seat_row_lock.锁 and 隔态 != 隔:
        return False, 错码_席隔半开
    if 锁态 == seat_row_lock.放 and 隔态 == 隔:
        return False, 错码_席隔半开
    return True, ""


def 邻机水位(con: sqlite3.Connection, 机号: str) -> dict | None:
    r = rows(con, "SELECT * FROM 邻机水位 WHERE 机号=?", (机号,))
    return r[0] if r else None


def 立隔离(
    con: sqlite3.Connection | None = None,
    *,
    本机号: str = "机甲",
    邻机号: str = "机乙",
    吸走: int = 256,
    禁借世代: int = 1,
    证号: str = "",
    程号: str | None = None,
    席号: str | None = None,
    帘号: str | None = None,
    软管=None,
) -> dict:
    """立隔离：自邻机吸走一截水位，同事务抬席锁、亮禁借灯。

    无禁借证时拒立：水位串了却没有证，整笔错。
    软管：半写注入钩子。事务内写到一半时调用它（脚本用来自杀进程），
    用来证明回写不会停在串抬之后。
    """
    own = con is None
    if own:
        con = connect()
    try:
        _begin(con)
        席 = seat_row_lock.寻席(con, 席号=席号, 程号=程号)
        帘 = 寻帘(con, 帘号=帘号, 程号=程号)
        if 席 is None or 帘 is None:
            con.execute("ROLLBACK")
            return {"ok": False, "错码": 错码_无证立隔, "err": "禁借·水位无证：无席或无页差帘，整笔错"}
        本 = 本机号 or 帘.get("本机号") or "机甲"
        邻 = 邻机号 or 帘.get("邻机号") or "机乙"
        证 = 读证(con, 本, 邻, 禁借世代, 证号)
        if 证 is None:
            con.execute("ROLLBACK")
            return {
                "ok": False,
                "错码": 错码_无证立隔,
                "err": "禁借·水位无证：水位串了却没有禁借证，整笔错",
                "本机号": 本,
                "邻机号": 邻,
                "禁借世代": 禁借世代,
                "证号": 证号,
            }
        水 = 邻机水位(con, 邻)
        if 水 is None:
            con.execute("ROLLBACK")
            return {"ok": False, "错码": 错码_无证立隔, "err": "禁借·水位无证：邻机水位无档"}
        抽 = min(max(0, int(吸走)), int(水["水位"]))
        # 席锁与隔离列同事务落下，不留半开。
        seat_row_lock.锁席(
            con,
            席号=席["席号"],
            禁借世代=禁借世代,
            证号=证号,
        )
        con.execute(
            "UPDATE 页差帘 SET 本机号=?, 邻机号=?, 禁借世代=?, 证号=?, "
            "隔离位=?, 借标=?, 水位=水位+?, 邻机字节估=邻机字节估+? "
            "WHERE 帘号=?",
            (本, 邻, int(禁借世代), 证号, 隔, "闪", 抽, 抽 * 4096, 帘["帘号"]),
        )
        # 脏页环借标跟着亮/闪，与页差帘同一事务。
        con.execute(
            "UPDATE 脏页环 SET 借标='闪', 隔离位=?, 禁借世代=?, 证号=? WHERE 程号=?",
            (隔, int(禁借世代), 证号, 席["程号"]),
        )
        con.execute(
            "UPDATE 邻机水位 SET 水位=MAX(0, 水位-?) WHERE 机号=?",
            (抽, 邻),
        )
        if 软管 is not None:
            # 半写点：帘已抬、邻机水位已降，席灯未落。进程在此被杀即停在串抬之后。
            软管()
        con.execute(
            "UPDATE 迁程条 SET 禁借灯='亮' WHERE 程号=?",
            (席["程号"],),
        )
        con.commit()
        帘 = 寻帘(con, 帘号=帘["帘号"])
        return {"ok": True, "席号": 席["席号"], "帘号": 帘["帘号"], "隔离位": 隔, "水位": 帘["水位"]}
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


def 撤隔离(
    con: sqlite3.Connection | None = None,
    *,
    本机号: str | None = None,
    邻机号: str | None = None,
    程号: str | None = None,
    席号: str | None = None,
    帘号: str | None = None,
) -> dict:
    """撤隔离：把吸走的那截水位回给邻机，席锁同事务放下。

    回写用绝对刻度（原刻度），不是相对量，免得被半截借页拽偏。
    """
    own = con is None
    if own:
        con = connect()
    try:
        _begin(con)
        席 = seat_row_lock.寻席(con, 席号=席号, 程号=程号)
        帘 = 寻帘(con, 帘号=帘号, 程号=程号)
        if 席 is None or 帘 is None:
            con.execute("ROLLBACK")
            return {"ok": False, "err": "无席或无页差帘可撤隔离"}
        本 = 本机号 or 帘.get("本机号")
        邻 = 邻机号 or 帘.get("邻机号")
        券 = int(帘.get("水位") or 0)
        con.execute(
            "UPDATE 页差帘 SET 隔离位=?, 借标='灭', 水位=0, "
            "邻机字节估=MAX(0, 邻机字节估-?) WHERE 帘号=?",
            (放, 券 * 4096, 帘["帘号"]),
        )
        if 邻:
            con.execute(
                "UPDATE 邻机水位 SET 水位=原刻度 WHERE 机号=?",
                (邻,),
            )
        seat_row_lock.放席(con, 席号=席["席号"])
        con.execute("UPDATE 迁程条 SET 禁借灯='灭' WHERE 程号=?", (席["程号"],))
        con.execute(
            "UPDATE 脏页环 SET 借标='灭', 隔离位='放', 禁借世代=0, 证号='' WHERE 程号=?",
            (席["程号"],),
        )
        con.commit()
        帘 = 寻帘(con, 帘号=帘["帘号"])
        return {
            "ok": True,
            "席号": 席["席号"],
            "帘号": 帘["帘号"],
            "本机号": 本,
            "邻机号": 邻,
            "隔离位": 放,
            "席锁": seat_row_lock.放,
            "水位": 0,
        }
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


def 回写水位(con: sqlite3.Connection | None = None, 机号: str | None = None) -> dict:
    """邻机回写水位：写绝对的原刻度，半截借页拽不偏。"""
    own = con is None
    if own:
        con = connect()
    try:
        机 = 机号
        if 机 is None:
            r = rows(con, "SELECT 机号 FROM 邻机水位 ORDER BY 机号 DESC LIMIT 1")
            if not r:
                return {"ok": False, "err": "无邻机水位可回写"}
            机 = r[0]["机号"]
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "UPDATE 邻机水位 SET 水位=原刻度 WHERE 机号=?",
            (机,),
        )
        con.commit()
        r = rows(con, "SELECT * FROM 邻机水位 WHERE 机号=?", (机,))
        return {"ok": True, "机号": 机, "水位": r[0]["水位"], "原刻度": r[0]["原刻度"]}
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


def 导出对(con: sqlite3.Connection | None = None) -> list[dict]:
    """本机号与邻机号成对导出，列序固定：本机号、邻机号、禁借世代、证号。"""
    own = con is None
    if own:
        con = connect()
    try:
        return rows(
            con,
            "SELECT 本机号, 邻机号, 禁借世代, 证号 FROM 禁借证 "
            "ORDER BY 本机号, 邻机号, 禁借世代, 证号",
        )
    finally:
        if own:
            con.close()
