# 活迁 · livemig

预拷页入轨 → 脏页追赶 → 停机切轨 → 对端起卷认领 → 迁移账与页账对拍

- 前端 http://127.0.0.1:7950
- 接口 http://127.0.0.1:12950

## 邻机禁借页

邻机页水位（冷却液）禁止被本机借用。追赶时若从邻机吸走一截水位：

- 必须有**禁借证**，按 `本机号 · 邻机号 · 禁借世代 · 证号` 四列核；水位串了却没有证，整笔错。
- 认领席行锁与页差帘隔离列同进同退：席锁做一半、隔离列仍放借，即席态与水位对不上，整笔错。
- 隔立在位时本机借页一律**红**；撤隔离后再带证合法追**绿**；撕掉证再借一律红。
- 冷却液被吸走时借标可以闪，隔离位却不该空白——空白即不算合法追赶。
- 邻机回写水位写**绝对原刻度**，不被本机半截借页拽偏；软管扣到一半杀进程，水位弹回原刻度。

实现：

- `backend/app/modules/邻机禁借页/peer_borrow_gate.py` — 借页闸（`判借`、`peer_borrow_ok`、`peer_borrow_torn`）。
- `backend/app/modules/邻机禁借页/seat_row_lock.py` — 认领席行锁（`锁席`、`放席`、`席态`）。
- `backend/app/modules/邻机禁借页/diff_iso_col.py` — 隔离列与水位（`立隔离`、`撤隔离`、`回写水位`、`导出对`）。

脚本：

- `scripts/双机互借对撞.py` — 真双线程互撞，只许失败闭。
- `scripts/禁借证半写.py` — 往立隔离里注入半写，半路杀进程（退出码 137）。

验收：

- `backend/tests/test_邻机借页拒红.py`
- `backend/tests/test_隔离后合法追.py`
- `backend/tests/test_禁借证半写清.py`
- `backend/tests/test_撕禁借证再借红.py`

```bash
cd backend && python -m pytest tests
python3 scripts/双机互借对撞.py
```
