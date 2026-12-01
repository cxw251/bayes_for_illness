# -*- coding: utf-8 -*-
"""结构推导：用条件互信息检验「症状在疾病给定后是否独立」。

这是本作业「知识推导」的第二层。
朴素贝叶斯把图建成疾病指向所有观测的星形，前提是
    X_i ⟂ X_j | Disease
如果数据里存在明显的条件依赖，星形结构就会丢信息。
这里做两件事：
  1. 计算每对变量的边缘互信息 I(X;Y) 与条件互信息 I(X;Y|D)，
     展示「共同病因」如何制造虚假相关；
  2. 用条件互信息做 Chow–Liu 最大生成树，得到 TAN（树增强朴素贝叶斯）
     作为对照结构：每个症状除了疾病父节点，再多一个症状父节点。
"""
from __future__ import annotations

import math
import random
from collections import defaultdict

from bn import KEYS, K, estimate_network
from features import FEATURES


def _sample(rows, size, seed=20261201):
    if size is None or size >= len(rows):
        return rows
    rng = random.Random(seed)
    return rng.sample(rows, size)


def pair_tables(rows):
    """一次遍历统计所有变量对的联合计数。

    table[d][xi][xj] 是「疾病 d 下，变量 i 取 xi、变量 j 取 xj」的次数。
    33 个变量共 528 对，内存很小，但必须一趟扫完才快。
    """
    domains = [feature.domain for feature in FEATURES]
    tables = []
    for i in range(len(FEATURES)):
        for j in range(i + 1, len(FEATURES)):
            table = [
                [[0] * len(domains[j]) for _ in range(len(domains[i]))]
                for _ in range(K)
            ]
            tables.append((i, j, table))
    for row in rows:
        x = row["x"]
        d = row["label"]
        for i, j, table in tables:
            table[d][x[i]][x[j]] += 1
    return {(i, j): table for i, j, table in tables}


def _mi_from_joint(joint):
    """joint 是 [xi][xj] 计数矩阵。返回以 bit 为单位的互信息。"""
    rows_total = [sum(row) for row in joint]
    cols_total = [sum(joint[i][j] for i in range(len(joint))) for j in range(len(joint[0]))]
    total = sum(rows_total)
    if not total:
        return 0.0
    mi = 0.0
    for i, row in enumerate(joint):
        for j, count in enumerate(row):
            if count and rows_total[i] and cols_total[j]:
                pxy = count / total
                px = rows_total[i] / total
                py = cols_total[j] / total
                mi += pxy * math.log2(pxy / (px * py))
    return mi


def conditional_mi(table):
    """I(X;Y|D) = Σ_d P(d) Σ_{x,y} P(x,y|d) log[P(x,y|d)/(P(x|d)P(y|d))]。"""
    total = sum(sum(sum(row) for row in per_class) for per_class in table)
    if not total:
        return 0.0
    cmi = 0.0
    for per_class in table:
        class_total = sum(sum(row) for row in per_class)
        if not class_total:
            continue
        weight = class_total / total
        rows_total = [sum(row) for row in per_class]
        cols_total = [
            sum(per_class[i][j] for i in range(len(per_class)))
            for j in range(len(per_class[0]))
        ]
        for i, row in enumerate(per_class):
            for j, count in enumerate(row):
                if count and rows_total[i] and cols_total[j]:
                    pxy = count / class_total
                    px = rows_total[i] / class_total
                    py = cols_total[j] / class_total
                    cmi += weight * pxy * math.log2(pxy / (px * py))
    return cmi


def marginal_and_conditional(rows, size=40000):
    """返回 {(i,j): (MI, CMI)}。"""
    sample = _sample(rows, size)
    tables = pair_tables(sample)
    result = {}
    for (i, j), table in tables.items():
        merged = [[0] * len(table[0][0]) for _ in range(len(table[0]))]
        for per_class in table:
            for a, row in enumerate(per_class):
                for b, count in enumerate(row):
                    merged[a][b] += count
        result[i, j] = (_mi_from_joint(merged), conditional_mi(table))
    return result


def chow_liu_parents(weights):
    """在 33 个变量上做最大生成树；边权是给定疾病后的条件互信息。"""
    keys = list(KEYS)
    n = len(keys)
    edges = sorted(
        ((w, keys[i], keys[j]) for (i, j), (_, w) in weights.items()),
        reverse=True,
    )
    parent_of = {key: key for key in keys}
    tree = defaultdict(set)

    def find(key):
        while parent_of[key] != key:
            parent_of[key] = parent_of[parent_of[key]]
            key = parent_of[key]
        return key

    used = 0
    for weight, a, b in edges:
        root_a, root_b = find(a), find(b)
        if root_a == root_b:
            continue
        parent_of[root_a] = root_b
        tree[a].add(b)
        tree[b].add(a)
        used += 1
        if used == n - 1:
            break

    # 以连接度最高的变量为根做 BFS，确定边的方向（方向不影响等价类）。
    root = max(keys, key=lambda key: len(tree[key]))
    order = []
    seen = {root}
    queue = [root]
    parent = {root: None}
    while queue:
        key = queue.pop(0)
        order.append(key)
        for neighbour in sorted(tree[key]):
            if neighbour not in seen:
                seen.add(neighbour)
                parent[neighbour] = key
                queue.append(neighbour)
    return parent, order, tree


def estimate_tan(rows, alpha=1.0, size=40000):
    """学习 TAN 结构并估计 CPT。返回 (network, parent, tree, weights)。"""
    weights = marginal_and_conditional(rows, size)
    parent, order, tree = chow_liu_parents(weights)
    network = {"Disease": estimate_network(rows, alpha, features=[])["Disease"]}
    by_key = {feature.key: feature for feature in FEATURES}
    index_of = {key: i for i, key in enumerate(KEYS)}
    for key in order:
        feature = by_key[key]
        index = index_of[key]
        parent_key = parent[key]
        parents = ("Disease",) if parent_key is None else ("Disease", parent_key)
        parent_domain = (0,) if parent_key is None else by_key[parent_key].domain
        counts = defaultdict(int)
        totals = defaultdict(int)
        if parent_key is None:
            for row in rows:
                counts[(row["label"], row["x"][index])] += 1
                totals[(row["label"],)] += 1
        else:
            parent_index = index_of[parent_key]
            for row in rows:
                prefix = (row["label"], row["x"][parent_index])
                counts[prefix + (row["x"][index],)] += 1
                totals[prefix] += 1
        cpt = {}
        for y in range(K):
            for pv in parent_domain:
                prefix = (y,) if parent_key is None else (y, pv)
                denominator = totals[prefix] + alpha * len(feature.domain)
                for value in feature.domain:
                    cpt[prefix + (value,)] = (counts[prefix + (value,)] + alpha) / denominator
        network[key] = {"parents": parents, "domain": feature.domain, "cpt": cpt}
    # network 的插入顺序已是拓扑序；validate_network 会检查父节点先出现。
    return network, parent, tree, weights
