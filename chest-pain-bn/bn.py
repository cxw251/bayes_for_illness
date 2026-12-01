# -*- coding: utf-8 -*-
"""贝叶斯网络：从训练集估计 CPT，并用变量消元做精确推理。

推理引擎沿用课程 python-lab/bayes.py 的因子运算（限制 → 相乘 → 求和），
但做了三处扩展，以适配本案例：
  1. 节点取值域不再固定为 0/1，支持三值序数变量；
  2. CPT 学习按「父节点组合」通用计数，不再假设朴素贝叶斯的单一父节点；
  3. 增加最小缺边（min-fill）消元顺序，供 TAN 结构使用。

代码结构与课程实现一一对应，方便对照阅读。
"""
from __future__ import annotations

import hashlib
import json
import math
import pickle
from collections import Counter, defaultdict
from functools import reduce
from pathlib import Path

from features import FEATURES, KEYS, BY_KEY

HERE = Path(__file__).resolve().parent
META_PATH = HERE / "data" / "meta.json"
if META_PATH.exists():
    META = json.loads(META_PATH.read_text(encoding="utf-8"))
else:
    # meta.json 是 dataset.py 的生成物；仓库只提交源码时也能正常 import。
    from dataset import CLASSES as _CLASSES
    META = {"classes": [{"en": en, "zh": zh} for en, zh in _CLASSES]}
LABELS: list[str] = [item["zh"] for item in META["classes"]]
SHORT: list[str] = [item["en"] for item in META["classes"]]
K = len(LABELS)
# 界面和表格里用短名，避免长中文名把行高撑乱。
SHORT_ZH = ["ACS", "不稳定心绞痛", "稳定心绞痛", "心包炎", "心肌炎",
            "肺栓塞", "气胸", "GERD", "食管破裂", "惊恐发作"]


def ensure_cache() -> None:
    """仓库不提交 data/*.tsv；缺失时自动从 ddxplus-raw 重建一次。"""
    if (HERE / "data" / "train.tsv").exists() and (HERE / "data" / "test.tsv").exists():
        return
    print("未找到数据缓存，正在从 ddxplus-raw 生成（约 40 秒）……")
    from dataset import main as build_dataset
    try:
        build_dataset()
    except FileNotFoundError as error:
        raise FileNotFoundError(
            "缺少 data/*.tsv，且找不到 DDXPlus 原始数据。"
            "请把 ddxplus-raw 放到项目上一级目录，或设置 DDXPLUS_RAW 环境变量。"
        ) from error


# ---------------------------------------------------------------------------
# 数据读取
# ---------------------------------------------------------------------------
def _cache_key(split: str) -> str:
    """特征定义或数据文件一变，缓存就失效，避免读到旧的编码结果。"""
    digest = hashlib.sha1()
    for feature in FEATURES:
        digest.update(feature.key.encode())
        digest.update(repr(feature.domain).encode())
        digest.update(repr(feature.decode).encode())
    digest.update(str((HERE / "data" / f"{split}.tsv").stat().st_mtime_ns).encode())
    return digest.hexdigest()[:16]


def load_rows(split: str = "train") -> list[dict]:
    """一行一例。x 用 bytes 存 34 个取值，比 dict 省内存也更快。

    第一次运行会把编码结果缓存到 data/rows_<split>.pkl，
    之后重复实验不必再解析 TSV。
    """
    ensure_cache()
    cache = HERE / "data" / f"rows_{split}.pkl"
    key = _cache_key(split)
    if cache.exists():
        payload = pickle.loads(cache.read_bytes())
        if payload.get("key") == key:
            return payload["rows"]
    rows = []
    for line in (HERE / "data" / f"{split}.tsv").read_text(encoding="utf-8").splitlines():
        label, age, sex, evidences = line.split("\t")
        codes = evidences.split()
        rows.append({
            "label": int(label),
            "age": int(age),
            "sex": sex,
            "x": bytes(feature.encode(codes) for feature in FEATURES),
        })
    cache.write_bytes(pickle.dumps({"key": key, "rows": rows}, protocol=4))
    return rows


def raw_evidence(split: str, index: int) -> list[str]:
    """按行号取回原始证据代码，报告里用来展示「哪些证据被观测到」。"""
    ensure_cache()
    line = (HERE / "data" / f"{split}.tsv").read_text(encoding="utf-8").splitlines()[index]
    return line.split("\t")[3].split()


# ---------------------------------------------------------------------------
# CPT 估计
# ---------------------------------------------------------------------------
# STEP cpt
def estimate_network(rows, alpha: float = 1.0, features=None) -> dict:
    """拉普拉斯平滑的极大似然估计。

    每个节点的 CPT 键是「父节点取值 + 本节点取值」的元组。
    平滑系数 alpha=1 相当于假设每种取值先验见过一次，
    避免 P(症状=是 | 某病)=0 让整条证据链直接归零。

    features 默认为全部 33 个变量；消融实验只传其中一个子集。
    """
    features = FEATURES if features is None else list(features)
    if not rows or alpha <= 0:
        raise ValueError("需要非空训练集和正的平滑系数")
    totals = Counter(row["label"] for row in rows)
    network: dict = {
        "Disease": {
            "parents": (),
            "domain": tuple(range(K)),
            "cpt": {(y,): (totals[y] + alpha) / (len(rows) + alpha * K) for y in range(K)},
        }
    }
    for feature in features:
        index = KEYS.index(feature.key)
        counts = Counter((row["label"], row["x"][index]) for row in rows)
        cpt = {}
        for y in range(K):
            denominator = totals[y] + alpha * len(feature.domain)
            for value in feature.domain:
                cpt[(y, value)] = (counts[(y, value)] + alpha) / denominator
        network[feature.key] = {
            "parents": ("Disease",),
            "domain": feature.domain,
            "cpt": cpt,
        }
    return network


def validate_network(network: dict) -> None:
    """检查每个父节点组合下 CPT 是否归一化；测试和报告都调用它。"""
    done: set[str] = set()
    for key, node in network.items():
        for parent in node["parents"]:
            if parent not in done:
                raise ValueError(f"{key} 的父节点 {parent} 未按拓扑顺序出现")
        parent_domains = [network[parent]["domain"] for parent in node["parents"]]
        assignments = [()]
        for domain in parent_domains:
            assignments = [prefix + (value,) for prefix in assignments for value in domain]
        for assignment in assignments:
            total = sum(node["cpt"][assignment + (value,)] for value in node["domain"])
            if abs(total - 1.0) > 1e-9:
                raise ValueError(f"{key} 在 {assignment} 下未归一化：{total}")
        done.add(key)


# ---------------------------------------------------------------------------
# 因子运算（与课程代码相同，只是不假设二值）
# ---------------------------------------------------------------------------
# STEP factors
def restrict(scope, table, evidence):
    """固定证据列：只保留与证据一致的行使，并把这些列从 scope 中去掉。"""
    fixed = [(i, evidence[key]) for i, key in enumerate(scope) if key in evidence]
    remaining = [i for i, key in enumerate(scope) if key not in evidence]
    return tuple(scope[i] for i in remaining), {
        tuple(values[i] for i in remaining): p
        for values, p in table.items()
        if all(values[i] == value for i, value in fixed)
    }


def multiply(left, right):
    """两张因子表按共享变量的取值对齐，权重相乘。"""
    scope_a, table_a = left
    scope_b, table_b = right
    common = [(i, scope_b.index(key)) for i, key in enumerate(scope_a) if key in scope_b]
    extra = [i for i, key in enumerate(scope_b) if key not in scope_a]
    scope = scope_a + tuple(scope_b[i] for i in extra)
    table = {}
    for a, pa in table_a.items():
        for b, pb in table_b.items():
            if all(a[i] == b[j] for i, j in common):
                table[a + tuple(b[i] for i in extra)] = pa * pb
    return scope, table


def sum_out(factor, variable):
    """把变量求和消掉：去掉该列后，同键的权重相加。"""
    scope, table = factor
    index = scope.index(variable)
    result: dict = defaultdict(float)
    for values, p in table.items():
        result[values[:index] + values[index + 1:]] += p
    return scope[:index] + scope[index + 1:], dict(result)


# STEP order
def min_fill_order(network: dict, query: str, evidence: dict) -> list[str]:
    """最小缺边启发式：每次消掉「补全成团时新增边最少」的变量。

    朴素贝叶斯是星形，消元顺序无关紧要；TAN 有额外边时，
    好的顺序能把中间因子从几十万行压到几百行。
    """
    hidden = [key for key in network if key != query and key not in evidence]
    graph = {key: set() for key in hidden}
    for key, node in network.items():
        scope = [v for v in node["parents"] + (key,) if v not in evidence]
        for a in scope:
            for b in scope:
                if a != b and a in graph and b in graph:
                    graph[a].add(b)
    order: list[str] = []
    remaining = set(hidden)
    while remaining:
        def cost(variable):
            neighbours = graph[variable] & remaining
            missing = sum(
                1 for a in neighbours for b in neighbours
                if a != b and b not in graph[a]
            )
            return missing, len(neighbours), variable
        chosen = min(remaining, key=cost)
        neighbours = graph[chosen] & remaining
        for a in neighbours:
            graph[a] |= neighbours - {a}
        for variable in remaining:
            graph[variable].discard(chosen)
        remaining.remove(chosen)
        order.append(chosen)
    return order


# STEP infer
def infer(network: dict, query: str, evidence: dict) -> tuple[list, float, list[str], list[dict], int]:
    """给定证据，返回后验分布、归一化常数、消元顺序、消元记录和中间因子峰值。

    posterior 已按概率降序排列，列表元素是 (取值, 概率)。
    """
    if query not in network or query in evidence:
        raise ValueError("查询变量必须存在且未被观测")
    for key, value in evidence.items():
        if key not in network or value not in network[key]["domain"]:
            raise ValueError(f"非法证据：{key}={value}")
    order = min_fill_order(network, query, evidence)

    # 每个节点的 CPT 先代入证据，变成只含未观测变量的因子。
    factors = [
        restrict(node["parents"] + (key,), node["cpt"], evidence)
        for key, node in network.items()
    ]
    trace = []
    peak = max((len(table) for _, table in factors), default=0)
    for variable in order:
        bucket = [factor for factor in factors if variable in factor[0]]
        product = reduce(multiply, bucket)
        scope, table = sum_out(product, variable)
        peak = max(peak, len(product[1]))
        trace.append({
            "variable": variable,
            "input_scopes": [list(factor[0]) for factor in bucket],
            "product_rows": len(product[1]),
            "result_scope": list(scope),
            "result_rows": len(table),
        })
        factors = [factor for factor in factors if variable not in factor[0]]
        factors.append((scope, table))

    _, final = reduce(multiply, factors)
    normalizer = sum(final.values())
    if normalizer <= 0:
        raise ValueError("证据联合概率为零，后验无定义")
    posterior = [
        (value, final.get((value,), 0.0) / normalizer) for value in network[query]["domain"]
    ]
    return sorted(posterior, key=lambda item: -item[1]), normalizer, order, trace, peak


# ---------------------------------------------------------------------------
# 整表推断（证据完整时比消元快）
# ---------------------------------------------------------------------------
def log_joint(network: dict, assignment: dict, label: int) -> float:
    """log P(D=label, 全部观测)。证据完整时就是各 CPT 项连乘。"""
    total = math.log(network["Disease"]["cpt"][(label,)])
    for key, value in assignment.items():
        node = network[key]
        parents = tuple(
            label if parent == "Disease" else assignment[parent]
            for parent in node["parents"]
        )
        total += math.log(max(node["cpt"][parents + (value,)], 1e-300))
    return total


def classify(network: dict, assignment: dict) -> list[tuple[int, float]]:
    """返回按后验降序的 [(疾病, 概率)]。"""
    scores = [log_joint(network, assignment, y) for y in range(K)]
    top = max(scores)
    weights = [math.exp(score - top) for score in scores]
    total = sum(weights)
    return sorted(
        ((y, weight / total) for y, weight in enumerate(weights)),
        key=lambda item: -item[1],
    )


def row_assignment(row: dict) -> dict:
    return {key: row["x"][i] for i, key in enumerate(KEYS)}


# ---------------------------------------------------------------------------
# 批量推断加速：把 CPT 预编译成嵌套列表
# ---------------------------------------------------------------------------
class Compiled:
    """证据完整时，P(D|全部观测) 只需把各 CPT 项连乘。

    把「���节点取值 + 本节点取值 -> 概率」的字典查询预先展开成列表下标，
    2.7 万条测试病例的评估时间可以从约一分钟降到几秒。
    """

    def __init__(self, network: dict):
        self.keys = [key for key in network if key != "Disease"]
        self.prior = tuple(
            math.log(network["Disease"]["cpt"][(y,)]) for y in range(K)
        )
        self.simple: list[tuple[int, tuple]] = []
        self.paired: list[tuple[int, int, tuple]] = []
        for key in self.keys:
            node = network[key]
            index = KEYS.index(key)
            domain = node["domain"]
            if node["parents"] == ("Disease",):
                logs = tuple(
                    tuple(math.log(max(node["cpt"][(y, value)], 1e-300)) for value in domain)
                    for y in range(K)
                )
                self.simple.append((index, logs))
            else:
                parent = node["parents"][1]
                parent_index = KEYS.index(parent)
                parent_domain = network[parent]["domain"]
                logs = tuple(
                    tuple(
                        tuple(math.log(max(node["cpt"][(y, pv, value)], 1e-300)) for value in domain)
                        for pv in parent_domain
                    )
                    for y in range(K)
                )
                self.paired.append((index, parent_index, logs))

    def scores(self, x: bytes) -> list[float]:
        scores = list(self.prior)
        simple, paired = self.simple, self.paired
        for index, logs in simple:
            value = x[index]
            for y in range(K):
                scores[y] += logs[y][value]
        for index, parent_index, logs in paired:
            value = x[index]
            parent_value = x[parent_index]
            for y in range(K):
                scores[y] += logs[y][parent_value][value]
        return scores

    def posterior(self, x: bytes) -> list[tuple[int, float]]:
        scores = self.scores(x)
        top = max(scores)
        weights = [math.exp(score - top) for score in scores]
        total = sum(weights)
        return sorted(
            ((y, weight / total) for y, weight in enumerate(weights)),
            key=lambda item: -item[1],
        )
