"""验收 · 禁借证半写清。

软管扣到一半就杀掉进程。进程死在半写点后：
- 邻机水位弹回原刻度，半写不能停在串抬之后；
- 席锁、隔离列、借标、禁借灯都不留半态；
- 清完半写再追应绿。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("预置目录", str(ROOT / "fixtures"))

from app.db import connect, rows  # noqa: E402
from app.modules.邻机禁借页 import diff_iso_col, peer_borrow_gate  # noqa: E402
from app.seed import 初始化库  # noqa: E402

本机 = "机甲"
邻机 = "机乙"
禁借世代 = 1
证号 = f"证-{本机}-{邻机}-{禁借世代}"
脚本 = ROOT / "scripts" / "禁借证半写.py"


def _跑半写(数据目录: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["数据目录"] = str(数据目录)
    return subprocess.run(
        [sys.executable, "-I", str(脚本), str(数据目录)],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_半写被杀邻机水位回原刻度(tmp_path, monkeypatch):
    数据目录 = tmp_path / "data"
    monkeypatch.setenv("数据目录", str(数据目录))
    monkeypatch.setenv("预置目录", str(ROOT / "fixtures"))
    初始化库()

    # 软管扣到一半：进程被杀（137），不能顺利跑完。
    p = _跑半写(数据目录)
    assert p.returncode == 137, (p.returncode, p.stdout, p.stderr)

    con = connect()
    try:
        水 = rows(con, "SELECT 机号,水位,原刻度 FROM 邻机水位 ORDER BY 机号")
        帘 = diff_iso_col.寻帘(con)
        席 = rows(con, "SELECT 席锁,禁借世代,证号 FROM 认领席 ORDER BY 席号 DESC LIMIT 1")[0]
        程 = rows(con, "SELECT 禁借灯 FROM 迁程条 WHERE 程号='程001'")[0]
    finally:
        con.close()

    邻水 = [r for r in 水 if r["机号"] == 邻机][0]
    # 半写不能停在串抬之后：水位弹回原刻度。
    assert int(邻水["水位"]) == int(邻水["原刻度"]) == 2048
    # 隔离列、借标、席锁、禁借灯全回落，不留半态。
    assert 帘["隔离位"] == "放"
    assert 帘["借标"] == "灭"
    assert int(帘["水位"]) == 0
    assert 席["席锁"] == "放"
    assert 席["禁借世代"] == 0
    assert 席["证号"] == ""
    assert 程["禁借灯"] == "灭"

    # 清完半写（本来已是原状）再合法追：应绿。
    追 = peer_borrow_gate.peer_borrow_ok(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )
    assert 追["ok"] is True


def test_回写若与半写交错水位仍回原刻度(tmp_path, monkeypatch):
    数据目录 = tmp_path / "data"
    monkeypatch.setenv("数据目录", str(数据目录))
    monkeypatch.setenv("预置目录", str(ROOT / "fixtures"))
    初始化库()

    p = _跑半写(数据目录)
    assert p.returncode == 137

    # 交错：被杀后邻机回写一次绝对原刻度（回写若与半写交错，水位仍回原刻度）。
    回 = diff_iso_col.回写水位(机号=邻机)
    assert 回["ok"] is True
    assert int(回["水位"]) == int(回["原刻度"]) == 2048

    con = connect()
    try:
        水 = diff_iso_col.邻机水位(con, 邻机)
    finally:
        con.close()
    assert int(水["水位"]) == 2048
