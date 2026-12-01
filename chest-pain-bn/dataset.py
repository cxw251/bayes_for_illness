# -*- coding: utf-8 -*-
"""从 DDXPlus 原始 CSV 抽取「急诊胸痛」子集，缓存成紧凑文本。

只做三件事：
1. 按 PATHOLOGY 过滤 10 个胸痛相关疾病；
2. 把 EVIDENCES 的方括号列表解析成集合；
3. 写成一行一例的 TSV（标签、年龄、性别、证据集合），
   后续 features.py 再把它编码成贝叶斯网络变量。

缓存只依赖原始文件内容，可重复生成，不会改动 ddxplus-raw。
"""
from __future__ import annotations

import ast
import csv
import io
import json
import os
import sys
import time
from pathlib import Path

try:  # Windows 控制台默认 GBK，统一成 UTF-8 便于查看中文日志
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # pragma: no cover
    pass

HERE = Path(__file__).resolve().parent
# 默认读工作区里的 ../ddxplus-raw/ddxplus-raw；换机器时可用环境变量覆盖。
RAW = Path(os.environ.get("DDXPLUS_RAW", HERE.parent / "ddxplus-raw" / "ddxplus-raw"))
CACHE = HERE / "data"

# 顺序即标签索引。先按临床分组排：冠脉 -> 心肌/心包 -> 肺血管/胸膜 -> 消化道 -> 精神。
# 与教程的 5 种呼吸道感染（URTI/Bronchitis/Pneumonia/Influenza/Allergic sinusitis）不重叠。
CLASSES = [
    ("Possible NSTEMI / STEMI", "急性冠脉综合征（NSTEMI/STEMI）"),
    ("Unstable angina", "不稳定型心绞痛"),
    ("Stable angina", "稳定型心绞痛"),
    ("Pericarditis", "急性心包炎"),
    ("Myocarditis", "心肌炎"),
    ("Pulmonary embolism", "肺栓塞"),
    ("Spontaneous pneumothorax", "自发性气胸"),
    ("GERD", "胃食管反流病"),
    ("Boerhaave", "自发性食管破裂（Boerhaave 综合征）"),
    ("Panic attack", "惊恐发作"),
]

SPLITS = ("train", "test")


def parse_evidences(text: str) -> list[str]:
    """DDXPlus 的 EVIDENCES 是 Python 列表字面量，例如 "['E_53', 'E_54_@_V_181']"。"""
    try:
        values = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return []
    return [str(value) for value in values if isinstance(value, str)]


def build(split: str) -> tuple[list[str], dict[str, int]]:
    label_index = {name: i for i, (name, _) in enumerate(CLASSES)}
    # 原始 csv 的 PATHOLOGY 列可能有前后空白，先统一 strip。
    wanted = set(label_index)
    lines: list[str] = []
    counts: dict[str, int] = {}
    started = time.time()
    with io.open(RAW / f"{split}.csv", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            pathology = row["PATHOLOGY"].strip()
            if pathology not in wanted:
                continue
            evidences = parse_evidences(row["EVIDENCES"])
            age = int(round(float(row["AGE"])))
            age = max(0, min(110, age))
            sex = "M" if row["SEX"] == "M" else "F"
            counts[pathology] = counts.get(pathology, 0) + 1
            # 用空格连接；证据代码本身不含空格。
            lines.append(f"{label_index[pathology]}\t{age}\t{sex}\t{' '.join(evidences)}")
    print(f"  {split}: {len(lines):,} 行，{time.time() - started:.1f}s")
    return lines, counts


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {
        "source": str(RAW),
        "classes": [{"en": en, "zh": zh} for en, zh in CLASSES],
        "splits": {},
        "note": "仅用于教学，不构成医疗建议。",
    }
    for split in SPLITS:
        lines, counts = build(split)
        (CACHE / f"{split}.tsv").write_text("\n".join(lines), encoding="utf-8")
        meta["splits"][split] = counts  # type: ignore[index]
    (CACHE / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    total = sum(sum(c.values()) for c in meta["splits"].values())  # type: ignore[union-attr]
    print(f"缓存完成：{total:,} 行 -> {CACHE}")


if __name__ == "__main__":
    main()
