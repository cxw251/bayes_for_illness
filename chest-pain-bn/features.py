# -*- coding: utf-8 -*-
"""变量构造：把 DDXPlus 的原始证据代码映射成贝叶斯网络的观测变量。

这里是整份作业「知识推导」的第一层：223 个原始证据不能直接当节点用，
必须按临床问题重新组织。规则有三条：

1. 只保留在 10 个胸痛疾病里至少对一类有区分度的证据（数据侧已核对）；
2. 把同一临床概念的多个原始代码合并成一个变量（例如「向背部放射」
   合并肩胛区、后胸壁两组解剖位置代码）；
3. 把原始 0–10 的序数评分离散成 3 档（起病速度），因为贝叶斯网络的
   条件概率表需要有限的取值域。

每个变量都带一条临床依据（note），报告里会引用。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

Evidence = set[str]


@dataclass(frozen=True)
class Feature:
    key: str            # 变量名，也是网络节点 id
    zh: str             # 中文名
    group: str          # 临床分组，用于界面归类
    domain: tuple[int, ...]
    value_names: tuple[str, ...]
    note: str           # 为什么这样建模
    decode: Callable[[Evidence], int]

    def encode(self, evidences: Iterable[str]) -> int:
        return self.decode(set(evidences))


def _binary(key, zh, group, codes, note):
    """存在任一代码即记 1；原始证据未出现按 0（数据集约定，见报告局限）。"""
    codes = (codes,) if isinstance(codes, str) else tuple(codes)
    return Feature(key, zh, group, (0, 1), ("否", "是"), note,
                   lambda ev: int(any(code in ev for code in codes)))


def _onset(key, zh, group, note):
    """E_59「疼痛多快出现」原始为 0–10；0–3 渐进、4–6 亚急、7–10 骤发。"""
    def decode(ev: Evidence) -> int:
        values = [int(code.split("_@_")[1]) for code in ev if code.startswith("E_59_@_")]
        if not values:
            return 0
        value = max(values)
        return 0 if value <= 3 else (1 if value <= 6 else 2)
    return Feature(key, zh, group, (0, 1, 2), ("渐进", "亚急", "骤发"), note, decode)


# ---------------------------------------------------------------------------
# 变量表。分五组：部位、性质、诱因/缓解、伴随症状、病史与危险因素。
# 代码均来自 release_evidences.json；E_x 为二值证据，E_x_@_V_y 为多值证据的取值。
# ---------------------------------------------------------------------------
FEATURES: list[Feature] = [
    # 一、疼痛部位与放射
    _binary("chest_pain", "胸部疼痛", "部位",
            ("E_55_@_V_101", "E_55_@_V_29", "E_55_@_V_55", "E_55_@_V_56"),
            "上胸、下胸、左右侧胸任一受累都算胸部疼痛。10 类病例多数有胸痛，"
            "它是锚定症状，但单独出现几乎没有鉴别力。"),
    _binary("epigastric_pain", "上腹部/剑突下疼痛", "部位",
            "E_55_@_V_197",
            "剑突下疼痛是 GERD、食管破裂的典型部位，也常见于下壁心肌缺血。"),
    _binary("radiate_arm", "向肩部/上肢放射", "部位",
            ("E_57_@_V_194", "E_57_@_V_195"),
            "心肌缺血的经典放射路径。数据中双侧肩部放射都指向冠脉三类疾病，"
            "故合并为一个节点而不区分左右。"),
    _binary("radiate_back", "向背部/肩胛区放射", "部位",
            ("E_57_@_V_127", "E_57_@_V_128", "E_57_@_V_170", "E_57_@_V_171"),
            "肩胛区、后胸壁放射常见于心包炎、肺栓塞和食管破裂；"
            "主动脉夹层的经典表现，但本数据集无该病。"),

    # 二、疼痛性质
    _binary("pain_heavy", "压榨样/沉重感", "性质", "E_54_@_V_183",
            "压榨、紧缩样疼痛是心肌缺血的教科书描述。"),
    _binary("pain_sharp", "锐痛/刀割样", "性质", "E_54_@_V_192",
            "锐痛更偏向胸膜、心包来源；数据中 ACS、心包炎、肺栓塞、惊恐发作都可出现。"),
    _binary("pain_burning", "烧灼样疼痛", "性质", "E_54_@_V_181",
            "烧灼感指向胃食管反流，是 GERD 相对特异的线索。"),

    # 三、起病与诱因
    _onset("onset", "起病速度", "起病",
           "骤发（7–10 分）偏向血管事件与气胸；渐进（0–3 分）偏向炎症与反流。"),
    _binary("exertional", "劳力诱发、休息缓解", "诱因",
            "E_218", "劳力性、休息可缓解是稳定型心绞痛的核心特征，"
            "也可见于心肌炎等导致的运动耐量下降。"),
    _binary("rest_pain", "静息时也有胸痛", "诱因",
            "E_14", "静息痛提示不稳定型心绞痛或气胸等非劳力性病因。"),
    _binary("pleuritic", "深呼吸时加重", "诱因",
            "E_220", "胸膜性疼痛：心包炎、肺栓塞、气胸。"),
    _binary("better_lean", "前倾坐位缓解", "诱因",
            "E_33", "前倾缓解是心包炎的体位性特征。"),
    _binary("worse_supine", "平卧加重、坐起缓解", "诱因",
            "E_217", "体位性加重见于心包炎，也见于反流和心力衰竭。"),
    _binary("postprandial", "餐后加重", "诱因",
            "E_215", "与进食相关，指向胃食管反流。"),
    _binary("heartburn", "反酸/烧心", "诱因",
            "E_173", "胃内容物上返的典型描述，是 GERD 最强的单一线索。"),

    # 四、伴随症状
    _binary("dyspnea", "呼吸困难", "伴随", "E_66",
            "肺栓塞、气胸、心肌炎、心包炎常见；GERD 病例中几乎不出现，"
            "因此「无呼吸困难」本身也是信息。"),
    _binary("sweating", "大汗", "伴随", "E_50",
            "交感神经激活表现，见于急性冠脉综合征。"),
    _binary("nausea", "恶心/呕吐", "伴随", "E_148",
            "下壁心肌缺血、肺栓塞、食管破裂均可出现。"),
    _binary("palpitations", "心悸", "伴随", "E_155",
            "心包炎、心肌炎和惊恐发作常见。"),
    _binary("fear_death", "濒死感", "伴随", "E_111",
            "惊恐发作的核心心理症状，也可见于急性冠脉事件。"),
    _binary("hemoptysis", "咯血", "伴随", "E_45",
            "肺栓塞的经典三联征之一。"),
    _binary("paresthesia", "双上肢/口周麻木", "伴随", "E_157",
            "过度通气导致低碳酸血症，是惊恐发作的特征性表现。"),
    _binary("vomiting_blood", "呕血/咖啡渣样呕吐物", "伴随", "E_210",
            "食管破裂（Boerhaave）的关键线索。"),
    _binary("cough", "咳嗽", "伴随", "E_201",
            "反流性咳嗽；在本数据集中只出现在 GERD。"),
    _binary("limb_swelling", "肢体肿胀", "伴随", "E_151",
            "单侧下肢肿胀提示深静脉血栓，是肺栓塞最重要的查体线索；"
            "本数据中几乎只出现在肺栓塞病例。"),

    # 五、病史与危险因素
    _binary("smoking", "吸烟", "病史", "E_79",
            "冠心病、肺栓塞、气胸的共同危险因素。"),
    _binary("hypertension", "高血压", "病史", "E_104",
            "动脉粥样硬化危险因素，指向冠脉三类疾病。"),
    _binary("diabetes", "糖尿病", "病史", "E_69",
            "冠心病等危症；数据中只出现在冠脉疾病。"),
    _binary("prior_acs", "既往心梗/心绞痛", "病史", "E_105",
            "既往冠脉事件使再发缺血的先验大幅上升，是最强的单一病史线索。"),
    _binary("prior_dvt", "既往深静脉血栓", "病史", "E_109",
            "静脉血栓栓塞症的危险因素，直接抬高肺栓塞先验。"),
    _binary("immobility", "近期制动超过 3 天", "病史", "E_110",
            "制动导致静脉淤滞，是肺栓塞的诱发因素。"),
    _binary("prior_pericarditis", "既往心包炎", "病史", "E_3",
            "复发是心包炎的重要特征。"),
    _binary("prior_ptx", "既往自发性气胸", "病史", "E_21",
            "气胸复发率较高，既往史几乎可以直接锁定诊断。"),
    _binary("anxiety", "焦虑障碍病史", "病史", "E_81",
            "惊恐发作的易感因素。"),
]

BY_KEY = {feature.key: feature for feature in FEATURES}
KEYS = tuple(feature.key for feature in FEATURES)
INDEX = {key: i for i, key in enumerate(KEYS)}
