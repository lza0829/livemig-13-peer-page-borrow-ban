"""验收 · 邻机借页拒红。

邻机有页时，本机去借应红：认领席、页差帘、脏页环、迁程、迁成核要能同时指认，
借页按禁借证四列读证（本机号、邻机号、禁借世代、证号），席锁与隔离列必须同态。
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("预置目录", str(ROOT / "fixtures"))

from app.db import connect, rows  # noqa: E402
from app.modules.邻机禁借页 import diff_iso_col, peer_borrow_gate, seat_row_lock  # noqa: E402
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


def _帘席(场):
    con = connect()
    try:
        席 = seat_row_lock.席态(con)
        帘 = diff_iso_col.寻帘(con)
        return 席, 帘
    finally:
        con.close()


def _置隔离(场, 吸走=256):
    return diff_iso_col.立隔离(
        本机号=本机, 邻机号=邻机, 吸走=吸走, 禁借世代=禁借世代, 证号=证号,
    )


def test_邻机有页本机借页红(场):
    r = 场.零一主链()
    assert r["ok"] is True
    assert r["迁成核"]["通过"] is True

    置 = _置隔离(场)
    assert 置["ok"] is True, 置
    assert 置["隔离位"] == "隔"

    席, 帘 = _帘席(场)
    # 认领席、页差帘、脏页环、迁程、迁成核同时指认。
    con = connect()
    try:
        程 = rows(con, "SELECT * FROM 迁程条 ORDER BY 程号 DESC LIMIT 1")
        环 = rows(con, "SELECT * FROM 脏页环 ORDER BY 环号 DESC LIMIT 1")
        核 = 场.迁成核(con)
        水 = diff_iso_col.邻机水位(con, 邻机)
    finally:
        con.close()
    assert 席 and 帘 and 程 and 环
    assert 席["程号"] == 帘["程号"] == 程[0]["程号"] == 环[0]["程号"]
    assert 核["程号"] == 席["程号"]
    assert 水 and int(水["水位"]) > 0  # 邻机有页
    assert 帘["隔离位"] == "隔"
    assert 帘["借标"] == "闪"  # 冷却液被吸走时借标可以闪
    assert 帘["隔离位"] != ""  # 隔离位不该空白

    # 本机去借：红（邻机有页，隔离未撤）。
    判 = peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号,
    )
    assert 判["ok"] is False
    assert 判["灯"] == "红"
    assert 判["错码"] in ("邻页串借", "邻页串借·隔离未撤")

    # 借页核不许放账。
    核借 = peer_borrow_gate.核借页()
    assert 核借["ok"] is True  # 隔离在位时属正常禁借态，不算无证串借

    # 冷却液被吸走时借标可以闪，隔离位却不该空白，否则这截水位不算合法追赶。
    con = connect()
    try:
        con.execute("UPDATE 页差帘 SET 隔离位='' WHERE 帘号=?", (帘["帘号"],))
        con.commit()
        空帘 = diff_iso_col.寻帘(con, 帘号=帘["帘号"])
    finally:
        con.close()
    assert diff_iso_col.隔离态(空帘["隔离位"]) == "空白"
    核空 = peer_borrow_gate.核借页()
    assert 核空["ok"] is False
    assert 核空["错"][0]["错码"] == "邻页串借"

    # 席锁做一半、隔离列仍放借：席态与隔离对不上即错。
    con = connect()
    try:
        con.execute("UPDATE 页差帘 SET 隔离位='放' WHERE 帘号=?", (帘["帘号"],))
        con.execute("UPDATE 认领席 SET 席锁='锁' WHERE 席号=?", (席["席号"],))
        con.commit()
        半席 = seat_row_lock.席态(con, 席号=席["席号"])
        半帘 = diff_iso_col.寻帘(con, 帘号=帘["帘号"])
    finally:
        con.close()
    assert diff_iso_col.席隔对得上(半席, 半帘["隔离位"]) == (False, "禁借·席隔半开")
    assert peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )["错码"] == "禁借·席隔半开"
    assert peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )["ok"] is False
