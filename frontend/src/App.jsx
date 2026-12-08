import React, { useCallback, useEffect, useMemo, useState } from "react";

const STAGES = [
  { id: "迁程眉", hint: "开程与客机入档" },
  { id: "客机档", hint: "源侧客机名册" },
  { id: "预拷流水", hint: "首轮页流入轨" },
  { id: "脏页环", hint: "迭代追赶到收敛" },
  { id: "切轨窗", hint: "短窗停机切轨" },
  { id: "认领席", hint: "对端起卷认领" },
  { id: "页差帘", hint: "源对端页账" },
  { id: "邻机禁借页", hint: "水位、禁借证与隔离" },
  { id: "迁成核", hint: "四位同票核对" },
];

async function api(path, opts) {
  const r = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  return r.json();
}

function say(path, r) {
  if (!r) return { text: "无应答", bad: true };
  if (r.ok === false && r.err) return { text: r.err, bad: true };
  if (path === "/迁面卸净") return { text: `迁面已卸净 · 世代 ${r.迁面世代 ?? "—"}` };
  if (path === "/纳入客机") return { text: r.msg || `已纳入客机 ${r.纳入 ?? ""}`.trim() };
  if (path === "/开迁程") return { text: `迁程 ${r.程号} 已开 · 预拷 ${r.流水号}` };
  if (path === "/追赶一轮") {
    return {
      text: `第 ${r.迭代} 轮 · 脏页 ${r.脏页数} · ${r.收敛 === "是" ? "已收敛" : "未收敛"}`,
    };
  }
  if (path === "/开窗切轨") return { text: `切轨窗 ${r.窗号} 已合 · 停机 ${r.停机毫秒} ms` };
  if (path === "/对端认领起卷") {
    const pass = r.迁成核?.通过;
    return {
      text: `认领 ${r.席号} · 卷 ${r.对端卷号} · ${pass ? "迁成核通过" : "迁成核未齐"}`,
      bad: !pass,
    };
  }
  if (path === "/立禁借隔离") {
    return r.ok === false
      ? { text: r.err || "禁借隔离未立", bad: true }
      : { text: `隔离已立 · 吸走 ${r.水位} · 席 ${r.席号}`, bad: false };
  }
  if (path === "/撤禁借隔离") {
    return r.ok === false
      ? { text: r.err || "隔离未撤", bad: true }
      : { text: `隔离已撤 · 邻机 ${r.邻机号} 水位回原刻度`, bad: false };
  }
  if (path === "/邻机回写水位") {
    return r.ok === false
      ? { text: r.err || "回写失败", bad: true }
      : { text: `邻机水位回写 ${r.水位} / 原刻度 ${r.原刻度}`, bad: false };
  }
  if (path === "/借页核") {
    return {
      text: r.ok
        ? `借页${r.灯} · ${r.本机号}→${r.邻机号} 放行`
        : `借页${r.灯} · ${r.错码 || "拒"}${r.err ? " · " + r.err : ""}`,
      bad: !r.ok,
    };
  }
  if (path === "/零一主链") {
    const pass = r.迁成核?.通过;
    return {
      text: pass ? `主链跑通 · 程 ${r.迁成核?.程号 || r.开迁?.程号 || ""}` : (r.err || "主链未齐"),
      bad: !pass,
    };
  }
  return { text: "已完成", bad: false };
}

function Sheet({ rows, cols }) {
  if (!rows?.length) return <p className="empty">这一站还没有行</p>;
  return (
    <div className="sheet">
      <table>
        <thead>
          <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>{cols.map((c) => <td key={c}>{String(row[c] ?? "")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [stage, setStage] = useState("迁程眉");
  const [data, setData] = useState(null);
  const [flash, setFlash] = useState({ text: "", bad: false });

  const load = useCallback(async () => {
    const d = await api("/总览");
    setData(d);
  }, []);

  useEffect(() => { load(); }, [load]);

  const act = async (path, body) => {
    const r = await api(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    setFlash(say(path, r));
    await load();
  };

  const 核 = data?.迁成核;

  const panel = useMemo(() => {
    if (!data) return <p className="empty">加载中…</p>;
    if (stage === "迁程眉") {
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/迁面卸净")}>迁面卸净</button>
            <button onClick={() => act("/纳入客机")}>纳入客机</button>
            <button onClick={() => act("/开迁程", { 机号: "机甲", 源宿: "宿甲", 对端宿: "宿乙" })}>开迁程</button>
            <button onClick={() => act("/零一主链")}>一键主链</button>
          </div>
          <Sheet rows={data.迁程} cols={["程号", "机号", "源宿", "对端宿", "世代", "态"]} />
        </>
      );
    }
    if (stage === "客机档") {
      return <Sheet rows={data.客机} cols={["机号", "名文", "内存页估", "态"]} />;
    }
    if (stage === "预拷流水") {
      return <Sheet rows={data.预拷} cols={["流水号", "程号", "轮次", "页数", "字节估"]} />;
    }
    if (stage === "脏页环") {
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/追赶一轮", {})}>追赶一轮</button>
          </div>
          <Sheet rows={data.脏页} cols={["环号", "程号", "迭代", "脏页数", "收敛"]} />
        </>
      );
    }
    if (stage === "切轨窗") {
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/开窗切轨", {})}>开窗切轨</button>
          </div>
          <Sheet rows={data.切轨} cols={["窗号", "程号", "停机毫秒", "态"]} />
        </>
      );
    }
    if (stage === "认领席") {
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/对端认领起卷", {})}>对端认领起卷</button>
          </div>
          <Sheet rows={data.认领} cols={["席号", "程号", "对端卷号", "态"]} />
        </>
      );
    }
    if (stage === "页差帘") {
      return <Sheet rows={data.页差} cols={["帘号", "程号", "源页账", "对端页账", "差数"]} />;
    }
    if (stage === "邻机禁借页") {
      const 席 = data.认领?.at(-1);
      const 帘 = data.页差?.at(-1);
      const 核 = data.借页核;
      return (
        <>
          <div className="ops">
            <button className="primary" onClick={() => act("/立禁借隔离", {})}>立禁借隔离</button>
            <button onClick={() => act("/借页核", {})}>借页核</button>
            <button onClick={() => act("/邻机回写水位", {})}>邻机回写水位</button>
            <button onClick={() => act("/撤禁借隔离", {})}>撤禁借隔离</button>
          </div>
          <p className={`verdict ${核?.ok ? "pass" : "fail"}`}>
            {核?.ok ? "借页核通过 · 无串借" : `借页核未过 · ${核?.错?.[0]?.err || "有待清项"}`}
          </p>
          <div className="meter">
            {[
              ["席锁", 席?.席锁 || "—"],
              ["隔离位", 帘?.隔离位 === "隔" ? "隔" : 帘?.隔离位 === "放" ? "放" : "空白"],
              ["借标", 帘?.借标 || "—"],
              ["禁借灯", data.迁程?.at(-1)?.禁借灯 || "—"],
            ].map(([k, v]) => (
              <div className="cell" key={k}>
                <strong>{k}</strong>
                <span className={v === "隔" || v === "锁" || v === "亮" || v === "闪" ? "fail" : "pass"}>{v}</span>
              </div>
            ))}
          </div>
          <h3 className="subhead">邻机水位</h3>
          <Sheet rows={data.邻机水位} cols={["机号", "水位", "原刻度"]} />
          <h3 className="subhead">禁借证（本机号 · 邻机号 · 禁借世代 · 证号）</h3>
          <Sheet rows={data.禁借证} cols={["本机号", "邻机号", "禁借世代", "证号", "态"]} />
        </>
      );
    }
    if (stage === "迁成核") {
      return (
        <>
          <p className={`verdict ${核?.通过 ? "pass" : "fail"}`}>
            {核?.通过 ? "核对通过" : `未通过 · ${核?.原因 || "迁程未齐"}`}
          </p>
          <div className="meter">
            {[
              ["预拷已入", 核?.预拷已入],
              ["追赶收敛", 核?.追赶收敛],
              ["切轨已合", 核?.切轨已合],
              ["对端已起", 核?.对端已起],
            ].map(([k, v]) => (
              <div className="cell" key={k}>
                <strong>{k}</strong>
                <span className={v ? "pass" : "fail"}>{v ? "是" : "否"}</span>
              </div>
            ))}
          </div>
        </>
      );
    }
    return null;
  }, [stage, data, 核]);

  return (
    <div className="app">
      <aside className="hero">
        <h1 className="brand">活迁</h1>
        <p className="lead">预拷入轨，脏页追赶，短窗切轨，对端起卷。迁程与页账同票可核。</p>
        <nav className="spine" aria-label="迁程站点">
          {STAGES.map((s) => (
            <button
              key={s.id}
              type="button"
              className={s.id === stage ? "active" : ""}
              onClick={() => setStage(s.id)}
            >
              {s.id}
              <span className="hint">{s.hint}</span>
            </button>
          ))}
        </nav>
      </aside>
      <main className="work">
        <div className="work-head">
          <h2>{stage}</h2>
        </div>
        {flash.text ? (
          <p className={`flash${flash.bad ? " bad" : ""}`}>{flash.text}</p>
        ) : (
          <p className="flash" />
        )}
        {panel}
      </main>
    </div>
  );
}
