"""验收 · 撕禁借证再借红。

撕掉禁借证（四列任一列核不上即等于撕票）后再借应红，借标必须灭。
证按本机号、邻机号、禁借世代、证号四列核，错一位即整笔错。
"""
from __future__ import annotations

import os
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


@pytest.fixture()
def 场(tmp_path, monkeypatch):
    monkeypatch.setenv("数据目录", str(tmp_path / "data"))
    monkeypatch.setenv("预置目录", str(ROOT / "fixtures"))
    初始化库()
    from app import service

    service.迁面卸净()
    service.纳入客机()
    return service


def test_撕禁借证再借红(场):
    assert 场.零一主链()["ok"] is True

    # 立隔离吸走一截水位，再撤隔离回到可借的明态。
    置 = diff_iso_col.立隔离(
        本机号=本机, 邻机号=邻机, 吸走=128, 禁借世代=禁借世代, 证号=证号,
    )
    assert 置["ok"] is True
    撤 = diff_iso_col.撤隔离(本机号=本机, 邻机号=邻机)
    assert 撤["ok"] is True

    # 证还在：借页绿。
    assert peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )["灯"] == "绿"

    # 撕证（删掉四列那一行）。
    con = connect()
    try:
        con.execute(
            "DELETE FROM 禁借证 WHERE 本机号=? AND 邻机号=? AND 禁借世代=? AND 证号=?",
            (本机, 邻机, 禁借世代, 证号),
        )
        con.commit()
    finally:
        con.close()

    # 撕证再借：红，无证借标必须灭。
    判 = peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=禁借世代, 证号=证号
    )
    assert 判["ok"] is False
    assert 判["灯"] == "红"
    assert 判["错码"] == "邻页串借·无证"

    con = connect()
    try:
        帘 = diff_iso_col.寻帘(con)
    finally:
        con.close()
    assert 帘["借标"] == "灭"

    # 换一位世代/证号，四列核不上，同样红。
    assert peer_borrow_gate.判借(
        本机号=本机, 邻机号=邻机, 禁借世代=2, 证号=证号
    )["ok"] is False
    assert peer_borrow_gate.判借(
        本机号=本机, 邻机号="机丙", 禁借世代=禁借世代, 证号=证号
    )["ok"] is False

    # 对子导出列序固定：本机号、邻机号、禁借世代、证号。
    con = connect()
    try:
        对 = diff_iso_col.导出对(con)
    finally:
        con.close()
    assert all(
        list(r.keys()) == ["本机号", "邻机号", "禁借世代", "证号"] for r in 对
    )
