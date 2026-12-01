# -*- coding: utf-8 -*-
"""病例分析：把后验、证据贡献和「下一个该问什么」组织成可直接讲解的数据。

三个分析视角：
1. 逐步后验：按临床问诊顺序逐条加入证据，看概率如何移动；
2. 证据贡献：对数几率分解，量化每条发现把天平推向哪一侧；
3. 信息价值：对每个未观测变量计算「观测它之后后验熵的期望下降」，
   回答「如果只能再问一个问题，问哪个最值」。
"""
from __future__ import annotations

import math

from bn import K, KEYS, LABELS, infer
from features import BY_KEY, FEATURES

# 临床问诊顺序：主诉 → 部位/放射 → 性质 → 起病 → 诱因 → 伴随 → 病史。
CLINICAL_ORDER = [
    "chest_pain", "epigastric_pain", "radiate_arm", "radiate_back",
    "pain_heavy", "pain_sharp", "pain_burning", "onset",
    "exertional", "rest_pain", "pleuritic", "better_lean", "worse_supine",
    "postprandial", "heartburn",
    "dyspnea", "sweating", "nausea", "palpitations", "fear_death",
    "hemoptysis", "limb_swelling", "paresthesia", "vomiting_blood", "cough",
    "smoking", "hypertension", "diabetes", "prior_acs", "prior_dvt",
    "immobility", "prior_pericarditis", "prior_ptx", "anxiety",
]


def entropy(posterior) -> float:
    return -sum(p * math.log2(p) for _, p in posterior if p > 0)


def display(key: str, value: int) -> str:
    feature = BY_KEY[key]
    return f"{feature.zh}＝{feature.value_names[value]}"


def top(posterior, n=3):
    return [(LABELS[y], p) for y, p in posterior[:n]]


def observed(row: dict, keys=None, include_negative=True) -> dict:
    """从一行病例取证据。默认把 0/否也算观测（数据集的完整问诊协议）。"""
    assignment = {key: row["x"][i] for i, key in enumerate(KEYS)}
    keys = CLINICAL_ORDER if keys is None else keys
    return {
        key: assignment[key]
        for key in keys
        if include_negative or assignment[key] != 0
    }


def stepwise(network: dict, evidence: dict, keys=None) -> dict:
    """按给定顺序逐条加入证据，记录每一步的后验熵和前两名。"""
    keys = [key for key in (keys or CLINICAL_ORDER) if key in evidence]
    steps = []
    current: dict = {}
    posterior = infer(network, "Disease", current)[0]
    steps.append({
        "added": None,
        "posterior": top(posterior),
        "entropy": entropy(posterior),
        "delta_entropy": 0.0,
    })
    for key in keys:
        current[key] = evidence[key]
        posterior = infer(network, "Disease", current)[0]
        h = entropy(posterior)
        steps.append({
            "added": {"key": key, "value": evidence[key], "text": display(key, evidence[key])},
            "posterior": top(posterior),
            "entropy": h,
            "delta_entropy": steps[-1]["entropy"] - h,
        })
    return {"steps": steps, "posterior": posterior, "evidence": dict(current)}


def log_odds_contributions(network: dict, evidence: dict, first: int, second: int) -> dict:
    """把 log[P(D=first|e)/P(D=second|e)] 精确拆成每条证据的贡献。

    朴素贝叶斯下 P(e|D) 可分解为各节点似然之积，因此
        log 后验几率 = log 先验几率 + Σ_i log[P(x_i|first)/P(x_i|second)]
    每项就是一个「证据权重」，正号支持 first，负号支持 second。
    """
    prior_first = network["Disease"]["cpt"][(first,)]
    prior_second = network["Disease"]["cpt"][(second,)]
    rows = []
    for key, value in evidence.items():
        node = network[key]
        first_p = node["cpt"][(first, value)]
        second_p = node["cpt"][(second, value)]
        rows.append({
            "key": key,
            "text": display(key, value),
            "log_ratio": math.log(first_p / second_p),
            "ratio": first_p / second_p,
        })
    rows.sort(key=lambda item: -abs(item["log_ratio"]))
    return {
        "prior_log_odds": math.log(prior_first / prior_second),
        "contributions": rows,
        "total_log_odds": math.log(prior_first / prior_second)
        + sum(item["log_ratio"] for item in rows),
    }


def next_questions(network: dict, evidence: dict, limit=5) -> list[dict]:
    """期望后验熵下降最大的未观测变量。

    P(x_i=v|e) = Σ_d P(d|e) P(x_i=v|d)，再对每个 v 算观测后的后验熵，
    按 P(x_i=v|e) 加权求期望。值越大，问这个问题越能减少不确定性。
    """
    posterior = infer(network, "Disease", evidence)[0]
    current_h = entropy(posterior)
    results = []
    for key in KEYS:
        if key in evidence:
            continue
        node = network[key]
        expected_h = 0.0
        branches = []
        for value in node["domain"]:
            probability = sum(
                p * node["cpt"][(y, value)] for y, p in posterior
            )
            if probability <= 0:
                continue
            branch_posterior = infer(network, "Disease", {**evidence, key: value})[0]
            branch_h = entropy(branch_posterior)
            expected_h += probability * branch_h
            branches.append({
                "value": value,
                "name": BY_KEY[key].value_names[value],
                "probability": probability,
                "entropy": branch_h,
                "top": top(branch_posterior, 2),
            })
        results.append({
            "key": key,
            "text": BY_KEY[key].zh,
            "expected_entropy": expected_h,
            "gain": current_h - expected_h,
            "branches": branches,
        })
    results.sort(key=lambda item: -item["gain"])
    return results[:limit]
