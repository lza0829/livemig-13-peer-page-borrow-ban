#!/usr/bin/env python3
"""禁借证半写 · 往立隔离里注入半写，软管扣到一半就杀掉进程。

用法：
    python3 scripts/禁借证半写.py [数据目录]

进程在事务内写到一半（帘已抬、邻机水位已降、席灯未落）时被 os._exit 杀掉。
SQLite 事务不提交即回滚，邻机水位弹回原刻度，半写不能停在串抬之后。
进程退出码固定为 137（模拟 SIGKILL），由验收脚本据此判定"死在半写点"。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

数据目录 = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data-半写")
os.environ["数据目录"] = 数据目录

from app.db import connect, rows  # noqa: E402
from app.modules.邻机禁借页 import diff_iso_col  # noqa: E402
from app.seed import 初始化库  # noqa: E402

本机 = "机甲"
邻机 = "机乙"
禁借世代 = 1
证号 = f"证-{本机}-{邻机}-{禁借世代}"


def 备场() -> dict:
    初始化库()
    con = connect()
    con.execute("DELETE FROM 认领席")
    con.execute("DELETE FROM 页差帘")
    con.execute("DELETE FROM 迁程条")
    con.execute("INSERT OR REPLACE INTO 禁借证(本机号,邻机号,禁借世代,证号,态,水位) "
                "VALUES (?,?,?,?,?,?)", (本机, 邻机, 禁借世代, 证号, "有效", 0))
    con.execute("INSERT OR REPLACE INTO 邻机水位(机号,水位,原刻度) VALUES (?,?,?)", (本机, 4096, 4096))
    con.execute("INSERT OR REPLACE INTO 邻机水位(机号,水位,原刻度) VALUES (?,?,?)", (邻机, 2048, 2048))
    con.execute("INSERT INTO 迁程条(程号,机号,源宿,对端宿,世代,态,禁借灯) "
                "VALUES ('程001',?,?,?,1,'追赶','灭')", (本机, "宿甲", "宿乙"))
    con.execute("INSERT INTO 认领席(席号,程号,对端卷号,态,席锁,禁借世代,证号) "
                "VALUES ('席001','程001','卷-宿乙-程001','起','放',0,'')")
    con.execute("INSERT INTO 页差帘(帘号,程号,本机号,邻机号,禁借世代,证号,源页账,对端页账,"
                "差数,借标,隔离位,水位) VALUES ('帘001','程001',?,?,?,?,4096,4000,96,'灭','放',0)",
                (本机, 邻机, 禁借世代, 证号))
    con.commit()
    con.close()
    return {"程号": "程001", "席号": "席001", "帘号": "帘001"}


def 半写定格() -> None:
    """软管扣到一半：进程就地死亡，事务不提交。"""
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(137)


def main() -> int:
    场 = 备场()
    print(f"半写点：席={场['席号']} 帘={场['帘号']} 邻机={邻机} 原刻度=2048 吸走=256", flush=True)
    diff_iso_col.立隔离(
        本机号=本机,
        邻机号=邻机,
        吸走=256,
        禁借世代=禁借世代,
        证号=证号,
        席号=场["席号"],
        帘号=场["帘号"],
        软管=半写定格,
    )
    # 只有软管没扣到时才会到这里；正常路径应当已在半写点被杀。
    con = connect()
    水 = rows(con, "SELECT 水位 FROM 邻机水位 WHERE 机号=?", (邻机,))[0]["水位"]
    con.close()
    print(f"未杀到半写点，邻机水位={水}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
