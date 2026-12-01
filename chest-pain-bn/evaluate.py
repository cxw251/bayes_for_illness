# -*- coding: utf-8 -*-
"""评估指标：准确率、宏平均 F1、混淆矩阵、对数损失、Top-3。"""
from __future__ import annotations

import math
from collections import Counter

from bn import K, LABELS


def confusion(gold: list[int], pred: list[int]) -> list[list[int]]:
    matrix = [[0] * K for _ in range(K)]
    for actual, predicted in zip(gold, pred):
        matrix[actual][predicted] += 1
    return matrix


def report(gold: list[int], predictions: list[list[tuple[int, float]]]) -> dict:
    """predictions 每项是按概率降序的完整分布。"""
    pred = [item[0][0] for item in predictions]
    matrix = confusion(gold, pred)
    correct = sum(matrix[i][i] for i in range(K))
    n = len(gold)

    per_class = []
    f1_values = []
    for y in range(K):
        tp = matrix[y][y]
        actual = sum(matrix[y])
        predicted = sum(matrix[r][y] for r in range(K))
        precision = tp / predicted if predicted else 0.0
        recall = tp / actual if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        f1_values.append(f1)
        per_class.append({
            "label": LABELS[y],
            "support": actual,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        })

    log_loss = 0.0
    top3 = 0
    for truth, item in zip(gold, predictions):
        probability = max(item[0][1], 1e-15) if item[0][0] == truth else next(
            (p for y, p in item if y == truth), 1e-15
        )
        log_loss -= math.log(probability)
        top3 += truth in [y for y, _ in item[:3]]

    return {
        "size": n,
        "accuracy": correct / n,
        "macro_f1": sum(f1_values) / K,
        "log_loss": log_loss / n,
        "top3": top3 / n,
        "matrix": matrix,
        "per_class": per_class,
    }


def majority_baseline(gold: list[int]) -> list[list[tuple[int, float]]]:
    """先验基线：不看任何证据，只按训练集类别频率猜。"""
    counts = Counter(gold)
    order = sorted(range(K), key=lambda y: -counts[y])
    return [[(y, 1.0 if y == order[0] else 0.0) for y in order] for _ in gold]
