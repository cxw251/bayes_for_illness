# 急诊胸痛鉴别诊断 · 贝叶斯网络

人工智能导论课程作业。用 DDXPlus 原始数据构建一个 10 类急诊胸痛的贝叶斯网络诊断系统，
完成「变量构造 → 结构推导 → 参数学习 → 精确推理 → 评估」的全过程，
并给出可交互的浏览器工作台和完整讲解文档。

**与课程教程的案例不同**：教程是 5 种呼吸道感染 + 16 个二值症状；本作业是 10 类胸痛 + 34 个观测变量（含三值序数），
并额外做了条件独立检验、TAN 结构对照、消融实验和信息价值分析。

- 讲解文档：[`知识推导与讲解.md`](知识推导与讲解.md)
- 静态报告：`reports/chest-pain-bn.html`
- 交互工作台：`reports/system.html`（双击打开，无需联网）

---

## 快速开始

```sh
cd chest-pain-bn

python dataset.py            # 从 ../ddxplus-raw 抽取 10 类，生成 data/*.tsv（约 40 秒；跳过也行，run.py 会自动生成）
python run.py                # 训练、评估、病例分析、生成 HTML（约 55 秒）
python tests/test_bn.py      # 8 项算法自检
node tests/check_system.cjs  # 校验浏览器端推理与 Python 一致
```

只依赖 Python 3.10+ 标准库，无第三方包。

可选参数：

```sh
python run.py --case 166 --contrast 71   # 换主病例/对照病例
python run.py --no-html                  # 只输出 reports/results.json
python run.py --skip-tan                 # 跳过 TAN 结构学习（省约 15 秒）
```

### 数据与缓存

仓库只提交源码和生成好的报告，**不提交** `data/*.tsv` 与 `data/*.pkl`（约 48 MB，
已写入 `.gitignore`）。第一次运行 `python run.py` 时会自动从
`../ddxplus-raw/ddxplus-raw` 重建；如果原始数据放在别处，用环境变量指定：

```sh
# PowerShell
$env:DDXPLUS_RAW = "D:\datasets\ddxplus-raw\ddxplus-raw"
python run.py
```

---

## 模型一览

| 项目 | 数值 |
| --- | --- |
| 疾病类别 | 10（ACS、不稳定/稳定型心绞痛、心包炎、心肌炎、肺栓塞、气胸、GERD、食管破裂、惊恐发作） |
| 观测变量 | 34（33 个二值 + 1 个三值序数） |
| 网络节点 | 35 |
| 训练 / 测试 | 197,065 / 26,785 |
| 测试集准确率 | 98.05% |
| 宏 F1 | 98.09% |
| Top-3 | 100% |
| 条件互信息最大值 | 0.0096 bit（561 对变量） |

结构是「疾病 → 观测」的星形（朴素贝叶斯）。这不是偷懒：561 对变量在疾病给定后的条件互信息几乎为 0，
TAN 结构学习只带来 0.09 个百分点的提升。详见讲解文档第 4 节。

---

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `dataset.py` | 从 `ddxplus-raw` 抽取 10 类，缓存为 `data/train.tsv`、`data/test.tsv` |
| `features.py` | 34 个变量的定义、原始证据代码映射、临床依据 |
| `bn.py` | CPT 估计、CPT 校验、变量消元、min-fill 消元顺序、批量推断 |
| `structure.py` | 边缘/条件互信息、Chow–Liu 最大生成树、TAN 参数估计 |
| `case.py` | 逐步后验、对数几率贡献、下一个问题的信息价值 |
| `evaluate.py` | 准确率、宏 F1、对数损失、Top-3、混淆矩阵 |
| `run.py` | 一键复现实验，输出 JSON 与 HTML |
| `report.py` | 生成静态实验报告 |
| `system.py` | 生成单文件交互工作台 |
| `explore.py` | 变量构造阶段的数据探索脚本（输出证据频率表） |
| `tests/test_bn.py` | 编码规则、CPT 归一化、VE vs 暴力枚举、VE vs 连乘、贡献分解 |
| `tests/check_system.cjs` | 在 Node 里执行内嵌 JS，校验浏览器推理与 Python 一致 |
| `data/` | `meta.json` 随仓库提交；`*.tsv`、`*.pkl` 是本地生成的缓存（已 gitignore，首次运行自动重建） |
| `reports/` | `results.json`、静态报告、交互工作台 |

---

## 数据来源

DDXPlus：Tchango et al., *DDXPlus: A new dataset for automated medical diagnosis*,
NeurIPS 2022 Datasets & Benchmarks Track。官方项目 <https://github.com/mila-iqia/ddxplus>，
按 CC BY 4.0 使用。原始 CSV 位于工作区 `ddxplus-raw/`，本作业只读取、不修改。

合成数据，仅用于教学，不构成任何医疗建议或临床决策依据。
