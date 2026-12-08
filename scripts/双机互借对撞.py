#!/usr/bin/env python3
"""双机互借对撞 · 真双线程让两台机器对撞。

用法：
    python3 scripts/双机互借对撞.py [数据目录]

两台机器（本机号 / 邻机号）各开一线程，同一时刻对同一认领席行锁与
同一页差帘隔离列互吸对方水位。其中只有本机持有效禁借证，另一台的证被撕。

判据（只许失败闭）：
- 起跑后不得两头都落账：要么证补全前两台全拒，要么恰好证有效的那台落账；
- 只要有一头没落账，它那截水位不得被抽走，席锁、隔离列、借标也不得留半态；
- 水位与席态必须对得上，真互撞里"半赚"即错。
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

数据目录 = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data-双机对撞")
os.environ["数据目录"] = 数据目录

from app.db import connect, rows  # noqa: E402
from app.modules.邻机禁借页 import diff_iso_col, seat_row_lock  # noqa: E402
from app.seed import 初始化库  # noqa: E402

本机 = "机甲"
邻机 = "机乙"
世代 = 1
真证 = f"证-{本机}-{邻机}-{世代}"
假证 = f"撕-{本机}-{邻机}-{世代}"


def 备场() -> None:
    初始化库()
    con = connect()
    for t in ("认领席", "页差帘", "迁程条", "禁借证", "脏页环"):
        con.execute(f"DELETE FROM {t}")
    con.execute("INSERT OR REPLACE INTO 邻机水位(机号,水位,原刻度) VALUES (?,?,?)", (本机, 4096, 4096))
    con.execute("INSERT OR REPLACE INTO 邻机水位(机号,水位,原刻度) VALUES (?,?,?)", (邻机, 2048, 2048))
    con.execute(
        "INSERT INTO 禁借证(本机号,邻机号,禁借世代,证号,态,水位) VALUES (?,?,?,?,?,?)",
        (本机, 邻机, 世代, 真证, "有效", 0),
    )
    con.execute(
        "INSERT INTO 迁程条(程号,机号,源宿,对端宿,世代,态,禁借灯) "
        "VALUES ('程001',?,?,?,1,'追赶','灭')",
        (本机, "宿甲", "宿乙"),
    )
    con.execute(
        "INSERT INTO 认领席(席号,程号,对端卷号,态,席锁,禁借世代,证号) "
        "VALUES ('席001','程001','卷-宿乙-程001','起','放',0,'')",
    )
    con.execute(
        "INSERT INTO 脏页环(环号,程号,迭代,脏页数,收敛,借标,隔离位) "
        "VALUES ('环001','程001',1,8,'是','灭','放')",
    )
    con.execute(
        "INSERT INTO 页差帘(帘号,程号,本机号,邻机号,禁借世代,证号,源页账,对端页账,差数,"
        "借标,隔离位,水位) VALUES ('帘001','程001',?,?,0,'',4096,4000,96,'灭','放',0)",
        (本机, 邻机),
    )
    con.commit()
    con.close()


def 对撞(闸: threading.Barrier, 果: list, 名: str, 本: str, 邻: str, 证: str) -> None:
    con = connect()
    try:
        闸.wait(timeout=5)
        r = diff_iso_col.立隔离(
            本机号=本, 邻机号=邻, 吸走=256, 禁借世代=世代, 证号=证,
            席号="席001", 帘号="帘001",
        )
        果.append((名, r))
    except Exception as e:  # 真互撞失败时也必须是闭的：异常即未落账
        果.append((名, {"ok": False, "err": f"异常闭：{e}"}))
    finally:
        con.close()


def main() -> int:
    备场()
    原刻 = {}
    con = connect()
    for r in rows(con, "SELECT 机号,水位 FROM 邻机水位"):
        原刻[r["机号"]] = int(r["水位"])
    con.close()

    闸 = threading.Barrier(2)
    果: list = []
    a = threading.Thread(target=对撞, args=(闸, 果, 本机, 本机, 邻机, 真证))
    b = threading.Thread(target=对撞, args=(闸, 果, 邻机, 邻机, 本机, 假证))
    a.start(); b.start(); a.join(); b.join()

    con = connect()
    try:
        水 = {r["机号"]: int(r["水位"]) for r in rows(con, "SELECT 机号,水位 FROM 邻机水位")}
        席 = seat_row_lock.席态(con, 席号="席001")
        帘 = diff_iso_col.寻帘(con, 帘号="帘001")
        灯 = rows(con, "SELECT 禁借灯 FROM 迁程条 WHERE 程号='程001'")[0]["禁借灯"]
    finally:
        con.close()

    落账 = [n for n, r in 果 if r.get("ok")]
    未落 = [n for n, r in 果 if not r.get("ok")]
    # 恰好证有效那台落账；撕证那台必须闭，不得半赚。
    恰一份 = 落账 == [本机]
    # 落账方只许按 256 抽走其邻机（机乙）一截；本机自己的水位不被抽。
    邻按份扣 = 水[邻机] == 原刻[邻机] - (256 if 本机 in 落账 else 0)
    本未被半抽 = 水[本机] == 原刻[本机]
    # 席帘同态，借标随隔离位走，禁借灯随席态走。
    席帘同态 = bool(席) and diff_iso_col.席隔对得上(席, 帘["隔离位"])[0]
    灯对 = (灯 == "亮") == bool(落账)
    判 = {
        "恰一份落账": 恰一份,
        "邻按份扣": 邻按份扣,
        "本水位不被半抽": 本未被半抽,
        "席帘同态": 席帘同态,
        "禁借灯随席": 灯对,
        "对撞结果": [{"机": n, **r} for n, r in 果],
        "水位": 水,
        "席": 席,
        "帘": 帘,
    }
    ok = 恰一份 and 邻按份扣 and 本未被半抽 and 席帘同态 and 灯对
    print({"通过": ok, **判})
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
