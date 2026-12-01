# -*- coding: utf-8 -*-
"""算法自检：不依赖第三方库。

覆盖：
  * 变量编码规则（合并代码、序数离散化）
  * CPT 归一化
  * 变量消元 vs 暴力枚举（小规模网络）
  * 变量消元 vs 证据完整时的连乘
  * 对数几率分解的可加性
"""
from __future__ import annotations

import itertools
import math
import sys
import unittest
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import bn  # noqa: E402
import case  # noqa: E402
from features import BY_KEY, FEATURES  # noqa: E402


def tiny_network():
    """3 个类别、4 个变量的小网络，用来做可穷举的对照。"""
    keys = ["chest_pain", "radiate_back", "pleuritic", "heartburn"]
    features = [BY_KEY[key] for key in keys]
    rows = []
    for label in range(3):
        for i in range(40):
            x = bytearray(len(FEATURES))
            x[FEATURES.index(features[0])] = 1          # 所有病例都有胸痛
            x[FEATURES.index(features[1])] = (i + label) % 2
            x[FEATURES.index(features[2])] = 1 if label != 2 else 0
            x[FEATURES.index(features[3])] = 1 if label == 2 else 0
            rows.append({"label": label, "x": bytes(x)})
    network = bn.estimate_network(rows, 1.0, features)
    # estimate_network 默认 10 个类别；这里只保留 3 类以便暴力枚举，并重新归一化先验。
    network["Disease"]["domain"] = (0, 1, 2)
    prior = {y: network["Disease"]["cpt"][(y,)] for y in range(3)}
    total = sum(prior.values())
    network["Disease"]["cpt"] = {(y,): prior[y] / total for y in range(3)}
    return network, keys


def joint(network, assignment):
    total = network["Disease"]["cpt"][(assignment["Disease"],)]
    for key, node in network.items():
        if key == "Disease":
            continue
        parents = tuple(assignment[parent] for parent in node["parents"])
        total *= node["cpt"][parents + (assignment[key],)]
    return total


def brute_force(network, query, evidence):
    hidden = [key for key in network if key != query and key not in evidence]
    totals = defaultdict(float)
    domains = [network[key]["domain"] for key in hidden]
    for combo in itertools.product(*domains):
        assignment = dict(zip(hidden, combo))
        assignment.update(evidence)
        for value in network[query]["domain"]:
            assignment[query] = value
            totals[value] += joint(network, assignment)
    normalizer = sum(totals.values())
    return {value: p / normalizer for value, p in totals.items()}


class TestFeatureEncoding(unittest.TestCase):
    def test_merge_codes(self):
        self.assertEqual(BY_KEY["radiate_back"].encode(["E_57_@_V_127"]), 1)
        self.assertEqual(BY_KEY["radiate_back"].encode(["E_57_@_V_170"]), 1)
        self.assertEqual(BY_KEY["radiate_back"].encode(["E_57_@_V_101"]), 0)

    def test_ordinal_onset(self):
        self.assertEqual(BY_KEY["onset"].encode(["E_59_@_3"]), 0)
        self.assertEqual(BY_KEY["onset"].encode(["E_59_@_6"]), 1)
        self.assertEqual(BY_KEY["onset"].encode(["E_59_@_9"]), 2)
        self.assertEqual(BY_KEY["onset"].encode([]), 0)

    def test_binary(self):
        self.assertEqual(BY_KEY["limb_swelling"].encode(["E_151"]), 1)
        self.assertEqual(BY_KEY["limb_swelling"].encode([]), 0)


class TestNetwork(unittest.TestCase):
    def setUp(self):
        self.network, self.keys = tiny_network()
        self.evidence = {"chest_pain": 1, "pleuritic": 1}

    def test_normalized(self):
        bn.validate_network(self.network)

    def test_ve_matches_bruteforce(self):
        posterior, _, order, _, _ = bn.infer(self.network, "Disease", self.evidence)
        exact = brute_force(self.network, "Disease", self.evidence)
        self.assertEqual(len(order), 2)  # 4 个变量里 2 个已观测
        for value, p in posterior:
            self.assertAlmostEqual(p, exact[value], places=10)

    def test_ve_matches_compiled_complete(self):
        # 证据完整时，变量消元的隐藏变量为空，结果应与「连乘 CPT」完全一致。
        assignment = {key: 0 for key in self.keys}
        assignment["chest_pain"] = 1
        posterior, _, order, _, _ = bn.infer(self.network, "Disease", assignment)
        self.assertEqual(order, [])
        weights = [
            math.exp(bn.log_joint(self.network, assignment, y))
            for y in range(3)
        ]
        total = sum(weights)
        for value, p in posterior:
            self.assertAlmostEqual(p, weights[value] / total, places=12)


class TestOnRealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.test_rows = bn.load_rows("test")[:30]
        except FileNotFoundError:
            raise unittest.SkipTest("先运行 python dataset.py 生成缓存")
        cls.network = bn.estimate_network(bn.load_rows("train")[:20000])
        cls.compiled = bn.Compiled(cls.network)

    def test_compiled_matches_ve(self):
        for row in self.test_rows:
            ve, _, _, _, _ = bn.infer(self.network, "Disease", bn.row_assignment(row))
            fast = self.compiled.posterior(row["x"])
            self.assertAlmostEqual(ve[0][1], fast[0][1], places=9)

    def test_log_odds_decomposition(self):
        row = self.test_rows[0]
        assignment = bn.row_assignment(row)
        posterior = bn.infer(self.network, "Disease", assignment)[0]
        first, second = posterior[0][0], posterior[1][0]
        result = case.log_odds_contributions(self.network, assignment, first, second)
        expected = math.log(posterior[0][1] / posterior[1][1])
        self.assertAlmostEqual(result["total_log_odds"], expected, places=9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
