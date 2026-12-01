# -*- coding: utf-8 -*-
"""数据探索：从缓存里统计每个证据在各疾病下的出现率，为变量构造找依据。

输出一份长表，供报告「变量构造」一节引用：
    evidence  code  label  p(evidence|disease)
同时计算每个候选特征与疾病的互信息，用来排序。
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:  # Windows 控制台默认 GBK，统一成 UTF-8
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # pragma: no cover
    pass

HERE = Path(__file__).resolve().parent

# 只把这些「基本证据」纳入统计，避免把 223 个证据全量打印。
CANDIDATE_BINARY = [
    "E_14", "E_218", "E_220", "E_33", "E_217", "E_216", "E_221", "E_173", "E_215",
    "E_66", "E_50", "E_148", "E_155", "E_111", "E_201", "E_45", "E_82", "E_154",
    "E_88", "E_65", "E_91", "E_94", "E_210", "E_75", "E_128", "E_157", "E_171",
    "E_16", "E_81", "E_79", "E_104", "E_69", "E_71", "E_105", "E_109", "E_110",
    "E_3", "E_21", "E_106", "E_102", "E_143", "E_225", "E_164", "E_76", "E_64",
    "E_112", "E_214", "E_219", "E_151", "E_32", "E_175", "E_24", "E_145", "E_140",
    "E_179", "E_188", "E_30", "E_51", "E_150", "E_172", "E_84", "E_90", "E_176",
    "E_170", "E_127", "E_181", "E_169", "E_182", "E_103", "E_97", "E_9", "E_92",
]

CANDIDATE_VALUES = {
    "E_55": ["V_29", "V_101", "V_55", "V_56", "V_170", "V_171", "V_197", "V_39"],
    "E_57": ["V_28", "V_195", "V_121", "V_26", "V_127", "V_128", "V_53", "V_54", "V_170", "V_171"],
    "E_54": ["V_181", "V_183", "V_192", "V_182", "V_191", "V_184"],
}

HERE = Path(__file__).resolve().parent


def load(split: str = "train"):
    rows = []
    for line in (HERE / "data" / f"{split}.tsv").read_text(encoding="utf-8").splitlines():
        label, age, sex, evidences = line.split("\t")
        rows.append((int(label), int(age), sex, set(evidences.split())))
    return rows


def main() -> None:
    rows = load("train")
    meta = json.loads((HERE / "data" / "meta.json").read_text(encoding="utf-8"))
    classes = [c["zh"] for c in meta["classes"]]
    total = Counter(row[0] for row in rows)

    def has(codes, evidence):
        return bool(codes & evidence)

    # 把每个候选特征展开成 (key, 中文名, 判定函数)
    features = [(code, code, lambda ev, c=code: c in ev) for code in CANDIDATE_BINARY]
    for base, values in CANDIDATE_VALUES.items():
        for value in values:
            code = f"{base}_@_{value}"
            features.append((code, code, lambda ev, c=code: c in ev))

    table = []
    for key, name, test in features:
        per = Counter()
        for label, _age, _sex, evidences in rows:
            if test(evidences):
                per[label] += 1
        ps = [per[i] / total[i] for i in range(len(classes))]
        # 互信息 I(特征; 疾病)：衡量这个证据对分类的整体信息量。
        mi = 0.0
        p1 = sum(per.values()) / len(rows)
        for i, p in enumerate(ps):
            prior = total[i] / len(rows)
            if p > 0:
                mi += prior * p * math.log2(p / p1)
            if p < 1:
                mi += prior * (1 - p) * math.log2((1 - p) / (1 - p1))
        table.append((mi, key, ps))

    table.sort(reverse=True)
    header = "feature\t" + "\t".join(classes)
    print("MI\t" + header)
    for mi, key, ps in table:
        if mi < 0.0005:
            continue
        print(f"{mi:.4f}\t{key}\t" + "\t".join(f"{p:.3f}" for p in ps))

    # 额外观察：每个疾病出现了多少种不同证据（说明症状集合大小）
    print("\n每类平均证据数：")
    for i, zh in enumerate(classes):
        subset = [len(ev) for label, _a, _s, ev in rows if label == i]
        print(f"  {zh}: {sum(subset)/len(subset):.1f}")


if __name__ == "__main__":
    main()
