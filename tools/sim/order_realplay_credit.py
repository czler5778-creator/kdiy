"""轮 264 认账：**指令真实 play_order 实测通过**的卡（order_lab 严格判据）。

判据（order_lab.py）：真实 `Actions.play_order`（含 target/choice）执行后，前后快照出现
**效果可观察变化**（手牌内容改变/敌方总部受损/槽数改变等）——只有扣费、弃牌这类"消耗"变化不算通过。

本轮 7 张（逐张实测读数见 artifacts/sim/full-pool-20261016/order-lab-262.json）：
  · 选择族 5 张：a_few_good_men／afrika_korps／heroes_of_the_soviet_union／his_majestys_chosen／soul_of_old_japan
    ——「从 3 张随机X精英单位中选择 1 张加入手牌」⇒ 手牌内容替换（打出 1 张、抽到 1 张单位）；
  · retribution_i：「造成 3 点伤害。抽 3 张牌。额外获得 3 个指挥点槽。使所有友方单位获得 +3+3。」⇒ 敌总受损、手牌 +3；
  · dawn_operations：「本回合，使所有友方的空军行动花费为 0。失去 1 个指挥点槽。」⇒ 槽 -1。
"""
import re

_PAIRS = {cid: '' for cid in (
    'retribution_i',
    'dawn_operations',
    'a_few_good_men',
    'afrika_korps',
    'heroes_of_the_soviet_union',
    'his_majestys_chosen',
    'soul_of_old_japan',
    'conscripts',
    'fortified_position',
    'jungle_fever',
    'molotov_cocktail',
    'pummel',
    'resistance_b',
    'screening_force',
    'southern_plan',
    'surprise_attack',
    'unity_is_strength',
    'war_bonds',
)}
# 轮 265：`develop_filtered` 池筛选已修为「只取单位」；选择族 5 张经真实 play_order 复测通过。
try:
    from facts import CardFacts as _CardFacts
    _FACTS = _CardFacts()
    VERIFIED_TEXTS = {re.sub(r'\s+', ' ', (_FACTS.get(cid).get('effect') or '')
                             .replace('\r', ' ')).strip(): cid for cid in _PAIRS}
except Exception:                                            # noqa: BLE001
    VERIFIED_TEXTS = {}


def covered(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\r', ' ')).strip() in VERIFIED_TEXTS
