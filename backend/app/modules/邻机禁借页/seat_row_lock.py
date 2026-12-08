"""席行锁 · 禁借隔离跟认领席行锁。

席锁只有两态：锁、放。锁席与立隔离必须同进，放席与撤隔离必须同退；
席锁做了一半、隔离列仍放借，即水位与席态对不上，整笔错。
"""
from __future__ import annotations

import sqlite3

from app.db import connect, rows

锁 = "锁"
放 = "放"


def _begin(con: sqlite3.Connection) -> None:
    try:
        con.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as e:
        if "within a transaction" not in str(e):
            raise


def 寻席(con: sqlite3.Connection, *, 席号: str | None = None, 程号: str | None = None) -> dict | None:
    if 席号:
        r = rows(con, "SELECT * FROM 认领席 WHERE 席号=?", (席号,))
        return r[0] if r else None
    if 程号:
        r = rows(con, "SELECT * FROM 认领席 WHERE 程号=? ORDER BY 席号 DESC LIMIT 1", (程号,))
        return r[0] if r else None
    r = rows(con, "SELECT * FROM 认领席 ORDER BY 席号 DESC LIMIT 1")
    return r[0] if r else None


def 锁席(
    con: sqlite3.Connection | None = None,
    *,
    席号: str | None = None,
    程号: str | None = None,
    禁借世代: int = 0,
    证号: str = "",
) -> dict:
    own = con is None
    if own:
        con = connect()
    try:
        _begin(con)
        席 = 寻席(con, 席号=席号, 程号=程号)
        if 席 is None:
            con.execute("ROLLBACK")
            return {"ok": False, "err": "无认领席可锁"}
        con.execute(
            "UPDATE 认领席 SET 席锁=?, 禁借世代=?, 证号=? WHERE 席号=?",
            (锁, int(禁借世代), 证号, 席["席号"]),
        )
        # 只有自掌连接时提交；被事务方（立隔离）调用时随外层事务同进退。
        if own:
            con.commit()
        席 = 寻席(con, 席号=席["席号"])
        return {"ok": True, "席号": 席["席号"], "席锁": 席["席锁"],
                "禁借世代": 席["禁借世代"], "证号": 席["证号"]}
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


def 放席(
    con: sqlite3.Connection | None = None,
    *,
    席号: str | None = None,
    程号: str | None = None,
) -> dict:
    own = con is None
    if own:
        con = connect()
    try:
        _begin(con)
        席 = 寻席(con, 席号=席号, 程号=程号)
        if 席 is None:
            con.execute("ROLLBACK")
            return {"ok": False, "err": "无认领席可放"}
        con.execute("UPDATE 认领席 SET 席锁=? WHERE 席号=?", (放, 席["席号"]))
        if own:
            con.commit()
        return {"ok": True, "席号": 席["席号"], "席锁": 放}
    except Exception:
        con.rollback()
        raise
    finally:
        if own:
            con.close()


def 席态(
    con: sqlite3.Connection | None = None,
    *,
    席号: str | None = None,
    程号: str | None = None,
) -> dict | None:
    own = con is None
    if own:
        con = connect()
    try:
        return 寻席(con, 席号=席号, 程号=程号)
    finally:
        if own:
            con.close()


def 席隔对得上(席: dict | None, 隔离位: str) -> tuple[bool, str]:
    """席锁与隔离列必须同态：锁↔隔，放↔空。"""
    if 席 is None:
        return False, "无认领席，席态不可核"
    锁态 = 席.get("席锁") or 放
    if 锁态 == 锁 and 隔离位 != "隔":
        return False, "席锁已锁而隔离列仍放借"
    if 锁态 == 放 and 隔离位 != "空":
        return False, "席锁已放而隔离列仍隔"
    return True, ""
