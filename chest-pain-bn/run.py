# -*- coding: utf-8 -*-
"""一键复现：训练模型、评估、结构检验、病例分析、导出 JSON / HTML 报告。

用法：
    python run.py                 # 全流程
    python run.py --no-html       # 只算数据
    python run.py --case 166 --contrast 16
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import bn
import case
import evaluate
import structure
from features import BY_KEY, FEATURES, KEYS

try:  # Windows 控制台默认 GBK，统一成 UTF-8 便于查看中文日志
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # pragma: no cover
    pass

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"


# ---------------------------------------------------------------------------
# 评估
# ---------------------------------------------------------------------------
def run_model(network: dict, test: list[dict], gold: list[int]) -> tuple[dict, list]:
    compiled = bn.Compiled(network)
    predictions = [compiled.posterior(row["x"]) for row in test]
    return evaluate.report(gold, predictions), predictions


def prior_only(train: list[dict], test: list[dict], gold: list[int]) -> dict:
    counts = Counter(row["label"] for row in train)
    total = sum(counts.values())
    prior = [counts[y] / total for y in range(bn.K)]
    order = sorted(range(bn.K), key=lambda y: -prior[y])
    predictions = [
        [(y, prior[y]) for y in order]
        for _ in test
    ]
    return evaluate.report(gold, predictions)


def mcnemar(first: list, second: list, gold: list[int]) -> dict:
    """比较两个模型的 2×2 列联表；返回 b、c 和带连续性校正的卡方。"""
    b = c = 0
    for gold_label, a, b_pred in zip(gold, first, second):
        right_a = a[0][0] == gold_label
        right_b = b_pred[0][0] == gold_label
        if right_a and not right_b:
            b += 1
        elif right_b and not right_a:
            c += 1
    # df=1 时 p = erfc(sqrt(chi2/2))
    chi2 = (abs(b - c) - 1) ** 2 / (b + c) if b + c else 0.0
    p_value = math.erfc(math.sqrt(max(chi2, 0.0) / 2))
    return {"first_right_second_wrong": b, "second_right_first_wrong": c,
            "chi2": chi2, "p_value": p_value}


# ---------------------------------------------------------------------------
# 结构
# ---------------------------------------------------------------------------
def structure_report(train: list[dict], tan_info) -> dict:
    network, parent, tree, weights = tan_info
    pairs = [
        {"a": KEYS[i], "b": KEYS[j], "mi": weights[(i, j)][0], "cmi": weights[(i, j)][1]}
        for (i, j) in weights
    ]
    cmi_values = [item["cmi"] for item in pairs]
    edges = [
        {"child": child, "parent": parent_key, "cmi": weights[tuple(sorted(
            (KEYS.index(child), KEYS.index(parent_key))
        ))][1]}
        for child, parent_key in parent.items() if parent_key
    ]
    # 两对变量的对照：边缘相关很强，但给定疾病后几乎独立。
    highlights = []
    for a, b in [("postprandial", "heartburn"), ("pain_heavy", "prior_acs"),
                 ("pleuritic", "dyspnea"), ("limb_swelling", "prior_dvt")]:
        if a in KEYS and b in KEYS:
            i, j = KEYS.index(a), KEYS.index(b)
            mi, cmi = weights[tuple(sorted((i, j)))]
            highlights.append({"a": a, "b": b, "mi": mi, "cmi": cmi})
    return {
        "pairs": pairs,
        "top_cmi": sorted(pairs, key=lambda item: -item["cmi"])[:12],
        "top_mi": sorted(pairs, key=lambda item: -item["mi"])[:12],
        "stats": {
            "pairs": len(pairs),
            "mean_cmi": sum(cmi_values) / len(cmi_values),
            "max_cmi": max(cmi_values),
            "share_above_0_01": sum(1 for v in cmi_values if v > 0.01) / len(cmi_values),
            "share_above_0_005": sum(1 for v in cmi_values if v > 0.005) / len(cmi_values),
            "share_above_0_001": sum(1 for v in cmi_values if v > 0.001) / len(cmi_values),
        },
        "tan_edges": edges,
        "highlights": highlights,
    }


# ---------------------------------------------------------------------------
# 病例
# ---------------------------------------------------------------------------
def build_case(network: dict, test: list[dict], index: int, reveal=5) -> dict:
    row = test[index]
    assignment = {key: row["x"][i] for i, key in enumerate(KEYS)}
    positives = [key for key in case.CLINICAL_ORDER if assignment[key] != 0]
    presentation = positives[:reveal]

    evidence = {key: assignment[key] for key in presentation}
    steps = case.stepwise(network, evidence)
    nexts = case.next_questions(network, evidence, 5)
    full_evidence = {key: assignment[key] for key in case.CLINICAL_ORDER}
    full = bn.infer(network, "Disease", full_evidence)[0]
    final = steps["posterior"]
    # 证据权重用「完整病历」的前两名，和叙事中的最终判断保持一致；
    # 这样对数几率分解的合计正好等于最终后验的 log 几率。
    first, second = full[0][0], full[1][0]

    contributions = case.log_odds_contributions(network, full_evidence, first, second)
    return {
        "id": f"test-{index}",
        "index": index,
        "age": row["age"],
        "sex": row["sex"],
        "gold": bn.LABELS[row["label"]],
        "assignment": {key: int(assignment[key]) for key in KEYS},
        "positives": [{"key": key, "text": case.display(key, assignment[key])} for key in positives],
        "presentation": [{"key": key, "text": case.display(key, assignment[key])} for key in presentation],
        "steps": steps["steps"],
        "entropy": case.entropy(final),
        "posterior": [(bn.LABELS[y], p) for y, p in final],
        "next_questions": nexts,
        "full_posterior": [(bn.LABELS[y], p) for y, p in full],
        "full_entropy": case.entropy(full),
        "contributions": contributions,
        "raw_codes": bn.raw_evidence("test", index),
    }


# ---------------------------------------------------------------------------
# 模型导出（给网页用）
# ---------------------------------------------------------------------------
def export_model(network: dict) -> dict:
    return {
        "labels": bn.LABELS,
        "labels_short": bn.SHORT_ZH,
        "short": bn.SHORT,
        "prior": [network["Disease"]["cpt"][(y,)] for y in range(bn.K)],
        "features": [
            {
                "key": feature.key,
                "zh": feature.zh,
                "group": feature.group,
                "domain": list(feature.domain),
                "names": list(feature.value_names),
                "note": feature.note,
            }
            for feature in FEATURES
        ],
        "cpt": {
            feature.key: [
                [network[feature.key]["cpt"][(y, value)] for value in feature.domain]
                for y in range(bn.K)
            ]
            for feature in FEATURES
        },
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, default=166, help="主病例在测试集中的行号")
    parser.add_argument("--contrast", type=int, default=71, help="对照病例行号")
    parser.add_argument("--no-html", action="store_true", help="只写 JSON")
    parser.add_argument("--skip-tan", action="store_true", help="跳过 TAN 对照")
    args = parser.parse_args()

    REPORTS.mkdir(exist_ok=True)
    started = time.time()
    print("读取数据……")
    train = bn.load_rows("train")
    test = bn.load_rows("test")
    gold = [row["label"] for row in test]
    print(f"  训练 {len(train):,} 例 / 测试 {len(test):,} 例")

    print("估计 CPT……")
    network = bn.estimate_network(train)
    bn.validate_network(network)
    main_metrics, main_predictions = run_model(network, test, gold)
    print(f"  测试集准确率 {main_metrics['accuracy']:.2%}，宏 F1 {main_metrics['macro_f1']:.2%}")

    print("消融实验……")
    symptoms = [feature for feature in FEATURES if feature.group != "病史"]
    risks = [feature for feature in FEATURES if feature.group == "病史"]
    symptom_network = bn.estimate_network(train, features=symptoms)
    risk_network = bn.estimate_network(train, features=risks)
    symptom_metrics, _ = run_model(symptom_network, test, gold)
    risk_metrics, _ = run_model(risk_network, test, gold)
    prior_metrics = prior_only(train, test, gold)

    # 平滑系数敏感性：α 只改分母的伪计数，用来检查结论是否依赖这个超参数。
    alpha_sensitivity = {}
    for alpha in (0.5, 1.0, 5.0, 20.0):
        metric = main_metrics if alpha == 1.0 else run_model(
            bn.estimate_network(train, alpha), test, gold
        )[0]
        alpha_sensitivity[f"{alpha:g}"] = {
            "accuracy": metric["accuracy"],
            "macro_f1": metric["macro_f1"],
            "log_loss": metric["log_loss"],
        }

    tan_metrics = tan_predictions = None
    structure_data = None
    if not args.skip_tan:
        print("学习 TAN 对照结构……")
        tan_network, parent, tree, weights = structure.estimate_tan(train)
        bn.validate_network(tan_network)
        tan_metrics, tan_predictions = run_model(tan_network, test, gold)
        structure_data = structure_report(train, (tan_network, parent, tree, weights))
        print(f"  TAN 准确率 {tan_metrics['accuracy']:.2%}")

    print("病例分析……")
    main_case = build_case(network, test, args.case)
    contrast = build_case(network, test, args.contrast)

    results = {
        "meta": {
            "title": "急性胸痛鉴别诊断的贝叶斯网络",
            "source": "DDXPlus (Tchango et al., NeurIPS 2022 Datasets & Benchmarks)",
            "train": len(train),
            "test": len(test),
            "nodes": 1 + len(FEATURES),
            "classes": bn.LABELS,
            "elapsed": round(time.time() - started, 1),
            "notice": "仅用于课程教学，不构成任何医疗建议或临床决策依据。",
        },
        "evaluation": {
            "main": main_metrics,
            "symptoms_only": symptom_metrics,
            "risk_only": risk_metrics,
            "prior_only": prior_metrics,
            "tan": tan_metrics,
            "alpha": alpha_sensitivity,
        },
        "model": export_model(network),
        "structure": structure_data,
        "cases": {"main": main_case, "contrast": contrast},
    }
    if tan_metrics is not None:
        results["evaluation"]["mcnemar"] = mcnemar(
            main_predictions, tan_predictions, gold
        )
    (REPORTS / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    if not args.no_html:
        print("生成 HTML……")
        import report
        report.build(results, REPORTS / "chest-pain-bn.html")
        import system
        system.build(results, REPORTS / "system.html")

    print(f"完成：{time.time() - started:.1f}s -> {REPORTS}")


if __name__ == "__main__":
    main()
