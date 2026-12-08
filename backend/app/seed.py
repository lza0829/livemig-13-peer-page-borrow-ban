from __future__ import annotations

import os
from pathlib import Path

from app.db import connect, data_dir


DDL = """
CREATE TABLE IF NOT EXISTS 元(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS 客机档(
  机号 TEXT PRIMARY KEY, 名文 TEXT, 内存页估 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 迁程条(
  程号 TEXT PRIMARY KEY, 机号 TEXT, 源宿 TEXT, 对端宿 TEXT, 世代 INTEGER, 态 TEXT,
  禁借灯 TEXT DEFAULT '灭'
);
CREATE TABLE IF NOT EXISTS 预拷流水(
  流水号 TEXT PRIMARY KEY, 程号 TEXT, 轮次 INTEGER, 页数 INTEGER, 字节估 INTEGER
);
CREATE TABLE IF NOT EXISTS 脏页环(
  环号 TEXT PRIMARY KEY, 程号 TEXT, 迭代 INTEGER, 脏页数 INTEGER, 收敛 TEXT,
  借标 TEXT DEFAULT '灭', 隔离位 TEXT DEFAULT '放',
  禁借世代 INTEGER DEFAULT 0, 证号 TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 切轨窗(
  窗号 TEXT PRIMARY KEY, 程号 TEXT, 停机毫秒 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 认领席(
  席号 TEXT PRIMARY KEY, 程号 TEXT, 对端卷号 TEXT, 态 TEXT,
  席锁 TEXT DEFAULT '放', 禁借世代 INTEGER DEFAULT 0, 证号 TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 页差帘(
  帘号 TEXT PRIMARY KEY, 程号 TEXT,
  本机号 TEXT, 邻机号 TEXT, 禁借世代 INTEGER, 证号 TEXT,
  源页账 INTEGER, 对端页账 INTEGER, 差数 INTEGER,
  借标 TEXT DEFAULT '灭', 隔离位 TEXT DEFAULT '放',
  水位 INTEGER DEFAULT 0, 本机字节估 INTEGER DEFAULT 0, 邻机字节估 INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS 禁借证(
  本机号 TEXT NOT NULL, 邻机号 TEXT NOT NULL,
  禁借世代 INTEGER NOT NULL, 证号 TEXT NOT NULL,
  态 TEXT NOT NULL, 水位 INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(本机号, 邻机号, 禁借世代, 证号)
);
CREATE TABLE IF NOT EXISTS 邻机水位(
  机号 TEXT PRIMARY KEY, 水位 INTEGER NOT NULL, 原刻度 INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩名录(名 TEXT PRIMARY KEY);
"""

# 老库补列：CREATE IF NOT EXISTS 不会给既有表加列，缺列时逐列 ALTER。
补列 = {
    "迁程条": [("禁借灯", "TEXT DEFAULT '灭'")],
    "脏页环": [
        ("借标", "TEXT DEFAULT '灭'"),
        ("隔离位", "TEXT DEFAULT '放'"),
        ("禁借世代", "INTEGER DEFAULT 0"),
        ("证号", "TEXT DEFAULT ''"),
    ],
    "认领席": [
        ("席锁", "TEXT DEFAULT '放'"),
        ("禁借世代", "INTEGER DEFAULT 0"),
        ("证号", "TEXT DEFAULT ''"),
    ],
    "页差帘": [
        ("本机号", "TEXT"),
        ("邻机号", "TEXT"),
        ("禁借世代", "INTEGER"),
        ("证号", "TEXT"),
        ("借标", "TEXT DEFAULT '灭'"),
        ("隔离位", "TEXT DEFAULT '放'"),
        ("水位", "INTEGER DEFAULT 0"),
        ("本机字节估", "INTEGER DEFAULT 0"),
        ("邻机字节估", "INTEGER DEFAULT 0"),
    ],
}


def 预置目录() -> Path:
    return Path(os.environ.get("预置目录", str(Path(__file__).resolve().parents[2] / "fixtures")))


def 初始化库() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    con = connect()
    con.executescript(DDL)
    for 表, cols in 补列.items():
        已有 = {r["name"] for r in con.execute(f"PRAGMA table_info({表})")}
        for 列, decl in cols:
            if 列 not in 已有:
                con.execute(f"ALTER TABLE {表} ADD COLUMN {列} {decl}")
    for name in [
        "预拷半截回滚", "同机幂等开迁", "双程争机互斥", "对端离线拒切", "跨宿架构禁迁",
        "迁程世代钉", "脏页顶格拒追", "追赶超时作废", "页账哈希核", "只读迁程禁改",
        "序轮空洞搁置", "忙点停机拒切", "邻机禁借页", "预拷半截收口", "维护冻迁写",
        "内存页容量钉", "封印拒开迁", "机迁卷位", "悬空对端收口", "预拷切轨热切",
        "入口宿钉闸", "同票迁核",
    ]:
        con.execute("INSERT OR IGNORE INTO 空桩名录(名) VALUES (?)", (name,))
    con.execute("INSERT OR IGNORE INTO 元(键,值) VALUES ('迁面世代','0')")
    _置邻机水位(con)
    con.commit()
    con.close()


def _置邻机水位(con) -> None:
    """邻机页水位基线：按预置客机成对落档，原刻度 = 内存页估。

    禁借证按（本机号、邻机号、禁借世代、证号）预置一份，
    本机号与邻机号成对导出；水位串了才有证可核。
    """
    客机 = [r["机号"] for r in con.execute("SELECT 机号 FROM 客机档 ORDER BY 机号")]
    if not 客机:
        客机 = _预置机号()
    for 机 in 客机:
        页 = _预置页估(机)
        con.execute(
            "INSERT OR IGNORE INTO 邻机水位(机号,水位,原刻度) VALUES (?,?,?)",
            (机, 页, 页),
        )
    for 本 in 客机:
        for 邻 in 客机:
            if 本 == 邻:
                continue
            con.execute(
                "INSERT OR IGNORE INTO 禁借证(本机号,邻机号,禁借世代,证号,态,水位) VALUES (?,?,?,?,?,?)",
                (本, 邻, 1, f"证-{本}-{邻}-1", "有效", 0),
            )


def _预置客机() -> list[dict]:
    path = 预置目录() / "预置客机.json"
    if not path.exists():
        return []
    import json

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def _预置机号() -> list[str]:
    return [g["机号"] for g in _预置客机()] or ["机甲", "机乙"]


def _预置页估(机号: str) -> int:
    for g in _预置客机():
        if g.get("机号") == 机号:
            return int(g.get("内存页估", 0))
    return 4096 if 机号 == "机甲" else 2048


