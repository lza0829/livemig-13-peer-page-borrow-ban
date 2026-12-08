"""验收 · 隔离后合法追。

邻机有页时借页拒红 → 读证 → 撤隔离（席锁同放）→ 带证合法追应绿。
冷却液被吸走时借标可以闪，隔离位却不该空白，否则这截水位不算合法追赶。
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("预置目录", str(ROOT / "fixtures"))

from app.db import connect  # noqa: E402
from app.modules.邻机禁借页 import diff_iso_col, peer_borrow_gate  # noqa: E402
from app.seed import 初始化库  # noqa: E402

本机 = "机甲"
邻机 = "机乙"
禁借世代 = 1
证号 = f"证-{本机}-{邻机}-{禁借世代}"


@pytest.fixture()
def 场(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path / "data"))
    monkeypatch.setenv("预置目录", str(ROOT / "fixtures"))
    初始化库()
    from app import service

    service.迁面卸净()
    service.纳入客机()
    return service


def test_隔离撤掉后合法追绿(场):
    assert 场.零一主链()["ok"] is True

    # 1) 立隔离：吸走一截邻机水位，席锁同抬，隔离列置隔。
    置 = diff_iso_col.立隔离(
        本机号=本机, 邻机号=邻机, 吸走=256, 禁借世代=禁借世代, 证号=证号,
    )
    assert 置["ok"] is True, 置

    con = connect()
    try:
        帘 = diff_iso_col.寻帘(con)
        水 = diff_iso_col.邻机水位(con, 邻机)
    finally:
        con.close()
    assert 帘["隔离位"] == "隔"
    assert int(帘["水位"]) == 256  # 吸走的一截
    assert int(水["水位"]) == int(水["原刻度"]) - 256

    # 2) 隔离在位时本机借页红。
    assert peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )["ok"] is False

    # 3) 撤隔离：水位回给邻机，席锁同放。
    撤 = diff_iso_col.撤隔离(本机号=本机, 邻机号=邻机)
    assert 撤["ok"] is True, 撤
    assert 撤["隔离位"] == "放"
    assert 撤["席锁"] == "放"

    con = connect()
    try:
        帘 = diff_iso_col.寻帘(con)
        水 = diff_iso_col.邻机水位(con, 邻机)
        席 = 场.rows(con, "SELECT 席锁 FROM 认领席 ORDER BY 席号 DESC LIMIT 1")[0]
    finally:
        con.close()
    assert 帘["隔离位"] == "放"
    assert int(帘["水位"]) == 0
    assert int(水["水位"]) == int(水["原刻度"])  # 弹回原刻度
    assert 席["席锁"] == "放"

    # 4) 隔离撤掉后再合法追：应绿。
    追 = peer_borrow_gate.peer_borrow_ok(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )
    assert 追["ok"] is True
    assert 追["灯"] == "绿"

    # 5) 隔离位空白（不是明态隔/放）时，这截水位不算合法追赶。
    con = connect()
    try:
        con.execute("UPDATE 页差帘 SET 隔离位='' WHERE 帘号=?", (帘["帘号"],))
        con.commit()
        空帘 = diff_iso_col.寻帘(con, 帘号=帘["帘号"])
    finally:
        con.close()
    assert diff_iso_col.隔离态(空帘["隔离位"]) == "空白"
    assert peer_borrow_gate.核借页()["ok"] is False
