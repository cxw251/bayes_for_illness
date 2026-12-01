# -*- coding: utf-8 -*-
"""生成静态实验报告（单文件 HTML，离线可看）。

报告结构：
  1. 结论卡片与病例演示
  2. 变量构造与证据指纹热图
  3. 条件独立检验与 TAN 对照
  4. 留出集评估与混淆矩阵
  5. 局限与复现说明
"""
from __future__ import annotations

import html
import math
from pathlib import Path

from features import BY_KEY


def zh(key: str) -> str:
    feature = BY_KEY.get(key)
    return feature.zh if feature else key

# 混淆矩阵和图表里用短名，避免中文长名把表格撑破。
ABBR = ["ACS", "不稳定心绞痛", "稳定心绞痛", "心包炎", "心肌炎",
        "肺栓塞", "气胸", "GERD", "食管破裂", "惊恐发作"]

GROUPS = ["部位", "性质", "起病", "诱因", "伴随", "病史"]

CSS = """
:root{--ink:#15202b;--muted:#5b6b7c;--line:#dde5ee;--bg:#f6f8fb;--card:#fff;
--teal:#0f766e;--teal-soft:#ccfbf1;--amber:#b45309;--red:#b91c1c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.75 "Noto Sans SC","Microsoft YaHei",system-ui,-apple-system,sans-serif}
main{max-width:1060px;margin:0 auto;padding:36px 20px 80px}
h1{font-size:30px;line-height:1.25;margin:0 0 8px}
h2{font-size:21px;margin:46px 0 12px;padding-top:16px;border-top:1px solid var(--line)}
section>h2:first-child{margin-top:0;padding-top:0;border-top:0}
h3{font-size:16px;margin:26px 0 10px}
p{margin:8px 0}
small,.muted{color:var(--muted)}
.lede{font-size:16px;color:#33475c}
.badges{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 6px}
.badge{background:#e8eef6;border:1px solid var(--line);border-radius:999px;
padding:2px 12px;font-size:13px;color:#31465c}
.notice{background:#fff7ed;border:1px solid #fed7aa;border-radius:10px;
padding:10px 14px;font-size:13px;color:#7c2d12}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}
.stat b{display:block;font-size:24px;color:var(--teal);line-height:1.2}
.stat span{font-size:12px;color:var(--muted)}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;
padding:22px 26px;margin:18px 0;box-shadow:0 1px 2px rgba(16,24,40,.03)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:start}
.card{background:#fbfcfe;border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card h4{margin:0 0 6px;font-size:14px;color:#33475c}
.pill{display:inline-block;background:#eef4fb;border-radius:999px;padding:1px 9px;
font-size:12px;margin:2px 4px 2px 0;color:#2c4058}
.bar{position:relative;height:22px;background:#edf1f6;border-radius:6px;overflow:hidden;
margin:3px 0}
.bar>i{position:absolute;inset:0 auto 0 0;
background:linear-gradient(90deg,rgba(20,184,166,.55),rgba(15,118,110,.55))}
.bar>span{position:relative;padding-left:8px;font-size:12px;line-height:22px;color:#123;
font-weight:500;text-shadow:0 1px 0 rgba(255,255,255,.75)}
.bar.light>span{color:#33475c}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:12px}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.matrix td{text-align:center;padding:5px 4px;border:1px solid #fff;color:#0b3b38}
.matrix th{text-align:center;font-size:11px}
.matrix td.rowhead,.matrix th.rowhead{text-align:left;font-size:12px;color:var(--ink);width:92px}
.hm td{text-align:center;font-size:11px;padding:3px 2px;border:1px solid #fff;color:#123}
.hm th{text-align:center;font-size:11px}
.hm td.feat{text-align:left;font-size:12px;white-space:nowrap;color:var(--ink)}
.hm tr.group td{background:#eef2f7;font-size:11px;color:var(--muted);text-align:left;
padding:3px 6px;font-weight:600}
.dag{display:flex;flex-direction:column;align-items:center;gap:0;margin:10px 0 4px}
.dag-hub{background:#0f766e;color:#fff;border-radius:12px;padding:10px 26px;
font-weight:700;font-size:15px;text-align:center;box-shadow:0 4px 10px rgba(15,118,110,.25)}
.dag-hub small{display:block;font-weight:400;color:#ccfbf1;font-size:11px}
.dag-stem{width:1px;height:22px;background:#9db4c8}
.dag-groups{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;width:100%}
.dag-group{border:1px dashed #b9c9da;border-radius:10px;padding:8px 6px;background:#fbfdff}
.dag-group b{display:block;font-size:12px;color:#31576f;margin-bottom:4px;text-align:center}
.dag-group span{display:block;font-size:11px;line-height:1.55;color:#41576c;text-align:center}
.note{background:#f0fdfa;border-left:3px solid #14b8a6;padding:10px 14px;border-radius:6px;
font-size:14px;margin:14px 0}
.warn{background:#fef2f2;border-left:3px solid #ef4444;padding:10px 14px;border-radius:6px;
font-size:14px;margin:14px 0}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:13px}
.kv dt{color:var(--muted)}.kv dd{margin:0}
details{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:10px 0}
summary{cursor:pointer;font-size:13px;color:#31576f}
code{background:#eef2f7;border-radius:4px;padding:1px 5px;font-size:12.5px}
pre{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;overflow:auto;
font-size:12.5px;line-height:1.6}
footer{color:var(--muted);font-size:12px;margin-top:50px;text-align:center}
@media(max-width:820px){.stats{grid-template-columns:repeat(2,1fr)}
.dag-groups{grid-template-columns:repeat(3,1fr)}.grid2{grid-template-columns:1fr}}
@media print{body{background:#fff}section{box-shadow:none;break-inside:avoid}}
"""


def esc(value) -> str:
    return html.escape(str(value))


def pct(value: float, digits=1) -> str:
    return f"{value * 100:.{digits}f}%"


def pct_smart(value: float, digits=1) -> str:
    """接近 1 的概率不写成 100.00%，避免把「极高」误读成「确定」。"""
    if value >= 0.99995:
        return ">99.99%"
    return f"{value * 100:.{digits}f}%"


def bar(value: float, label: str, light=False) -> str:
    width = max(0.0, min(1.0, value)) * 100
    return (
        f'<div class="bar{" light" if light else ""}"><i style="width:{width:.1f}%"></i>'
        f'<span>{esc(label)}</span></div>'
    )


def posterior_block(items, digits=1, limit=4) -> str:
    return "".join(
        bar(p, f"{esc(name)} {pct(p, digits)}", light=True)
        for name, p in items[:limit]
    )


# ---------------------------------------------------------------------------
# 结构示意图
# ---------------------------------------------------------------------------
def dag_html(features: list[dict]) -> str:
    groups = []
    for group in GROUPS:
        names = [feature["zh"] for feature in features if feature["group"] == group]
        groups.append(
            f'<div class="dag-group"><b>{esc(group)}</b>'
            + "".join(f"<span>{esc(name)}</span>" for name in names)
            + "</div>"
        )
    return (
        '<div class="dag"><div class="dag-hub">Disease（10 类）<small>单一疾病节点，互斥分类</small></div>'
        '<div class="dag-stem"></div><div class="dag-groups">'
        + "".join(groups)
        + "</div></div>"
        '<p class="muted" style="font-size:12px">示意：每个观测变量都有一条来自 Disease 的有向边；'
        '分组框只是排版折叠，不是额外节点。风险因素在本模型里也作为观测（子节点），'
        '因此箭头表达的是生成式似然而非因果方向。</p>'
    )


# ---------------------------------------------------------------------------
# 证据指纹热图
# ---------------------------------------------------------------------------
def heatmap_html(model: dict) -> str:
    features = model["features"]
    cpt = model["cpt"]
    labels = model["labels"]
    head = "".join(f"<th>{esc(ABBR[y])}</th>" for y in range(len(labels)))
    rows = []
    for group in GROUPS:
        rows.append(
            f'<tr class="group"><td colspan="{len(labels) + 1}">{esc(group)}</td></tr>'
        )
        for feature in features:
            if feature["group"] != group:
                continue
            key = feature["key"]
            # 二值变量取 P(是|疾病)，序数变量取最高一档（骤发）。
            index = len(feature["domain"]) - 1
            cells = []
            for y in range(len(labels)):
                value = cpt[key][y][index]
                alpha = 0.06 + 0.75 * min(1.0, value / 0.92)
                cells.append(
                    f'<td style="background:rgba(13,148,136,{alpha:.2f})">{value * 100:.0f}</td>'
                )
            rows.append(
                f'<tr><td class="feat">{esc(feature["zh"])}</td>' + "".join(cells) + "</tr>"
            )
    return (
        '<table class="hm"><thead><tr><th class="feat">变量 · P(阳性 | 疾病) %</th>'
        + head
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
        '<p class="muted" style="font-size:12px">行是 34 个观测变量，列是 10 个疾病；'
        '数值是训练集中该变量为「是」的条件概率（百分比）。颜色越深，说明这条证据对该病越常见。'
        '可以看到数据被组织成近乎“每病一组特征”的结构：例如反酸烧心只出现在 GERD，'
        '肢体肿胀只出现在肺栓塞。</p>'
    )


# ---------------------------------------------------------------------------
# 指标与混淆矩阵
# ---------------------------------------------------------------------------
def metric_table(evaluation: dict) -> str:
    rows = [
        ("主模型：34 观测 + 疾病", evaluation["main"], "本作业的星形贝叶斯网络"),
        ("TAN（学习结构）", evaluation["tan"], "每个症状多一个症状父节点"),
        ("消融：仅症状（24 个）", evaluation["symptoms_only"], "去掉 9 个病史/危险因素"),
        ("消融：仅病史（9 个）", evaluation["risk_only"], "只用危险因素分类"),
        ("先验基线", evaluation["prior_only"], "不看任何证据，只猜最高频类"),
    ]
    body = []
    for name, metric, note in rows:
        if not metric:
            continue
        best = " style=\"background:#f0fdfa;font-weight:600\"" if name.startswith("主模型") else ""
        body.append(
            f"<tr{best}><td>{esc(name)}<br><small>{esc(note)}</small></td>"
            f'<td class="num">{pct(metric["accuracy"])}</td>'
            f'<td class="num">{pct(metric["macro_f1"])}</td>'
            f'<td class="num">{metric["log_loss"]:.4f}</td>'
            f'<td class="num">{pct(metric["top3"])}</td></tr>'
        )
    return (
        '<table><thead><tr><th>模型</th><th class="num">准确率</th>'
        '<th class="num">宏 F1</th><th class="num">对数损失</th>'
        '<th class="num">Top-3</th></tr></thead><tbody>'
        + "".join(body)
        + "</tbody></table>"
    )


def confusion_html(metric: dict) -> str:
    matrix = metric["matrix"]
    labels = [ABBR[i] for i in range(len(matrix))]
    head = "".join(f"<th>{esc(name)}</th>" for name in labels)
    body = []
    for i, row in enumerate(matrix):
        total = sum(row) or 1
        cells = []
        for j, count in enumerate(row):
            share = count / total
            if i == j:
                color = f"rgba(13,148,136,{0.15 + 0.8 * share:.2f})"
            else:
                color = f"rgba(220,38,38,{min(0.9, share * 3.2):.2f})" if count else "#f8fafc"
            cells.append(f'<td style="background:{color}">{count}</td>')
        body.append(
            f'<tr><td class="rowhead">{esc(labels[i])}</td>' + "".join(cells) + "</tr>"
        )
    return (
        '<table class="matrix"><thead><tr><th class="rowhead">真实 \\ 预测</th>'
        + head
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def per_class_table(metric: dict) -> str:
    rows = "".join(
        f'<tr><td>{esc(item["label"])}</td><td class="num">{item["support"]}</td>'
        f'<td class="num">{pct(item["precision"])}</td>'
        f'<td class="num">{pct(item["recall"])}</td>'
        f'<td class="num">{pct(item["f1"])}</td></tr>'
        for item in metric["per_class"]
    )
    return (
        '<table><thead><tr><th>疾病</th><th class="num">测试例数</th>'
        '<th class="num">精确率</th><th class="num">召回率</th>'
        f'<th class="num">F1</th></tr></thead><tbody>{rows}</tbody></table>'
    )


# ---------------------------------------------------------------------------
# 病例
# ---------------------------------------------------------------------------
def entropy_svg(steps: list[dict]) -> str:
    width, height = 620, 130
    top_bits = 3.32
    n = len(steps)
    points = []
    for i, step in enumerate(steps):
        x = 34 + i * (width - 68) / max(1, n - 1)
        y = height - 24 - (step["entropy"] / top_bits) * (height - 48)
        points.append((x, y, step))
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in points)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#0f766e"/>'
                   for x, y, _ in points)
    labels = "".join(
        f'<text x="{x:.1f}" y="{height - 6}" font-size="10" fill="#5b6b7c" '
        f'text-anchor="middle">{i}</text>'
        for i, (x, _, _) in enumerate(points)
    )
    grid = "".join(
        f'<line x1="30" y1="{y:.1f}" x2="{width - 20}" y2="{y:.1f}" stroke="#e6ecf3"/>'
        f'<text x="2" y="{y + 3:.1f}" font-size="9" fill="#8a9aab">{value}</text>'
        for value, y in [(0, height - 24), (1, height - 24 - (height - 48) / top_bits),
                         (2, height - 24 - 2 * (height - 48) / top_bits),
                         (3.32, height - 24 - (height - 48))]
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="后验熵随证据增加而下降">{grid}'
        f'<polyline points="{polyline}" fill="none" stroke="#0f766e" stroke-width="2.5"/>'
        f"{dots}{labels}</svg>"
        '<p class="muted" style="font-size:12px">横轴是问诊步骤（0 = 先验），纵轴是后验熵（bit）。'
        '10 类均匀分布时熵为 log₂10 ≈ 3.32；熵越低，模型越确定。</p>'
    )


def contribution_html(case_data: dict) -> str:
    items = case_data["contributions"]["contributions"][:10]
    peak = max((abs(item["log_ratio"]) for item in items), default=1.0)
    rows = []
    for item in items:
        share = abs(item["log_ratio"]) / peak * 100
        color = "#0f766e" if item["log_ratio"] >= 0 else "#b45309"
        rows.append(
            f'<tr><td>{esc(item["text"])}</td>'
            f'<td class="num">{item["log_ratio"]:+.2f}</td>'
            f'<td style="width:55%"><div class="bar"><i style="width:{share:.1f}%;'
            f'background:{color}"></i></div></td></tr>'
        )
    total = case_data["contributions"]["total_log_odds"]
    top_positive = max(items, key=lambda item: item["log_ratio"])
    top_negative = min(items, key=lambda item: item["log_ratio"])
    return (
        '<table><thead><tr><th>证据（完整病历，按贡献绝对值取前 10）</th>'
        '<th class="num">log 似然比</th><th>贡献方向</th></tr></thead><tbody>'
        + "".join(rows)
        + f'</tbody></table>'
        f'<p class="muted" style="font-size:12px">'
        f'对数几率 = log[P(第一名 | 完整病历) / P(第二名 | 完整病历)]。'
        f'把 34 个观测的贡献相加再加先验几率，正好等于最终对数几率 {total:+.2f}。'
        f'最大支持项是「{esc(top_positive["text"])}」({top_positive["log_ratio"]:+.2f})，'
        f'最大反对项是「{esc(top_negative["text"])}」({top_negative["log_ratio"]:+.2f})。'
        f'阴性发现同样参与计算：某个疾病的特征被否掉，就是在削弱这个疾病。</p>'
    )


def next_question_html(case_data: dict) -> str:
    cards = []
    for item in case_data["next_questions"][:3]:
        branches = "".join(
            f'<div style="margin:3px 0">若答「{esc(branch["name"])}」'
            f'（先验 {pct(branch["probability"])}）→ '
            + "、".join(f"{esc(name)} {pct(prob)}" for name, prob in branch["top"])
            + "</div>"
            for branch in item["branches"]
        )
        cards.append(
            f'<div class="card"><h4>{esc(item["text"])} '
            f'<span class="pill">期望降熵 {item["gain"]:.2f} bit</span></h4>{branches}</div>'
        )
    return "".join(cards)


def case_narrative(case_data: dict, title: str) -> str:
    steps = case_data["steps"]
    presentation = case_data["posterior"]
    full = case_data["full_posterior"]
    biggest = max(range(1, len(steps)), key=lambda i: steps[i]["delta_entropy"])
    step = steps[biggest]
    added = step["added"]["text"] if step["added"] else "先验"
    next_item = case_data["next_questions"][0]
    answered_value = case_data["assignment"].get(next_item["key"])
    answer_name = next(
        (branch["name"] for branch in next_item["branches"]
         if branch["value"] == answered_value), None
    )
    answer_sentence = ""
    if answer_name is not None:
        answer_sentence = (
            f"完整病历里这个问题答「{esc(answer_name)}」，"
            f"加入后第一名变为 <strong>{esc(full[0][0])} {pct_smart(full[0][1], 2)}</strong>。"
        )
    return (
        f"<p>{case_data['age']} 岁"
        f"{'男' if case_data['sex'] == 'M' else '女'}性，测试集 {esc(case_data['id'])}，"
        f"金标准为 <strong>{esc(case_data['gold'])}</strong>。"
        f"现场先采集到 {len(case_data['presentation'])} 条阳性发现："
        + "、".join(esc(item["text"]) for item in case_data["presentation"])
        + f"。此时模型给出 <strong>{esc(presentation[0][0])} {pct(presentation[0][1])}</strong>、"
        f"{esc(presentation[1][0])} {pct(presentation[1][1])}，"
        f"后验熵 {case_data['entropy']:.2f} bit。"
        f"信息价值最高的下一个问题是「{esc(next_item['text'])}」，"
        f"期望再降 {next_item['gain']:.2f} bit 不确定性。"
        + answer_sentence
        + "</p>"
        f"<p>把「{esc(added)}」加进来时熵下降最多（{step['delta_entropy']:.2f} bit）。"
        f"用完整病历（含全部阴性发现）推断，后验为 "
        f"<strong>{esc(full[0][0])} {pct_smart(full[0][1], 2)}</strong>、"
        f"{esc(full[1][0])} {pct_smart(full[1][1], 2)}，熵 {case_data['full_entropy']:.2f} bit。</p>"
    )


def case_section(case_data: dict, title: str) -> str:
    frames = "".join(
        f'<tr><td>{i}</td><td>{esc(step["added"]["text"]) if step["added"] else "先验"}'
        f'</td><td>{posterior_block(step["posterior"], 1, 3)}</td>'
        f'<td class="num">{step["entropy"]:.2f}</td>'
        f'<td class="num">{step["delta_entropy"]:+.2f}</td></tr>'
        for i, step in enumerate(case_data["steps"])
    )
    return (
        "<section>"
        f"<h2>{esc(title)}</h2>"
        + case_narrative(case_data, title)
        + '<div class="grid2"><div class="card"><h4>已采集的证据</h4>'
        + "".join(f'<span class="pill">{esc(item["text"])}</span>'
                  for item in case_data["presentation"])
        + f'<p class="muted" style="font-size:12px;margin-top:10px">'
          f'其余 {34 - len(case_data["presentation"])} 个变量仍是「未知」，'
          f'不参与似然计算。模型不会把没问到的症状当作阴性——这正是它与'
          f'「完整病历」评估协议的区别。</p>'
        + '</div><div class="card"><h4>下一个该问什么（按信息价值排序）</h4>'
        + next_question_html(case_data)
        + "</div></div>"
        "<h3>逐步后验：每加一条证据，概率如何移动</h3>"
        '<table><thead><tr><th>步骤</th><th>新增发现</th><th>后验（前 3）</th>'
        '<th class="num">熵</th><th class="num">Δ熵</th></tr></thead><tbody>'
        + frames
        + "</tbody></table>"
        + entropy_svg(case_data["steps"])
        + "<h3>证据权重：为什么是它领先</h3>"
        + contribution_html(case_data)
        + "<h3>完整病历</h3>"
        + '<p class="muted">原始证据代码：'
        + esc(" ".join(case_data["raw_codes"]))
        + "</p>"
        + '<p>数据集的约定是「未出现的二值证据记为阴性」，因此完整病历里既有阳性也有大量阴性。'
        "把全部 34 个变量代入变量消元，得到上面的完整后验。"
        "这也说明模型的高准确率依赖完整的问诊记录，而不是只看主诉。</p>"
        "</section>"
    )


# ---------------------------------------------------------------------------
# 结构、评估与限制
# ---------------------------------------------------------------------------
def structure_section(results: dict) -> str:
    structure = results["structure"]
    if not structure:
        return ""
    stats = structure["stats"]
    highlights = "".join(
        f'<tr><td>{esc(zh(item["a"]))} ↔ {esc(zh(item["b"]))}</td>'
        f'<td class="num">{item["mi"]:.3f}</td>'
        f'<td class="num">{item["cmi"]:.5f}</td>'
        f'<td>{("边缘相关强，但给定疾病后几乎独立" if item["mi"] > 0.05 and item["cmi"] < 0.01 else "条件独立假设基本成立")}</td></tr>'
        for item in structure["highlights"]
    )
    top_pairs = "".join(
        f'<tr><td>{esc(zh(item["a"]))}</td><td>{esc(zh(item["b"]))}</td>'
        f'<td class="num">{item["mi"]:.3f}</td><td class="num">{item["cmi"]:.5f}</td></tr>'
        for item in structure["top_mi"][:8]
    )
    tan_edges = "".join(
        f'<span class="pill">{esc(zh(edge["child"]))} ← {esc(zh(edge["parent"]))}</span>'
        for edge in structure["tan_edges"][:14]
    )
    return (
        "<section><h2>结构推导：星形结构站得住吗</h2>"
        f"<p>对 34 个变量两两计算边缘互信息 I(X;Y) 与条件互信息 I(X;Y|D)，共 {stats['pairs']} 对。"
        f"条件互信息的均值只有 {stats['mean_cmi']:.2e} bit，最大 {stats['max_cmi']:.4f} bit，"
        f"超过 0.01 bit 的配对比例为 {pct(stats['share_above_0_01'])}。"
        "这说明在疾病给定后，症状之间几乎没有剩余信息——与 DDXPlus 的生成方式一致。</p>"
        '<div class="note">典型对照：反酸烧心与餐后加重在总体上的边缘互信息是 '
        f"{structure['highlights'][0]['mi']:.3f} bit，看起来强相关；但给定疾病后只剩 "
        f"{structure['highlights'][0]['cmi']:.5f} bit。相关来自共同的病因（GERD），"
        "而不是两个症状互为因果。这正是「条件独立」要表达的东西。</div>"
        '<table><thead><tr><th>变量对</th><th class="num">边缘 MI</th>'
        '<th class="num">给定疾病后的 CMI</th><th>解读</th></tr></thead><tbody>'
        + highlights
        + "</tbody></table>"
        "<h3>TAN 对照：给每个症状再加一个症状父节点</h3>"
        "<p>用 CMI 做 Chow–Liu 最大生成树，得到树增强朴素贝叶斯（TAN）。"
        f"TAN 有 33 条额外的树边，测试集准确率 {pct(results['evaluation']['tan']['accuracy'])}，"
        f"主模型 {pct(results['evaluation']['main']['accuracy'])}；"
        f"McNemar 检验 b={results['evaluation']['mcnemar']['first_right_second_wrong']}、"
        f"c={results['evaluation']['mcnemar']['second_right_first_wrong']}，"
        f"p={results['evaluation']['mcnemar']['p_value']:.4f}。"
        "提升在统计上可测，但幅度只有约 0.1 个百分点，而且学到的边大多落在 CMI≈0 的近似平局上，"
        "没有临床解释力。因此主模型保留可解释的星形结构，TAN 只作为对照。</p>"
        f'<p class="muted" style="font-size:12px">TAN 学到的前若干条边：{tan_edges}</p>'
        "<h3>为什么不是「从数据自动学 DAG」</h3>"
        "<p>通用结构学习（如 PC、爬山法）需要条件独立检验或评分搜索，"
        "在本数据上会把大量近似平局的噪声边选进来，且难以对应临床概念。"
        "本作业的做法是「知识定结构、数据定参数」：先由临床推理确定疾病→证据的生成方向，"
        "再用条件互信息验证独立性假设，用 TAN 做敏感性对照。</p>"
        "</section>"
    )


def evaluation_section(results: dict) -> str:
    main = results["evaluation"]["main"]
    return (
        "<section><h2>留出集评估</h2>"
        f"<p>训练 {results['meta']['train']:,} 例，测试 {results['meta']['test']:,} 例，"
        "测试集从不参与 CPT 估计。所有指标都在这 10 类的自然分布上计算。</p>"
        + metric_table(results["evaluation"])
        + "<h3>主模型混淆矩阵（行 = 真实，列 = 预测）</h3>"
        + confusion_html(main)
        + "<p>错误几乎全部集中在冠脉三兄弟（ACS、不稳定型心绞痛、稳定型心绞痛）之间。"
        "这三类共享同一组危险因素和疼痛性质，单靠问诊本来就需要心电图和肌钙蛋白才能区分，"
        "模型的分不清恰好对应真实的诊断难点。</p>"
        "<h3>分病种指标</h3>"
        + per_class_table(main)
        + "</section>"
    )


def limitations_section(results: dict) -> str:
    return (
        "<section><h2>讨论与局限</h2>"
        '<div class="warn"><strong>这不是临床工具。</strong>'
        "数据是 DDXPlus 的合成病例，类别先验来自数据生成过程，不代表真实发病率；"
        "所有概率只在「10 类互斥 + 给定证据」的模型假设下成立。</div>"
        "<ul>"
        "<li><strong>缺失不等于阴性。</strong>数据集用「证据代码是否出现」编码，"
        "未出现按 0 处理。真实问诊中「没问」与「问了说没有」必须分开；"
        "本模型的准确率高度依赖完整记录，若只输入少量阳性发现，后验会明显更分散。</li>"
        "<li><strong>过度自信。</strong>很多证据在其它疾病下是确定性的 0，"
        "拉普拉斯平滑后仍有约 1e-4 的似然，一条阳性体征就能把后验推到 99.99% 以上。"
        "这与真实临床概率不符，说明模型缺乏校准；报告里保留原始数值，不把它读成「确诊」。</li>"
        "<li><strong>单病假设。</strong>10 个类别互斥，不能表达共病（例如 ACS 合并肺栓塞）。"
        "现实中的鉴别诊断常常是多标签问题。</li>"
        "<li><strong>方向不等于因果。</strong>箭头只表示概率分解；"
        "把吸烟、高血压画成疾病的子节点是为了推断方便，不表示它们由疾病引起。</li>"
        "<li><strong>特征选择带主观性。</strong>34 个变量来自临床知识 + 数据分布的双重筛选，"
        "换一组变量会得到不同的模型；本报告给出了筛选依据和证据指纹表，便于复核。</li>"
        "<li><strong>合成数据的模式化。</strong>同一疾病的阳性证据组合高度重复"
        "（病例 166、788 等共享完全相同的特征），因此准确率偏高，"
        "不能外推到真实电子病历。</li>"
        "</ul>"
        "</section>"
    )


def build(results: dict, path: Path) -> None:
    meta = results["meta"]
    main = results["evaluation"]["main"]
    case_data = results["cases"]["main"]
    contrast = results["cases"]["contrast"]

    html_text = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(meta['title'])} · 实验报告</title>
<style>{CSS}</style></head><body><main>
<h1>{esc(meta['title'])}</h1>
<p class="lede">用 DDXPlus 的 10 类急诊胸痛病例，从零推导变量、结构与条件概率表，
再用变量消元做精确推理。与课程教程的 5 类呼吸道感染案例完全不同的疾病谱和证据体系。</p>
<div class="badges">
<span class="badge">10 类疾病 · 34 个观测节点</span>
<span class="badge">训练 {meta['train']:,} 例</span>
<span class="badge">测试 {meta['test']:,} 例</span>
<span class="badge">精确推理：变量消元</span>
<span class="badge">对照：TAN / 消融 / 先验基线</span>
</div>
<p class="notice">{esc(meta['notice'])} 数据来源：{esc(meta['source'])}（CC BY 4.0）。</p>

<div class="stats">
<div class="stat"><b>{pct(main['accuracy'])}</b><span>测试集准确率</span></div>
<div class="stat"><b>{pct(main['macro_f1'])}</b><span>宏平均 F1</span></div>
<div class="stat"><b>{main['log_loss']:.3f}</b><span>对数损失（越低越好）</span></div>
<div class="stat"><b>{pct(main['top3'])}</b><span>Top-3 命中率</span></div>
</div>

<section><h2>先看病例</h2>
<p>教程用一个「咳嗽＝是」的呼吸道病例讲条件概率。这里换一个完全不同的场景：
急诊胸痛。它要求区分 10 个疾病，其中既有必须立刻处理的 ACS 和肺栓塞，
也有看起来相似、处理完全不同的心包炎、胃食管反流和惊恐发作。</p>
<p>下面的推理全部来自真实的留出测试病例，模型只看到问诊证据，金标准仅用于最后核对。</p>
</section>

{case_section(case_data, f"主病例：{case_data['gold']}")}

{case_section(contrast, f"对照病例：{contrast['gold']}")}

<section><h2>模型长什么样</h2>
{dag_html(results['model']['features'])}
<dl class="kv">
<dt>节点</dt><dd>1 个疾病节点（10 值）+ 34 个观测节点（33 个二值 + 1 个三值序数）</dd>
<dt>边</dt><dd>34 条，全部是 Disease → 观测；这是朴素贝叶斯结构</dd>
<dt>参数</dt><dd>先验 10 个数 + 每个观测 10 × 取值数；用拉普拉斯平滑 α=1 从训练计数估计</dd>
<dt>推理</dt><dd>变量消元（因子限制 → 相乘 → 求和），33 个隐藏变量的消元顺序由最小缺边启发式确定</dd>
</dl>
</section>

<section><h2>变量构造：从 223 个原始证据到 34 个节点</h2>
<p>DDXPlus 的原始证据有 223 个，包含二值症状、多选部位、0–10 序数评分和病史。
不能把每个原始代码都当成节点：多选部位会产生上百个稀疏取值，序数评分需要离散化，
同一临床概念还经常对应多个原始代码。变量构造遵循三条规则：</p>
<ol>
<li><strong>合并同义代码</strong>：把「向肩部/上肢放射」合并左右肩与上肢的四个原始代码；</li>
<li><strong>离散化序数</strong>：E_59「疼痛多快出现」的 0–10 分改为渐进 / 亚急 / 骤发三档；</li>
<li><strong>只保留有区分度的变量</strong>：先在训练集上统计每个候选证据在各疾病下的出现率，
去掉在 10 类里几乎恒为 0 的项（例如乏力、发热在这 10 类里从不出现）。</li>
</ol>
<p>年龄和性别没有进入模型：核对训练集后，10 类的年龄中位数都在 36–45 岁之间，
性别比例接近 1:1，加入只会增加参数而不提供信息。它们仍然出现在病例描述里，帮助阅读。</p>
{heatmap_html(results['model'])}
</section>

{structure_section(results)}

{evaluation_section(results)}

<section><h2>推理是怎么算的</h2>
<p>给定证据 e，查询疾病 D 的后验：</p>
<pre>P(D | e) = P(D, e) / P(e)
         ∝ Σ_{{隐藏变量}} P(D) · Π_i P(x_i | D)</pre>
<p>直接枚举 34 个变量是 2³⁴ 量级。变量消元把「求和」推迟到因子相乘之后：
先把每个 CPT 代入证据变成因子，再按变量逐个相乘、求和，只保留当前相关的因子。
星形结构里每个观测都是叶子，消元一个叶子只产生一张 10 行的表，
中间因子的峰值始终是 10 行——这就是为什么这个 34 节点网络可以毫秒级精确推理。</p>
<p>代码里的 <code>min_fill_order</code> 是通用的最小缺边启发式；TAN 结构有额外边时，
它能把中间因子控制在可接受规模。报告里的每一步都可在 <code>reports/results.json</code> 中核对。</p>
</section>

{limitations_section(results)}

<section><h2>复现</h2>
<pre>cd chest-pain-bn
python dataset.py        # 从 ddxplus-raw 重建缓存（只需一次）
python run.py            # 训练 + 评估 + 病例 + HTML
python tests/test_bn.py  # 算法自检</pre>
<p class="muted">环境：Python 3.13 标准库，无第三方依赖。TAN 的结构学习使用 4 万条随机子样本，
参数估计与评估使用全部训练/测试数据。</p>
</section>

<footer>AI 辅助完成 · 仅用于人工智能导论课程作业 · 不构成医疗建议</footer>
</main></body></html>"""
    path.write_text(html_text, encoding="utf-8")
    print(f"  报告 -> {path}")
