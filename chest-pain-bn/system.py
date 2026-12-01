# -*- coding: utf-8 -*-
"""生成可交互的诊断工作台（单文件、离线）。

页面内嵌模型 CPT，浏览器端用变量消元实时计算后验；
点击证据三态控件即可看到概率、熵、证据权重和「下一个该问什么」的变化。
"""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

CSS = """
:root{--ink:#15202b;--muted:#5b6b7c;--line:#dde5ee;--bg:#f4f7fb;--card:#fff;--teal:#0f766e}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.6 "Noto Sans SC","Microsoft YaHei",system-ui,sans-serif}
header{background:linear-gradient(120deg,#0f766e,#0e7490);color:#fff;padding:18px 24px}
header h1{margin:0;font-size:20px;font-weight:700}
header p{margin:4px 0 0;font-size:12px;color:#ccfbf1}
.layout{display:grid;grid-template-columns:minmax(380px,1fr) minmax(420px,1.15fr);
gap:18px;max-width:1280px;margin:0 auto;padding:18px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;
box-shadow:0 1px 2px rgba(16,24,40,.04)}
.panel h2{font-size:15px;margin:0 0 10px;color:#22384d}
.group{margin:12px 0 4px}
.group b{display:block;font-size:12px;color:#31576f;border-bottom:1px solid var(--line);
padding-bottom:4px;margin-bottom:6px}
.finding{display:flex;align-items:center;justify-content:space-between;gap:10px;
padding:3px 0;border-bottom:1px dashed #eef2f7}
.finding:last-child{border-bottom:none}
.finding .name{font-size:12.5px;color:#33475c}
.seg{display:flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;flex:none}
.seg button{border:0;background:#fff;color:#5b6b7c;font:inherit;font-size:11.5px;
padding:2px 8px;cursor:pointer;border-right:1px solid var(--line)}
.seg button:last-child{border-right:0}
.seg button.on{background:#0f766e;color:#fff}
.seg button.pos.on{background:#0f766e}
.seg button.neg.on{background:#b91c1c}
.toolbar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.toolbar button{border:1px solid #b6c6d6;background:#fff;border-radius:8px;
padding:4px 12px;font:inherit;font-size:12px;cursor:pointer;color:#23415c}
.toolbar button:hover{background:#eef6f6}
.hero-stat{display:flex;gap:14px;flex-wrap:wrap;align-items:baseline;margin:2px 0 10px}
.hero-stat b{font-size:26px;color:var(--teal)}
.posterior .row{display:grid;grid-template-columns:150px 1fr 56px;gap:8px;
align-items:center;margin:5px 0;font-size:12.5px}
.posterior .track{height:16px;background:#eef2f7;border-radius:5px;overflow:hidden}
.posterior .fill{height:100%;background:linear-gradient(90deg,#14b8a6,#0f766e)}
.posterior .row.top .fill{background:linear-gradient(90deg,#f59e0b,#b45309)}
.posterior .pct{text-align:right;font-variant-numeric:tabular-nums;color:#33475c}
.posterior .row.top .pct{color:#b45309;font-weight:700}
.q{border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin:8px 0;background:#fbfdff}
.q b{font-size:12.5px}
.q .gain{float:right;font-size:11px;color:#0f766e;background:#e6fffb;border-radius:999px;padding:0 8px}
.q .branch{font-size:11.5px;color:#41576c;margin-top:3px}
.contrib{font-size:12px;margin:4px 0}
.contrib .bar{height:10px;background:#eef2f7;border-radius:4px;overflow:hidden;margin:2px 0}
.contrib .bar i{display:block;height:100%}
.note{font-size:11.5px;color:var(--muted);margin-top:8px}
.legend{font-size:11.5px;color:var(--muted)}
.warn{background:#fff7ed;border:1px solid #fed7aa;color:#7c2d12;border-radius:8px;
padding:8px 10px;font-size:11.5px;margin-top:10px}
footer{max-width:1280px;margin:0 auto;padding:0 18px 40px;color:var(--muted);font-size:11.5px}
@media(max-width:980px){.layout{grid-template-columns:1fr}.posterior .row{grid-template-columns:120px 1fr 52px}}
"""


def build(results: dict, path: Path) -> None:
    model = results["model"]
    case_data = results["cases"]["main"]
    payload = {
        "model": model,
        "case": {
            "id": case_data["id"],
            "age": case_data["age"],
            "sex": case_data["sex"],
            "assignment": case_data["assignment"],
            "presentation": [item["key"] for item in case_data["presentation"]],
        },
    }
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    title = "急诊胸痛 · 贝叶斯网络诊断工作台"
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{CSS}</style></head>
<body>
<header>
  <h1>{escape(title)}</h1>
  <p>34 个观测节点 · 10 类疾病 · 变量消元精确推理 · 点击三态控件修改证据</p>
</header>
<main class="layout">
  <section class="panel">
    <h2>问诊记录</h2>
    <div class="toolbar">
      <button data-act="triage">分诊状态（5 条阳性）</button>
      <button data-act="full">载入完整病历</button>
      <button data-act="clear">清空证据</button>
    </div>
    <div id="findings"></div>
    <p class="note">「未知」表示没有问 / 没有记录，不参与似然计算；「否」是一个被观测到的阴性结果，会降低相应疾病的概率。数据集里这两者的区别正是本模型最容易误用的地方。</p>
  </section>
  <section class="panel">
    <h2>后验分布</h2>
    <div class="hero-stat"><b id="entropy">–</b><span class="legend">后验熵（bit，越低越确定）</span>
      <span class="legend" id="elim"></span></div>
    <div class="posterior" id="posterior"></div>
    <h2 style="margin-top:16px">证据权重（第一名 vs 第二名）</h2>
    <div id="contrib"></div>
    <h2 style="margin-top:16px">下一个最值得问的问题</h2>
    <div id="questions"></div>
    <div class="warn">教学演示，不构成医疗建议。概率来自 DDXPlus 合成数据的统计规律，不是真实临床风险。</div>
  </section>
</main>
<footer>模型与数据见 reports/chest-pain-bn.html；代码见 chest-pain-bn/。</footer>
<script>
const PAYLOAD = {data};
const MODEL = PAYLOAD.model;
const BASE = PAYLOAD.case;
const K = MODEL.labels.length;
const SHORT = MODEL.labels_short || MODEL.labels;
const DOMAIN = Object.fromEntries(MODEL.features.map(f => [f.key, f.domain]));
const NAMES = Object.fromEntries(MODEL.features.map(f => [f.key, f.names]));
const ZH = Object.fromEntries(MODEL.features.map(f => [f.key, f.zh]));
const GROUPS = ["部位", "性质", "起病", "诱因", "伴随", "病史"];
let evidence = {{}};

function setTriage() {{
  evidence = {{}};
  for (const key of BASE.presentation) evidence[key] = BASE.assignment[key];
  render();
}}
function setFull() {{ evidence = {{...BASE.assignment}}; render(); }}
function setClear() {{ evidence = {{}}; render(); }}

function multiply(f, g) {{
  const vars = [...new Set([...f.vars, ...g.vars])];
  const shared = f.vars.filter(v => g.vars.includes(v));
  const rows = [];
  for (const a of f.rows) for (const b of g.rows) {{
    if (shared.every(v => a.a[v] === b.a[v])) rows.push({{a: {{...a.a, ...b.a}}, p: a.p * b.p}});
  }}
  return {{vars, rows}};
}}
function sumOut(f, variable) {{
  const vars = f.vars.filter(v => v !== variable);
  const map = new Map();
  for (const r of f.rows) {{
    const key = vars.map(v => r.a[v]).join(",");
    const current = map.get(key);
    if (current) current.p += r.p;
    else map.set(key, {{a: Object.fromEntries(vars.map(v => [v, r.a[v]])), p: r.p}});
  }}
  return {{vars, rows: [...map.values()]}};
}}
function infer(evidence) {{
  const factors = [];
  // 疾病先验
  factors.push({{vars: ["Disease"], rows: MODEL.prior.map((p, y) => ({{a: {{Disease: y}}, p}}))}});
  const hidden = [];
  for (const f of MODEL.features) {{
    if (f.key in evidence) {{
      // 已观测：CPT 限制成只含 Disease 的常数因子
      const v = evidence[f.key];
      factors.push({{vars: ["Disease"],
        rows: MODEL.prior.map((_, y) => ({{a: {{Disease: y}}, p: MODEL.cpt[f.key][y][v]}}))}});
    }} else {{
      hidden.push(f.key);
      const rows = [];
      for (let y = 0; y < K; y++) for (let v = 0; v < f.domain.length; v++)
        rows.push({{a: {{Disease: y, [f.key]: v}}, p: MODEL.cpt[f.key][y][v]}});
      factors.push({{vars: ["Disease", f.key], rows}});
    }}
  }}
  let peak = Math.max(...factors.map(f => f.rows.length));
  for (const variable of hidden) {{
    const bucket = factors.filter(f => f.vars.includes(variable));
    const product = bucket.reduce(multiply, {{vars: [], rows: [{{a: {{}}, p: 1}}]}});
    const result = sumOut(product, variable);
    peak = Math.max(peak, product.rows.length);
    for (let i = factors.length - 1; i >= 0; i--) if (factors[i].vars.includes(variable)) factors.splice(i, 1);
    factors.push(result);
  }}
  const final = factors.reduce(multiply, {{vars: [], rows: [{{a: {{}}, p: 1}}]}});
  const z = final.rows.reduce((s, r) => s + r.p, 0);
  const posterior = new Array(K).fill(0);
  for (const r of final.rows) posterior[r.a.Disease] += r.p / z;
  return {{posterior, peak}};
}}
function entropy(p) {{ return -p.reduce((s, x) => x > 0 ? s + x * Math.log2(x) : s, 0); }}
function render() {{
  // 控件
  const host = document.getElementById("findings");
  const frag = [];
  for (const group of GROUPS) {{
    frag.push(`<div class="group"><b>${{group}}</b>`);
    for (const f of MODEL.features.filter(f => f.group === group)) {{
      const current = evidence[f.key];
      const buttons = [`<button data-key="${{f.key}}" data-v="null" class="${{current === undefined ? "on" : ""}}">未知</button>`];
      for (const v of f.domain) {{
        const on = current === v ? "on" : "";
        const cls = v === 0 ? "neg" : "pos";
        buttons.push(`<button data-key="${{f.key}}" data-v="${{v}}" class="${{on}} ${{cls}}">${{f.names[v]}}</button>`);
      }}
      frag.push(`<div class="finding"><span class="name">${{f.zh}}</span><span class="seg">${{buttons.join("")}}</span></div>`);
    }}
    frag.push("</div>");
  }}
  host.innerHTML = frag.join("");

  const {{posterior, peak}} = infer(evidence);
  const order = posterior.map((p, y) => [y, p]).sort((a, b) => b[1] - a[1]);
  const h = entropy(posterior);
  document.getElementById("entropy").textContent = h.toFixed(2);
  document.getElementById("elim").textContent = `消元 ${{MODEL.features.length - Object.keys(evidence).length}} 个隐藏变量，中间因子峰值 ${{peak}} 行`;
  document.getElementById("posterior").innerHTML = order.map(([y, p], i) =>
    `<div class="row ${{i === 0 ? "top" : ""}}"><span>${{SHORT[y]}}</span>
     <span class="track"><span class="fill" style="width:${{(p * 100).toFixed(1)}}%"></span></span>
     <span class="pct">${{(p * 100).toFixed(1)}}%</span></div>`).join("");

  // 证据权重
  const top = order[0][0], second = order[1][0];
  const items = Object.entries(evidence).map(([key, v]) => {{
    const lr = Math.log(MODEL.cpt[key][top][v] / MODEL.cpt[key][second][v]);
    const label = `${{ZH[key]}}＝${{NAMES[key][v]}}`;
    return {{key, label, lr}};
  }}).sort((a, b) => Math.abs(b.lr) - Math.abs(a.lr)).slice(0, 7);
  const peakAbs = Math.max(1, ...items.map(it => Math.abs(it.lr)));
  document.getElementById("contrib").innerHTML = items.map(it => {{
    const color = it.lr >= 0 ? "#0f766e" : "#b45309";
    const width = Math.min(100, Math.abs(it.lr) / peakAbs * 100);
    return `<div class="contrib"><div>${{it.label}} <span style="float:right;color:${{color}}">${{it.lr >= 0 ? "+" : ""}}${{it.lr.toFixed(2)}}</span></div>
      <div class="bar"><i style="width:${{width}}%;background:${{color}}"></i></div></div>`;
  }}).join("") || '<p class="note">还没有观测到任何证据。</p>';

  // 下一个问题（星形结构下用解析式，与变量消元等价）
  const questions = [];
  for (const f of MODEL.features) {{
    if (f.key in evidence) continue;
    let expected = 0;
    const branches = [];
    for (const v of f.domain) {{
      const pv = posterior.reduce((s, p, y) => s + p * MODEL.cpt[f.key][y][v], 0);
      if (pv <= 0) continue;
      const w = posterior.map((p, y) => p * MODEL.cpt[f.key][y][v]);
      const z = w.reduce((a, b) => a + b, 0);
      const branch = w.map(x => x / z);
      const bh = entropy(branch);
      expected += pv * bh;
      const best = branch.map((p, y) => [y, p]).sort((a, b) => b[1] - a[1])[0];
      branches.push({{name: f.names[v], pv, best}});
    }}
    questions.push({{key: f.key, gain: h - expected, branches}});
  }}
  questions.sort((a, b) => b.gain - a.gain);
  document.getElementById("questions").innerHTML = questions.slice(0, 3).map(q => {{
    const lines = q.branches.map(b =>
      `<div class="branch">若答「${{b.name}}」（${{(b.pv * 100).toFixed(0)}}%）→ ${{SHORT[b.best[0]]}} ${{(b.best[1] * 100).toFixed(0)}}%</div>`).join("");
    return `<div class="q"><b>${{ZH[q.key]}}</b><span class="gain">降熵 ${{q.gain.toFixed(2)}} bit</span>${{lines}}</div>`;
  }}).join("");
}}

document.addEventListener("click", event => {{
  const button = event.target.closest("button");
  if (!button) return;
  const act = button.dataset.act;
  if (act === "triage") return setTriage();
  if (act === "full") return setFull();
  if (act === "clear") return setClear();
  const key = button.dataset.key;
  if (!key) return;
  if (button.dataset.v === "null") delete evidence[key];
  else evidence[key] = Number(button.dataset.v);
  render();
}});
setTriage();
// 暴露一个只读调试入口，方便 Node 校验脚本核对推理结果。
globalThis.__BN = {{ infer, setTriage, setFull, setClear, evidence: () => evidence }};
</script>
</body></html>"""
    path.write_text(html, encoding="utf-8")
    print(f"  工作台 -> {path}")
